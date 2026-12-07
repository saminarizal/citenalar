---
title: Getting started
description: From installation to your first verification in a few steps.
order: 1
---

The app interface is in Indonesian for now; menu names are shown as they appear in the app, with a translation.

1. **Install CiteNalar** following the [installation guide](/en/installation/). Choose the *Full* (*Lengkap*) type if you want claim-support judgement.
2. **Open the app.** The Dashboard shows the AI Engine status. Wait until it is running.
3. **Download the models** under **Model AI**: the embedding model (±91 MB) and the NLI model (±740 MB). When the download finishes, run **Periksa integritas** (integrity check).
4. **Set up academic sources** under **API Akademik**. Add a contact email and any API keys you have, then press **Test Connection** for each source. See [API configuration](/en/docs/api-configuration/).
5. **Create a project** under **Proyek**, then **import a manuscript** (PDF, DOCX, TXT or Markdown) under **Verifikasi sitasi**.
6. **Verify citations** under **Verifikasi sitasi**. See [Verifying citations](/en/docs/verifying-citations/).

## Where is my data?

All data is stored on your computer:

- Windows: `%LOCALAPPDATA%\CiteNalar`
- macOS: `~/Library/CiteNalar`

This folder holds the project database, imported documents, models, exported reports and the search cache. API keys are not in this folder; they are kept in the operating system's secret storage.
