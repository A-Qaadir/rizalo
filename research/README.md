# research/

Research workspace for RIZALO. All claims cite sources; no fabricated citations or metrics.

| Folder | Purpose |
| --- | --- |
| `literature-review/` | Verified academic sources. One `.md` per paper; a top-level `index.md` catalogues them. |
| `competitive-analysis/` | Product comparisons. Each product has its own file with vendor-sourced claims. |
| `research-questions/` | RQ1–RQ5 with hypotheses, variables, metrics, baselines. |
| `experiments/` | Experiment plans and procedures. |
| `datasets/` | Dataset evaluations (SWE-bench, Defects4J, BugsInPy, etc.). |
| `results/` | Reproducible results. `raw/` is gitignored. |

Rules:

1. Every paper has verified title, authors, year, venue, DOI/URL.
2. Every benchmark number comes from a recorded run under `results/`.
3. Every competitor claim links to a vendor doc or a dated third-party source.
