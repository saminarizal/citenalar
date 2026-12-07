---
title: Privacy
description: What data stays on your computer, what is sent to academic sources, and what this website does.
---

## The CiteNalar app

**Stays on your computer:**

- Manuscripts and documents you import, including their full text.
- Claims, verification results, evidence, reports, projects and history.
- AI models and all of their processing.

**Sent to the academic sources you choose:**

- When searching: your query and filters.
- When verifying: the reference's DOI, title, author names and year. Manuscript content and claim sentences are not sent.
- When checking retractions: publication DOIs, to Crossref.
- When looking for citation recommendations: keywords built from the claim, or the query you type yourself.
- Your contact email, if you provide one, to Crossref and PubMed/NCBI as their guidelines ask.
- Your API keys, only to the provider each key belongs to.

**Sent to Zotero, only if you connect it:** your Zotero API key, and the metadata (title, authors, year, venue, DOI, abstract) of publications you choose to send. Importing from Zotero only reads your library.

**Traceable paraphrase (experiment):** uses Ollama, which you install yourself on this computer. CiteNalar only connects to a local address (127.0.0.1/localhost), so source sentences and results are not sent to outside AI services.

Each source's terms and privacy policy apply. Links to their official documentation are on [Academic sources](/en/academic-sources/).

**None of the following:**

- accounts, logins or CiteNalar servers,
- telemetry, analytics or automatic crash reports,
- uploads of documents to third-party AI services.

API keys are encrypted by the operating system (DPAPI on Windows, Keychain on macOS). Keys are never written to the database, configuration files or logs. The AI Engine only accepts connections from your own computer (127.0.0.1) with a random session token.

AI models are downloaded from Hugging Face only when you ask. The local AI component (PyTorch and Transformers) is downloaded from the CiteNalar release page on GitHub only when you press **Unduh komponen AI** (download AI component). That request carries none of your data; GitHub only sees your IP address and the file requested.

## This website

- A static site with no cookies, no analytics and no third-party scripts. Fonts are served from this site itself.
- The only data stored in your browser is your light/dark theme choice (`localStorage`).
- The website does not process any documents.
- The Download page is built from public GitHub Releases data. When you download, the file comes directly from GitHub, and GitHub's privacy policy applies.

## Contact

Privacy questions can be raised through [GitHub Issues](https://github.com/saminarizal/citenalar/issues).
