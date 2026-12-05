---
title: API configuration
description: Contact email and API keys for each academic source, and where to get them.
order: 5
---

All settings are under **API Akademik** (academic APIs). Keys are encrypted by the operating system and only sent to their own provider. To remove a key, clear the field and press **Simpan** (save).

## Contact email

Recommended. The email is sent to Crossref (the `mailto` parameter, to use the more stable *polite pool*) and to NCBI/PubMed (the `email` parameter), as both providers ask.

## Per source

| Source | Key needed? | How to get it |
|---|---|---|
| Crossref | No | Just add a contact email. [Crossref access documentation](https://crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/) |
| OpenAlex | Yes (free, daily allowance) | Follow the [OpenAlex authentication guide](https://help.openalex.org/api/authentication/). |
| Semantic Scholar | Optional | Request a key on the [Semantic Scholar API page](https://www.semanticscholar.org/product/api). Without a key you share a common pool that is often full. With a key, the limit is 1 request per second. |
| PubMed | Optional | An NCBI API key raises the request limit; see the [E-utilities documentation](https://www.ncbi.nlm.nih.gov/books/NBK25497/). |
| Scopus | Yes | Create a key on the [Elsevier Developer Portal](https://dev.elsevier.com/api_key_settings.html). Full data requires an institutional subscription: access from your campus network, or an *institutional token* if your institution provides one. |
| Google Scholar | — | No official API. CiteNalar only opens the search in your browser. |

After saving, press **Test Connection**. The result shows whether the source is available, whether the key was accepted, and the provider's message if something is wrong (for example, quota exhausted or subscription required).

## Quotas

Each provider has its own request limits. CiteNalar rate-limits requests per source and caches results for 7 days so quotas are not used up quickly. If a source runs out of quota, the other sources are still used and its status is shown.
