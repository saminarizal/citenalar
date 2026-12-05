---
title: Features
description: What CiteNalar can do today, and what is still in progress.
---

## Literature search

- One query goes to several sources at once: Crossref, OpenAlex, Semantic Scholar, PubMed and Scopus (with an Elsevier API key).
- Boolean syntax: `AND`, `OR`, `NOT`, parentheses, `"exact phrase"`, `-word` to exclude, plus `title:` and `author:`. When a source does not support an operator, CiteNalar shows a warning. No part of your query is silently dropped.
- Filters for year, author, journal, ISSN, PMID, and direct lookup by DOI.
- Results from different sources are merged without duplicates. Matching goes by DOI, then provider IDs, then title + year + first author. Two different DOIs are never merged.
- Combined relevance ranking uses *reciprocal rank fusion*.
- Citation counts are shown per source with their retrieval date. Counts from different sources are never added up.
- h-, g- and i10-indexes are computed from one source you choose.
- Search history is stored on your computer. Results are cached for 7 days so repeated searches do not use up your quota.

## Citation verification

- Import PDF, DOCX, TXT or Markdown manuscripts into a project.
- Numeric ([1], [2–4]) and author-year (Santos, 2019) citations are recognised. APA, IEEE and Vancouver reference lists are parsed.
- You review the mapping between citations and the reference list before verifying. Ambiguous citations are never mapped automatically.
- Metadata check: does the publication exist, and do the DOI, title, authors, year and venue match?
- *Suspected fabricated* is only assigned when at least two independent indicators agree.
- Claim support is judged with hybrid retrieval (BM25 + embeddings) and an NLI model over the reference's abstract.
- Every result has an evidence panel: the sentence used, its source, the scores, the decision rule that applied, and an explanation.
- Reports can be exported as HTML (print-ready to PDF), CSV or JSON.
- Verification history can be reopened without an internet connection.

## Privacy and control

- All document processing and AI models run on your computer.
- You choose which sources are contacted. For verification, only the reference's DOI, title, authors and year are sent.
- AI models are downloaded only when you ask, at pinned versions, and their integrity is checked.

## In progress

- Fetching open-access full text (PubMed Central, official OA links) as extra evidence.
- An import screen for BibTeX, RIS, CSV and JSON files. The AI Engine already supports them.
- A transparency panel showing every request to academic sources.
- A fully bilingual interface. The app interface is currently Indonesian; explanations and reports are already available in Indonesian and English.
- Calibrated confidence scores, and a model that is reliable for claims written in Indonesian.
