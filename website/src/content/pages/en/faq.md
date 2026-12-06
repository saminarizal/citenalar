---
title: Frequently asked questions
description: Short answers about how CiteNalar works, privacy and its limitations.
---

## Can CiteNalar prove that a reference is fake?

No. CiteNalar shows indicators, and *Suspected fabricated* is only assigned when at least two independent indicators are found. Very recent, locally published or unindexed references may not be found even though they are real. Always check yourself before concluding.

## What is the difference between *Unverified* and *Suspected fabricated*?

*Unverified* means the selected sources could not confirm it; the system chose to abstain. It is not an accusation. *Suspected fabricated* needs evidence from several directions, such as a DOI that does not exist and a title not found in two sources.

## Is my manuscript uploaded to the internet?

No. The manuscript is processed on your computer. Only search queries and reference metadata (DOI, title, authors, year) are sent to academic sources. See [Privacy](/en/privacy/).

## Do I need API keys?

Not to get started. Crossref, Semantic Scholar and PubMed work without a key. OpenAlex requires a free key, and Scopus needs an Elsevier key plus an institutional subscription. See [API configuration](/en/docs/api-configuration/).

## Does CiteNalar search Google Scholar?

Not automatically. Google Scholar has no official API and forbids automated access. CiteNalar only opens a Google Scholar search in your browser.

## Does CiteNalar use ChatGPT or another online LLM?

No. Support is judged by NLI and embedding models running on your computer. Explanations are built from fixed templates, not from a generative model.

The only generative feature is the optional *traceable paraphrase* experiment, which uses Ollama installed by you on this computer, not an online service. Every sentence it writes is re-checked against its source sentences, and only supported sentences are kept.

## Why is my claim *Insufficient evidence* when the reference is correct?

CiteNalar currently reads only the reference's abstract. If the claim is supported by full-text content that is not in the abstract, the system cannot confirm it and abstains. Fetching open-access full text as extra evidence is in progress.

## Does it work for manuscripts in Indonesian?

Citation extraction and metadata verification work for Indonesian manuscripts. Claim support uses an English model, so results for claims written in Indonesian are not reliable yet.

## How accurate is CiteNalar?

Evaluation on the thesis dataset is in progress. Figures will be published on the [Research](/en/research/) page once the evaluation is complete, with confidence intervals and limitations.

## What does it cost?

It is free and open source (Apache-2.0). Some academic sources have their own quotas or subscriptions.

## Why does Windows or macOS warn me when installing?

The installers are not digitally signed yet. Compare the file's SHA-256 with the value on the [Download](/en/download/) page, then follow the [installation guide](/en/installation/).
