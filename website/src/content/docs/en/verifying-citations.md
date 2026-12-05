---
title: Verifying citations
description: The five verification steps in the app, and how to read the evidence panel.
order: 3
---

Open **Verifikasi sitasi** (citation verification), or press **Verifikasi** on a document under **Dokumen**.

## 1. Choose a document and extract

CiteNalar parses the manuscript, detects the citation style (numeric or author-year), then splits the reference list into entries. A summary shows how many citations were mapped automatically, how many are ambiguous, and how many did not match.

## 2. Review the extraction

This step decides the quality of the results, so do not skip it.

- **Citation mapping.** For ambiguous or unmatched citations, pick the right reference from the list, or leave it empty to exclude it. Ambiguous citations are never mapped automatically.
- **Reference list.** Fix the DOI, title or year if parsing got them wrong. The values you correct are the ones that get verified.

Citations with several references, such as `[2–4]`, are split into one pair per reference, so each reference is judged on its own.

## 3. Configure

- **Method.** *Full HCV-RAG* (M7) when the AI component and both models are installed; otherwise *Metadata only* (M1).
- **Metadata sources.** Choose which sources to contact. More than one is recommended: *Suspected fabricated* requires at least two sources that answered.
- **Explanation language.** Indonesian or English.

This screen also states what is sent: only the reference's DOI, title, authors and year.

## 4. Run

Progress is shown per phase: checking references, then judging claim support. If you cancel midway, finished results are kept.

## 5. Read the results

Each citation gets one of the [eight statuses](/en/docs/status-meanings/), or *Gagal diproses* (failed) if there was a technical error, such as a source that could not be reached. Filter the results by status, then open the **evidence panel** to see:

- the claim and the reference being judged,
- the check of each metadata field and the fabrication indicators,
- the sources asked and what they answered,
- evidence passages, retrieval scores and NLI scores (entailment, neutral, contradiction),
- the decision rule that applied, and whether the thresholds are still provisional,
- the explanation in the language you chose.

Export the report as **HTML** (print to PDF from your browser), **CSV** or **JSON**. Reports are saved in the `exports` folder inside CiteNalar's data folder.

Finished results can be reopened any time under **Riwayat verifikasi** (verification history), also offline.

## Tips

- Start with M1 to find problematic references, then run M7 to judge claim support.
- Treat every status as a pointer to check, not a verdict.
