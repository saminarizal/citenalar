---
title: Searching literature
description: Writing queries, reading merged results and understanding per-source warnings.
order: 2
---

## Query syntax

| Write | Meaning |
|---|---|
| `citation verification` | both words (AND) |
| `nli OR entailment` | either |
| `hallucination NOT image` or `-image` | exclude |
| `"retrieval augmented generation"` | exact phrase |
| `title:"fact checking"` | in the title only |
| `author:"Santos"` | author |
| `(llm OR "language model") AND citation` | grouping |

More filters are available in the search form: year, journal, ISSN, PMID and DOI.

## Per-source warnings

Not every source understands the same syntax. For example, Crossref has no boolean operators and Semantic Scholar accepts plain text only. CiteNalar translates the query for each source and shows a **warning** when part of it cannot be honoured. Examples are a filter applied after results are fetched, or an operator turned into a keyword. No part of the query is silently dropped.

## Reading results

- Results from different sources are **merged**: one row per publication, with the list of sources that contain it.
- When CiteNalar is unsure whether two records are the same publication (for example, similar titles but different DOIs), it does not merge them but marks them as *possible duplicates*.
- **Citation counts** are shown per source with their retrieval date. Counts from different sources are never added up, because each source counts differently.
- The status of each source (succeeded, failed, quota exhausted, not configured) is shown separately. One failing source does not cancel the search.

## History and cache

Searches are saved under **Riwayat pencarian** (search history). Source results are cached for 7 days, so repeating a search does not use up your quota. You can turn the cache off per search.
