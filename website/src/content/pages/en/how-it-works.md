---
title: How it works
description: The HCV-RAG stages CiteNalar runs for every citation, and the rules that decide its status.
---

CiteNalar separates two questions that are often mixed up:

1. Does the cited reference **exist**, and is its metadata correct?
2. Does that reference **support** the sentence that cites it?

A reference can be real and still not support the claim. A reference with the wrong year can still support it. So the two are judged separately, then combined by a readable decision rule.

## Stages

1. **Document processing.** The manuscript is split into sections and sentences. In-text citations are recognised and the reference list is split into entries, then the two are mapped. You review and correct this mapping before verification starts.
2. **Metadata verification.** Each reference is looked up by DOI. Without a DOI, a fuzzy title search runs on the sources you selected. The cited fields are compared with the record found, and each mismatch gets a severity.
3. **Semantic relevance.** Meaning similarity between the claim and the reference's title and abstract. Similarity is used to filter irrelevant citations, **not** as evidence of truth.
4. **Evidence retrieval.** The reference's abstract is split into passages. The most relevant passages are selected with BM25 and vector search, combined by *reciprocal rank fusion*.
5. **Natural Language Inference.** For each evidence passage, an NLI model judges whether it entails, is neutral to, or contradicts the claim.
6. **Explanation.** The explanation text is built from fixed templates, using only evidence that was actually found.
7. **Decision engine.** Ordered rules combine all signals into one of eight statuses, including the option to abstain.

## Fabrication indicators

*Suspected fabricated* requires at least two independent indicators, with at least one strong indicator:

| Indicator | Meaning |
|---|---|
| I1 | The DOI was not found in the sources that answered |
| I2 | The DOI points to another work with a different title |
| I3 | The title was not found in at least two sources |
| I6 | An impossible pattern, such as a future year (weak indicator) |

A single indicator leads to *Unverified*, not an accusation. Absence only counts as an indicator when at least two sources actually answered. A source that failed or is not configured never counts as "not found". Indicators I4 (author–venue–year consistency) and I5 (journal registry) are not implemented yet.

## Methods

In the app you can choose:

- **Metadata only (M1).** Fast, no AI model. Answers only the first question.
- **Full HCV-RAG (M7).** Metadata, retrieval and NLI. Needs the AI component and both models installed.

Other comparison methods (TF-IDF similarity, embedding similarity, NLI without retrieval) exist in the research module for evaluation, not in the app.

## Limitations you should know

- Evidence is limited to the reference's abstract. Claims supported only by the full text may end up as *Insufficient evidence*.
- The NLI model is weak on numbers, negation and experimental conditions, and was trained on general English text.
- The current decision thresholds are provisional and not calibrated. Every decision is marked as such.
- CiteNalar's results help you check. The final judgement is yours.
