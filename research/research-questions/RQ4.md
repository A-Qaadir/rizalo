# RQ4 — Structured engineering memory for recurring failures

**Status:** Skeleton (Phase 1, M1.6).

## 1. Statement

Can structured engineering memory (past incidents, root causes, repair attempts, outcomes) improve the investigation of recurring software failures compared with investigation without memory retrieval?

## 2. Context and motivation

Many production incidents are *near-repeats* of prior incidents. The knowledge of "we fixed something like this on service X two quarters ago" is typically folklore and lost on team rotation. RIZALO stores past investigations and repairs project-scoped and searchable; RQ4 asks whether retrieval over this memory measurably helps the next investigation.

## 3. Hypotheses

- **H1 (primary).** With memory retrieval enabled, the Investigation Engine reaches a top-1 or top-3 hypothesis that matches the ground-truth root cause in fewer steps (and less wall-clock time) than without retrieval, on a benchmark of injected recurring failures.
- **H2.** The benefit grows with memory size (up to a point of retrieval-noise saturation).
- **H3 (null).** Memory retrieval does not improve top-k; or retrieval noise worsens it.

## 4. Independent variables

- Memory retrieval ∈ {off, on-full-text, on-vector}.
- Memory size (number of past incidents in store).
- Failure recurrence relatedness (identical / near-duplicate / same-family / unrelated).

## 5. Dependent variables / metrics

- **Top-k ground-truth hypothesis accuracy** (k = 1, 3, 5).
- **Steps to resolution** in investigation trace.
- **Wall-clock time to top-3.**
- **Retrieval precision@k, recall@k** for the memory step itself.
- **User-rated relevance** of retrieved items (small sample; subjective).

## 6. Baselines

- Investigation without memory retrieval.
- Memory retrieval via project-scoped full-text search only.
- Memory retrieval via embeddings (pgvector).

## 7. Datasets

- Semi-synthetic: construct a history of ~50 incidents per project with controlled recurrence relationships; freeze.
- Natural: team willing to share anonymised post-mortems (opt-in only; not required for the paper's primary result).

## 8. Procedure

1. Seed memory with N past incidents at controlled relatedness distribution.
2. Inject a new failure; run the Investigation Engine in each retrieval condition.
3. Record metrics and investigation traces.
4. Randomise incident order across trials; report with CIs.

## 9. Success criteria

Pre-registered: meaningful top-3 improvement with retrieval-on vs. retrieval-off on the recurring class, no worse than baseline on the unrelated class.

## 10. Threats to validity

- **Internal.** Retrieval could leak oracle answers if memory records contain them; enforce by construction.
- **External.** Semi-synthetic failures may not match real production distributions; triangulate with a small natural set when possible.
- **Construct.** "Ground-truth root cause" labelling is subjective; multi-annotator agreement on the natural set.
- **Conclusion.** Memory-size axis may require more projects than available; keep claims scoped.

## 11. Limitations

- Confidentiality of real post-mortems limits open sharing.
- Vector embeddings require a provider; record model and version.

## 12. Ethics / data provenance

All real-world memory contributions are opt-in with anonymisation. No PII, secrets, or customer identifiers.

## 13. Status

- [ ] Recurrence taxonomy defined
- [ ] Synthetic generator built (Phase 6)
- [ ] pgvector/full-text toggles ready
- [ ] Results in `research/results/RQ4/`
