# Image signing — policy and verification

Every RIZALO backend image published to GHCR by the release workflow is:

1. **Signed** with [cosign](https://github.com/sigstore/cosign), keyless (GitHub OIDC identity), by image digest.
2. **Attested** with a [SLSA](https://slsa.dev) build-provenance attestation that binds the image to the workflow run that built it.

No key material is stored anywhere — signatures are verifiable by anyone using only the Sigstore public infrastructure (Fulcio + Rekor).

## Why this matters

A signed image proves two things to a puller:

- The bytes match what the workflow built (tamper-detection).
- Those bytes were produced by *this* repository's release workflow running on *this* tag ref (origin-authentication).

Neither property holds for an unsigned image, even if it's pulled by digest. A compromised GHCR account could push new bits under an existing digest only if they also broke SHA-256 — not today's threat — but without signatures you also can't distinguish **our** image from one a malicious contributor pushed to a fork and then confused a deploy pipeline into pulling.

## Verifying an image before you pull it

You need `cosign v2+` installed locally. The `--certificate-identity-regexp` and `--certificate-oidc-issuer` flags are the *assertion* you make about who must have signed; cosign refuses the image if the signature doesn't match.

```bash
# Pin by digest (the signature binds to specific bytes, not a tag)
IMAGE="ghcr.io/a-qaadir/rizalo/backend@sha256:<THE DIGEST FROM THE RELEASE NOTES>"

cosign verify \
  --certificate-identity-regexp 'https://github.com/A-Qaadir/rizalo/\.github/workflows/release\.yml@refs/tags/v.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  "${IMAGE}"
```

On success cosign prints the verified claims. On failure it exits non-zero; **do not pull the image**.

## Verifying the build provenance attestation

The attestation is a separate artifact, fetchable by image digest:

```bash
cosign verify-attestation \
  --type slsaprovenance1 \
  --certificate-identity-regexp 'https://github.com/A-Qaadir/rizalo/\.github/workflows/release\.yml@refs/tags/v.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  "${IMAGE}" \
  | jq '.payload | @base64d | fromjson | .predicate'
```

The decoded predicate names the workflow ref, the commit SHA, the builder, and the invocation that produced the image. A diligent operator compares the commit SHA against the git tag they're adopting.

## Wiring this into an operator's deploy

The most pragmatic pattern: sign-check in the deploy pipeline, fail-closed if the check doesn't pass.

```bash
# Deploy script snippet
set -eu
IMAGE_DIGEST_REF="ghcr.io/a-qaadir/rizalo/backend@${EXPECTED_DIGEST}"

cosign verify \
  --certificate-identity-regexp 'https://github.com/A-Qaadir/rizalo/\.github/workflows/release\.yml@refs/tags/v.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  "${IMAGE_DIGEST_REF}" > /dev/null

# Only reach here if verify succeeded
kubectl set image deploy/api api="${IMAGE_DIGEST_REF}"
```

For admission-time enforcement on Kubernetes, use [sigstore-policy-controller](https://docs.sigstore.dev/policy-controller/overview) or [kyverno](https://kyverno.io) to gate pulls cluster-wide by the same identity/issuer pair.

## What's NOT signed

- The git tag itself. Tag signing is an orthogonal concern and depends on the maintainer's personal GPG or SSH-commit-signing setup.
- The CHANGELOG or release notes. Those are hosted on GitHub; treat them as the repo's content, not as a release artifact.
- Floating tags like `:0.1.0` — the signature is by digest only. Resolving a tag to a digest and then verifying is the safe flow; a `cosign verify ghcr.io/.../backend:0.1.0` would also work because cosign follows the tag, but only once, at verify time.

## When a verification fails

Exit non-zero, fail the deploy, and open a `[security]` issue ([`SECURITY.md`](../../SECURITY.md)). A genuine mismatch means *someone modified an image we published* — that is an incident, not a transient issue. Do not retry.

## Cosign version

Verification has been tested against cosign `v2.4.1`. Earlier 2.x releases work for the basic `verify` flow; older 1.x does not understand the keyless / Fulcio / Rekor model and cannot verify these signatures.
