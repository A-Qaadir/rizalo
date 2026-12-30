# RQ3 — Independent verification of AI-generated repairs

**Status:** Skeleton (Phase 1, M1.6).

## 1. Statement

Does an **independent** verification stage — logically separate from patch generation — reduce the rate of unsafe or regressive AI-generated software repairs compared with generation-time self-check only?

## 2. Context and motivation

Most LLM-based repair pipelines ask the generator to also *claim* that the patch works. When the generator writes passing-looking tests alongside its patch, pass signal is contaminated. Program-repair literature consistently reports a gap between *plausible* and *correct*. RIZALO's architecture splits generation and verification into separate pipelines with separate test selection, separate sandboxes, and separate pass/fail gates. RQ3 asks whether that separation measurably reduces regressions.

## 3. Hypotheses

- **H1 (primary).** Patches that are green under the generator's self-check but red under RIZALO's independent verifier are a non-trivial fraction (≥ 10 %) of plausible patches. Admitting only verifier-green patches to L4 reduces regression rate by ≥ 30 % relative to admitting generator-green patches.
- **H2.** The verifier catches a disproportionate share of *scope-creep* patches (changes to files outside the failure's static+runtime cone).
- **H3 (null).** Independent verification is redundant with generator self-check.

## 4. Independent variables

- Gate configuration ∈ {generator-self-check, independent-verifier, both}.
- Repair generator ∈ {RIZALO-adapter-default, representative open LLM, representative closed LLM}.
- Project / dataset (stratifier).

## 5. Dependent variables / metrics

- **Plausible patch rate** (compiles + target test passes).
- **Correct patch rate** (passes full held-out test suite).
- **Regression rate** (previously-passing tests that fail after patch).
- **Scope-creep rate** (fraction of patches touching files outside the computed impact cone).
- **Verifier-time overhead** (minutes).
- **Verifier false-reject rate** (rejecting correct patches; inspected by the author on a sample).

## 6. Baselines

- Generator self-check only (no independent verification).
- Full-suite baseline (always run all tests) as upper bound on confidence.

## 7. Datasets

- SWE-bench Verified (noting contamination risk with contemporary LLMs).
- Defects4J + BugsInPy.
- Fresh collected set of 20–40 real defects with reproducible runs.

## 8. Procedure

1. For each defect:
   1. Generator produces ≤ 3 candidate patches.
   2. Generator self-checks each; record result.
   3. Independent verifier applies the diff in a disposable worktree, selects tests via RIZALO's change-impact plus a regression set, runs them in sandbox, runs static analysis + security checks.
   4. Record all metrics and the audit trail.
2. For gating comparison, admit patches to L4 under each gate configuration and recompute downstream metrics.

## 9. Success criteria

Pre-registered: H1 primary threshold met and verifier false-reject rate < 15 % on the sampled correct-patch set. Independent of H1, publish the measured false-reject rate honestly.

## 10. Threats to validity

- **Internal.** Verifier test selection must not use oracle test lists; enforce by audit.
- **External.** LLM generators drift; pin model versions and record.
- **Construct.** "Correct" per held-out suite may still miss semantic bugs; note explicitly.
- **Conclusion.** Patch counts are small; report confidence intervals and avoid single-number claims.

## 11. Limitations

- Dataset contamination risk (SWE-bench) → use Verified; include fresh set.
- Model API cost and reproducibility: budget and record token counts.

## 12. Ethics / data provenance

Public datasets under their licenses. Generated patches may inherit upstream licenses; apply responsibly.

## 13. Status

- [ ] Verifier harness design (Phase 2 architecture)
- [ ] Baseline generator pinning (M1.4)
- [ ] Reproducible runner (Phase 7)
- [ ] Results in `research/results/RQ3/`
