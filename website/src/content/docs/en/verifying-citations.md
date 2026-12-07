---
title: Verifying citations
description: The five verification steps in the app, and how to read the evidence panel.
order: 3
---

Open **Verifikasi sitasi** (citation verification). Its first step lists every manuscript in the project as cards or a list: import a new one with **Impor dokumen**, pick one, then press **Ekstrak sitasi** (extract citations). The ⋮ menu on each manuscript has **Lihat riwayat verifikasi** (verification history) and **Hapus dari proyek** (remove from project; the original file and its verification history are kept). Since 0.1.7 the **Dokumen** menu is part of this page.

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

## 6. Retractions, recommendations and commented manuscripts

- **Ditarik** (retracted): if a cited publication has been retracted (publisher and Retraction Watch data via Crossref), the result gets a red mark and a link to the notice. The status does not change, but the work should not be cited as support. Expressions of concern and corrections are marked too.
- **Cari sitasi pengganti** (find a replacement citation): for citations that need review, this button opens Citation recommendations with the same claim. The search and candidate assessment run in the background: you can open other menus, progress shows in the status bar, and a notification appears when it finishes. Results are kept only while the app is open.
- **Buat paragraf** (draft a paragraph, experiment): in Citation recommendations, tick up to five assessed candidates and press *Buat paragraf*. A local LLM (Ollama on your computer) writes a paragraph only from their evidence sentences, with citations from metadata. Each sentence is traced to its sources; unsupported ones are left out, and combined conclusions no single source supports are flagged *Sintesis: periksa* (synthesis: check). Requires Ollama and the `qwen2.5:3b` model; treat the result as a draft.
- **Commented manuscript**: in Research reports, choose the *Naskah + komentar* (manuscript + comments) format to get a copy of your Word manuscript with a comment at each citation that needs review. The original is not changed; .docx files only.

## Tips

- Start with M1 to find problematic references, then run M7 to judge claim support.
- Treat every status as a pointer to check, not a verdict.
