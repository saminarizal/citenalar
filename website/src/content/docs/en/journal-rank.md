---
title: Journal rank (Scopus and SINTA)
description: How CiteNalar shows Scopus quartiles Q1–Q4 and SINTA ranks 1–6 automatically, where the data comes from, and its limits.
order: 6
---

In **Search**, **Citation recommendations** and the **Verification** detail panel, each journal can carry a label:

- **Scopus Q1–Q4**: the journal's quartile according to Scopus, computed from its CiteScore percentile in its Scopus subjects.
- **Scopus** (no quartile): the journal is indexed in Scopus, but its percentile data was not available.
- **Scopus nonaktif** (inactive): the journal was indexed in Scopus, but Scopus no longer updates it, usually because it was discontinued.
- **SINTA 1–6**: the Indonesian national accreditation rank according to the SINTA site.

Both labels can also filter results, for example only Q1–Q2 or only SINTA 1–2. A **No rank** option covers journals that have neither. Everything is automatic; there is no file to download or import.

A rank describes the **journal**, not whether an article is correct or supports your claim. An article in a Q1 journal can still fail to support a claim.

## Scopus quartile: through the Scopus API

CiteNalar uses the **Elsevier API key** you set under **API akademik** (academic APIs). The key is free for non-commercial use.

- Each journal is looked up by ISSN in the Scopus Serial Title API, and the result is kept for 60 days.
- The quartile comes from the subject with the highest percentile: Q1 = percentile 75–99, Q2 = 50–74, Q3 = 25–49, Q4 = 0–24.
- The CiteScore value links to the journal's Scopus page.

### Journals discontinued by Scopus

A journal discontinued by Scopus still shows up in the Scopus API with its old quartile. Its older articles stay indexed, but articles after its last covered issue do not. So CiteNalar marks a journal **Scopus nonaktif** when its latest complete CiteScore is older than the newest CiteScore year. CiteScore comes out every year around June, so in December 2026 the newest year is 2025. If a journal has no CiteScore, the end year of its coverage is used.

Inactive journals do not match the Q1–Q4 filters. The detail panel still shows the old quartile with its year. This label is an estimate from Scopus data, not an official list. Before submitting, check the journal's status on its Scopus page or in Elsevier's *Discontinued Sources* list.

Three other things to know:

- This is the **CiteScore quartile** that Scopus itself shows. It can differ from the **SJR quartile** from SCImago. If your institution requires the SJR quartile, also check scimagojr.com.
- Some API keys, especially those used outside a Scopus-subscribing campus network, do not get CiteScore percentile data. In that case the journal is still marked **Scopus** (indexed), without a quartile.
- Elsevier API key quotas are counted per week. CiteNalar checks each journal once and keeps the result, so it uses little quota.

CiteNalar does not take data from SCImago, because SCImago disallows automated downloads of its data and its site blocks non-browser applications.

## SINTA rank: checked on the SINTA site

SINTA has no official API. When the **Cek akreditasi SINTA** switch under **Pengaturan › Peringkat jurnal** (Settings › Journal rank) is on, CiteNalar looks up the journal's ISSN on the public sinta.kemdiktisaintek.go.id site:

- Only the ISSN is sent.
- Journals that OpenAlex lists as published outside Indonesia are not checked.
- Results are kept for 30 days. Journals that were not found are checked again after 7 days.

The SINTA site may refuse access from outside Indonesia or through a VPN, and its layout can change. When that happens the status shows as **cannot be checked**, not "not accredited", with a **Cek manual** (check manually) link to SINTA.

A SINTA rank applies to a specific range of volumes under its accreditation decree. For official purposes, check the journal's SINTA profile and its accreditation certificate.
