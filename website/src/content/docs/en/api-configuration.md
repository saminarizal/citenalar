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
| Google Scholar | — | No official API. Without SerpApi, CiteNalar only opens the search in your browser. |
| Google Scholar (via SerpApi) | Yes, optional (quota-based) | Sign up at [SerpApi](https://serpapi.com/users/sign_up) and copy the key from your account dashboard. See the section below. |

After saving, press **Test Connection**. The result shows whether the source is available, whether the key was accepted, and the provider's message if something is wrong (for example, quota exhausted or subscription required).

## Google Scholar through SerpApi

Google offers no official API for Google Scholar, and CiteNalar itself never fetches Google Scholar pages automatically. If you want Google Scholar results to appear directly in **Search** without importing a file, you can use **SerpApi**, a third-party service that retrieves Google Scholar results for you and returns them as data.

- **Your own choice.** SerpApi uses your account and key. Your search terms are sent to SerpApi, and use is governed by your SerpApi account terms.
- **Quota.** The SerpApi free plan gives 250 searches per month. Every 20 results use 1 search, and CiteNalar caps one query at 100 results (5 searches). **Test Connection** uses SerpApi's Account API, which does not use quota, and shows how many searches you have left.
- **Never ticked automatically.** Even with a saved key, you tick this source yourself in Search, so quota is not used by accident.
- **Syntax.** Keywords, `"phrases"`, `OR`, `-word`, title, author, journal name and year range are translated to Google Scholar syntax. ISSN filters are not supported. A DOI is searched as a keyword.
- **Data limits.**
  - Google's text snippet is **not an abstract**, so it is not stored and is never used as verification evidence.
  - Google Scholar often truncates author and journal names ("…"); truncated results carry a note.
  - A DOI is available only when it appears in the result link.
  - Citation counts are shown as "Google Scholar (via SerpApi)" with their retrieval date, and are not added to other sources.

## Quotas

Each provider has its own request limits. CiteNalar rate-limits requests per source and caches results for 7 days so quotas are not used up quickly. If a source runs out of quota, the other sources are still used and its status is shown.
