---
title: License
description: The licence of CiteNalar's code and the third-party components it uses.
---

## CiteNalar

CiteNalar's source code (the desktop app, the AI Engine and this website) is released under the [Apache License 2.0](https://github.com/saminarizal/citenalar/blob/main/LICENSE). You may use, modify and distribute it, including commercially, as long as you include the licence notice.

## AI models

Models are not bundled in the installers. They are downloaded from Hugging Face when you ask, at pinned versions (commits):

| Model | Purpose | Licence |
|---|---|---|
| sentence-transformers/all-MiniLM-L6-v2 | Embeddings for relevance and retrieval | Apache-2.0 |
| MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli | Natural Language Inference | MIT |
| MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli (optional) | Natural Language Inference, large | MIT |
| MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7 (optional) | Multilingual Natural Language Inference | MIT |
| intfloat/multilingual-e5-base (optional) | Multilingual embeddings | MIT |
| BAAI/bge-m3 (optional) | Multilingual embeddings | MIT |

## Third-party components

The app uses .NET MAUI, MudBlazor, Python, FastAPI, PyTorch, Transformers and other libraries under their own licences. The full list of Python packages with versions and licences is included in every build, in the `engine-manifest.json` file.

## Third-party data and services

- Metadata from academic sources is subject to each provider's terms. Crossref and OpenAlex metadata are CC0. Scopus data may not be redistributed.
- Non-commercial research datasets such as SciFact (CC BY-NC 2.0) are used only for evaluation and are not included in the app.
