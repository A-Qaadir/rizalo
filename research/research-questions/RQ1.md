# RQ1 — Static + runtime evidence for fault localization

**Status:** Skeleton (Phase 1, M1.6). Literature anchors pending M1.4.

## 1. Statement

Does combining static repository intelligence (AST, symbols, dependencies) with runtime evidence (logs, traces, exceptions) improve software fault localization accuracy compared with using either source of evidence independently?

## 2. Context and motivation

Classical spectrum-based fault localization (SBFL) and recent LLM-based localizers operate largely on static code. Industrial observability tools operate largely on runtime signals and surface *services*, not *symbols*. Few tools combine both into a single ranked list of suspect code locations with evidence. RIZALO's Investigation Engine is designed to do exactly this; RQ1 asks whether the combination actually helps.

## 3. Hypotheses

- **H1 (primary).** A combined localizer that ranks suspect code locations using *both* static dependency evidence and *runtime* evidence achieves higher Top-1 and Top-5 accuracy, and higher Mean Reciprocal Rank (MRR), than either source alone on a held-out set of real defects with available runtime traces.
- **H2.** The benefit is larger on *cross-module* defects (where static code alone has weak localization signal) than on *intra-function* defects.
- **H3 (null).** Combination does not improve MRR beyond the better of the two signals; reporting must be able to accept H3.

## 4. Independent variables

- Evidence configuration ∈ {static-only, runtime-only, combined}.
- Runtime richness ∈ {logs-only, logs+traces, logs+traces+metrics} — secondary axis.
- Defect class (cross-module vs. intra-function) — stratifier.
- Underlying language and framework — reported.

## 5. Dependent variables / metrics

- **Top-1 accuracy.**
- **Top-5 accuracy.**
- **Mean Reciprocal Rank (MRR).**
- **Mean rank** of the ground-truth location in the ranked list.
- **Diagnostic effort** (number of UI actions to reach ground truth; secondary).

## 6. Baselines

- SBFL variant (e.g., Tarantula / Ochiai / DStar) implemented transparently. (Choice documented in M1.4.)
- Runtime-only localizer that ranks by exception frequency × co-change with recent commits.
- A representative LLM-only localizer (open-weights or API) prompted with source-only context.
- RIZALO's combined ranker.

## 7. Datasets

Candidates to evaluate in M1.7:
- **Defects4J** (Java) — mature, reproducible, limited runtime signal.
- **BugsInPy** (Python) — defect corpus; runtime harness required.
- **SWE-bench Verified** — modern, but *known contamination risk* with recent LLMs.
- A small originally-collected set: 20–40 real defects from 3–5 OSS projects with reproducible runs and logs captured.

Dataset use must document license, contamination risk, and reproducibility notes.

## 8. Procedure

1. For each defect: capture the pre-fix repo revision, failing test, and runtime trace (replayed in sandbox).
2. For each evidence configuration, produce a ranked list of suspect locations.
3. Record metrics stratified by language and defect class.
4. Repeat each configuration ×3 with different RNG seeds where stochasticity exists.
5. Compare with a paired statistical test (Wilcoxon signed-rank; Holm correction across configurations).

## 9. Success criteria

- A pre-registered improvement threshold of **≥ 5 percentage points MRR** combined vs. the better single signal, with p < 0.01 after correction, counts as support for H1.
- Below that threshold, result is reported as *inconclusive* or *null*.

## 10. Threats to validity

- **Internal.** Confounds from retrieval heuristics; mitigate by ablating.
- **External.** Dataset bias toward Java and Python; limited frameworks.
- **Construct.** Ground-truth location is often a *patch region*, not a single line; metrics defined over the region set.
- **Conclusion.** Small sample → under-powered; require minimum n per stratum.
- **Contamination.** SWE-bench overlap with LLM training data; prefer SWE-bench Verified or newer; use fresh collected set as sanity check.

## 11. Limitations

- Runtime signal availability is uneven across OSS datasets; replaying production-like traces inside a sandbox is non-trivial and sometimes impossible.
- Multi-language generalisation is not claimed beyond the covered languages.

## 12. Ethics / data provenance

- All datasets used under their original licenses.
- No private production data without explicit written permission and anonymisation.
- Credentials and PII never ingested; sandbox is network-isolated.

## 13. Status

- [ ] Literature anchors (M1.4)
- [ ] Baseline implementations selected and documented
- [ ] Dataset subset frozen (SHA list)
- [ ] Reproducible runner implemented (Phase 7)
- [ ] Results recorded in `research/results/RQ1/`
