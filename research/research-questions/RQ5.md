# RQ5 — Evidence-linked explanations and developer comprehension

**Status:** Skeleton (Phase 1, M1.6).

## 1. Statement

Do evidence-linked explanations (hypotheses with source references, logs, and trace citations at specific revisions) improve developer comprehension and investigation efficiency compared with equivalent AI explanations lacking those links?

## 2. Context and motivation

Confident-sounding AI output without verifiable evidence is a known failure mode. RIZALO designs every explanation to carry source references, revision pointers, and tool-output citations. RQ5 asks whether these links actually translate into better comprehension and faster investigation for human developers.

## 3. Hypotheses

- **H1 (primary).** Participants using evidence-linked explanations complete fault-localisation tasks in less time with higher correctness than participants using prose-only explanations drawn from the same underlying model and context.
- **H2.** Trust calibration improves: participants are less likely to accept an incorrect explanation when evidence links are present (because the links don't resolve).
- **H3.** Comprehension for beginners (Learning Mode) improves more than for experienced engineers.
- **H4 (null).** No measurable difference once participants are experienced with the tool.

## 4. Independent variables

- Explanation condition ∈ {prose-only, evidence-linked}.
- Participant experience level ∈ {beginner, intermediate, experienced}.
- Task type ∈ {localisation, cause-identification, patch-evaluation}.

## 5. Dependent variables / metrics

- **Task completion time.**
- **Task correctness** (judged against ground-truth where available).
- **Trust calibration index**: accept rate on correct vs. incorrect explanations.
- **Self-reported comprehension** (Likert; secondary).
- **NASA-TLX** workload score (secondary).

## 6. Baselines

- Prose-only AI explanations using the same model/context.
- No-AI baseline (plain IDE / grep) as reference.

## 7. Datasets / materials

- 10–15 curated bug-localisation and patch-evaluation tasks from public corpora (Defects4J / BugsInPy subsets), vetted for ambiguity.
- Think-aloud protocol scripts.
- Pre-registered task order (Latin square).

## 8. Procedure (small-N within-subjects study)

1. Recruit N ≥ 24 participants across experience levels (realistic given solo scope; pre-register target with achievable minimum).
2. Pre-training on tool mechanics for both conditions; counterbalance.
3. Participants complete tasks under each condition in randomised order.
4. Record screen, timing, answers, and post-task survey.
5. Analyse with mixed-effects models (participant as random effect).

## 9. Success criteria

Pre-registered effect-size threshold (e.g., > 15 % time reduction *and* non-worse correctness) with p < 0.05 and reasonable 95 % CI; otherwise null or inconclusive is reported as-is.

## 10. Threats to validity

- **Internal.** Order and learning effects — counterbalance and warm-up.
- **External.** Small N and participant pool bias; report demographics.
- **Construct.** "Correctness" is nontrivial for cause-identification; dual annotator with Cohen's κ.
- **Conclusion.** Under-powered for subgroup claims; limit subgroup inference.

## 11. Limitations

- Small-N study; findings are formative, not definitive.
- Tool-novelty effect may dominate first exposures; include warm-up and analyse post-warm-up tasks separately.

## 12. Ethics

- Human-subjects study: IRB-equivalent review before running with external participants.
- Informed consent, right to withdraw, no PII retained with task data.
- Recordings destroyed after a documented retention period.

## 13. Status

- [ ] Task corpus curated
- [ ] Protocol and consent materials drafted
- [ ] Ethics review path chosen
- [ ] Pilot (n = 2) run
- [ ] Results in `research/results/RQ5/`
