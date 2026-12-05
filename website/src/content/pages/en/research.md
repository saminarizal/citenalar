---
title: HCV-RAG research
description: The research framework behind CiteNalar, the questions being tested and the status of the evaluation.
---

CiteNalar is developed as part of a master's thesis on detecting citation hallucination. Citation hallucination means references that do not exist, wrong metadata, or real references that do not support the claim attributed to them. The problem has become more common since manuscripts started being written with language-model assistance.

## Framework

**HCV-RAG** (*Hybrid Citation Verification with Retrieval-Augmented Generation*) combines:

- metadata verification across several academic sources,
- hybrid evidence retrieval (lexical + vector),
- Natural Language Inference to judge support,
- a rule-based decision engine that may abstain, with explanations traceable to the evidence.

The stages are described in [How it works](/en/how-it-works/).

## Research questions

1. How well can non-existent references and wrong metadata be detected automatically?
2. How far does semantic similarity separate relevant citations from irrelevant ones?
3. Does combining metadata, hybrid retrieval and NLI beat each component alone?
4. How does HCV-RAG compare with simpler baselines?
5. Are several metadata sources better than one?
6. Can every decision be explained and traced to its evidence?

## Data and protocol

- **DS-META**: real journal references from Crossref and deliberately corrupted versions, to test metadata and fabrication detection. Synthetic items are reported separately from real ones.
- **DS-SUPPORT**: claim–reference pairs from open-access articles, labelled by two independent annotators following a written guideline. Agreement is measured with Cohen's κ and Krippendorff's α.
- **External benchmark**: SciFact, used only as a comparison point for support judgement.
- Thresholds are chosen on the validation split only. The test split is used once per final configuration. Significance is tested with McNemar + Holm correction, with bootstrap confidence intervals.

## Status

The evaluation tooling is complete and the first runs have been done. **Results are not published yet**: DS-SUPPORT annotation is in progress, and the figures from the early runs are still being checked. Results will appear here once the evaluation is complete and reviewed by the supervisor, with confidence intervals and limitations.

The research planning documents are open in the repository: [HCV-RAG framework](https://github.com/saminarizal/citenalar/blob/main/docs/14-hcv-rag-framework.md), [dataset plan](https://github.com/saminarizal/citenalar/blob/main/docs/15-dataset-plan.md) and [experiment plan](https://github.com/saminarizal/citenalar/blob/main/docs/16-research-experiment-plan.md) (in Indonesian).
