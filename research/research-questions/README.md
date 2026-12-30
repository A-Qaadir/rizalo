# Research Questions

**Status:** Phase 1, M1.6 — skeletons drafted 2026-12-30. Literature grounding and baseline selection come in M1.4/M1.5.

Each RQ lives in its own file and follows the same structure:

1. **Statement**
2. **Context and motivation**
3. **Hypotheses** (H1 primary, H2+ secondary / alternative)
4. **Independent variables**
5. **Dependent variables / metrics**
6. **Baselines**
7. **Datasets**
8. **Procedure**
9. **Success criteria**
10. **Threats to validity**
11. **Limitations**
12. **Ethics / data provenance**
13. **Status**

## Index

| ID | Question | File |
| --- | --- | --- |
| RQ1 | Does combining static + runtime evidence improve fault localization? | [`RQ1.md`](./RQ1.md) |
| RQ2 | Can dependency-aware test selection cut cost while keeping defect detection? | [`RQ2.md`](./RQ2.md) |
| RQ3 | Does independent verification reduce unsafe/regressive AI repairs? | [`RQ3.md`](./RQ3.md) |
| RQ4 | Can structured engineering memory improve recurring-failure investigations? | [`RQ4.md`](./RQ4.md) |
| RQ5 | Do evidence-linked explanations improve developer comprehension / efficiency? | [`RQ5.md`](./RQ5.md) |

## Honesty rules

- No fabricated results, citations, or metrics.
- Numeric thresholds are hypotheses, not findings.
- Experiments record: commit hash, container digest, seed, command, output file, interpretation, limitations.
- Null results are published in `research/results/` the same as positive ones.
