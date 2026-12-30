# RQ2 — Dependency-aware test selection

**Status:** Skeleton (Phase 1, M1.6).

## 1. Statement

Can dependency-aware test selection reduce testing execution cost (wall-clock time and CPU-minutes) while maintaining useful defect-detection capability, compared with running the full suite or a naïve selection heuristic?

## 2. Context and motivation

Regression test selection (RTS) is a mature research area; industrial adoption remains uneven. With LLM-assisted change-impact explanation ("why was this test selected?"), adoption friction may fall. RIZALO's Testing Intelligence module performs selection + explanation; RQ2 asks whether the selection half actually earns its keep.

## 3. Hypotheses

- **H1 (primary).** Dependency-aware selection reduces mean selection-set size by ≥ 40 % and wall-clock time by ≥ 30 % while maintaining ≥ 95 % of the full-suite's fault-detection rate across seeded mutants.
- **H2.** The gap narrows on small suites (< 100 tests) and widens on large suites (> 1,000 tests).
- **H3 (null).** Selection gains are indistinguishable from random sampling of the same size.

## 4. Independent variables

- Selection strategy ∈ {full-suite, random-k, class-dependency, symbol-dependency (RIZALO), symbol+coverage history (RIZALO+)}.
- Change size (SLOC touched) — stratifier.
- Project characteristic (monolith vs. multi-package) — stratifier.

## 5. Dependent variables / metrics

- **Selection size** (|tests selected| / |full suite|).
- **Wall-clock time** vs. full suite.
- **Mutation fault-detection rate (FDR)**: fraction of killed mutants that the selected subset also kills.
- **Recall of real-fault-triggering tests** on BugsInPy / Defects4J patches.
- **Explanation quality** (secondary; user-study score — see RQ5).

## 6. Baselines

- Full suite.
- Random selection matched to RIZALO's selection size.
- Class-level ekstazi-style RTS.

## 7. Datasets

- Defects4J + mutation operators (Major / PIT).
- BugsInPy with pytest-mutation.
- Seeded-mutation set on a small originally-collected corpus.

## 8. Procedure

1. For each project revision pair (pre-change, post-change):
   1. Run full suite → record outcomes and runtime.
   2. Apply each selection strategy → record selection size, runtime, outcomes.
   3. Apply mutation testing on the changed files; measure which mutants each strategy kills.
2. Report metrics with 95 % bootstrap confidence intervals.

## 9. Success criteria

- Pre-registered joint threshold: FDR ≥ 95 % *and* selection ≤ 60 % of full suite, with the random baseline falling outside the CI.
- Null result (equivalent to random) is reported honestly.

## 10. Threats to validity

- **Internal.** Flaky tests inflate "detection" — require ≥ 3 reruns to classify a test as consistently failing before counting.
- **External.** Python/Java bias in datasets.
- **Construct.** Mutation operators are a proxy for real faults; triangulate with BugsInPy real defects.
- **Conclusion.** Test-suite small-n effects; stratify.

## 11. Limitations

- Doesn't address test *generation* (RQ-adjacent).
- Hardware variability affects wall-clock numbers; report CPU-minutes alongside.

## 12. Ethics / data provenance

Public datasets under their original licenses.

## 13. Status

- [ ] Baseline RTS implementation selected (M1.4)
- [ ] Mutation tooling pinned per language
- [ ] Reproducible runner (Phase 7)
- [ ] Results in `research/results/RQ2/`
