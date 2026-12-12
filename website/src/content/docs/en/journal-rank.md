---
title: Journal rank (Scopus and SINTA)
description: How CiteNalar shows Scopus quartiles Q1–Q4 and SINTA ranks 1–6, where the data comes from, and its limits.
order: 6
---

In **Search**, **Citation recommendations** and the **Verification** detail panel, each journal can carry a label:

- **Scopus Q1–Q4**: the journal's best quartile in its Scopus categories according to SCImago (SJR Best Quartile).
- **SINTA 1–6**: the Indonesian national accreditation rank according to the SINTA site.

Both labels can also filter results, for example only Q1–Q2 or only SINTA 1–2. A **No rank** option covers journals that have neither.

A rank describes the **journal**, not whether an article is correct or supports your claim. An article in a Q1 journal can still fail to support a claim.

## Scopus quartile: import SJR data once a year

CiteNalar does not download SCImago data automatically, because SCImago does not allow automated downloads of its export page. Instead:

1. Open **Pengaturan › Peringkat jurnal** (Settings › Journal rank) and press **Buka SCImago**.
2. On scimagojr.com, open **Journal Rankings** and press **Download data**. The file is a CSV.
3. Back in CiteNalar, press **Impor CSV SJR** and pick that file.

The data is processed and stored on your computer. Journals are matched by ISSN, or by journal name when there is no ISSN. Import again after SCImago publishes a new edition, usually once a year.

If a journal is missing from the SJR data, then:

- it may not be indexed in Scopus;
- it may be newly indexed and not have a quartile yet; or
- its ISSN in the metadata may differ from the one SCImago uses.

The SJR quartile can differ from the CiteScore quartile on Scopus, because they are based on different indicators.

## SINTA rank: checked on the SINTA site

SINTA has no official API. When the **Cek akreditasi SINTA** switch in Settings is on, CiteNalar looks up the journal's ISSN on the public sinta.kemdiktisaintek.go.id site:

- Only the ISSN is sent.
- Journals that SCImago lists as published outside Indonesia are not checked.
- Results are kept for 30 days. Journals that were not found are checked again after 7 days.

The SINTA site may refuse access from outside Indonesia or through a VPN, and its layout can change. When that happens the status shows as **cannot be checked**, not "not accredited", with a **Cek manual** (check manually) link to SINTA.

A SINTA rank applies to a specific range of volumes under its accreditation decree. For official purposes, check the journal's SINTA profile and its accreditation certificate.
