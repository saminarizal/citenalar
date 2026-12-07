---
title: Lisensi
description: Lisensi kode CiteNalar dan komponen pihak ketiga yang dipakainya.
---

## CiteNalar

Kode sumber CiteNalar (aplikasi desktop, AI Engine, dan website ini) dirilis di bawah [Apache License 2.0](https://github.com/saminarizal/citenalar/blob/main/LICENSE). Anda boleh memakai, mengubah, dan mendistribusikannya, termasuk untuk keperluan komersial, dengan menyertakan pemberitahuan lisensi.

## Model AI

Model tidak dibundel di installer. Model diunduh dari Hugging Face saat Anda memintanya, pada versi (commit) yang dikunci:

| Model | Fungsi | Lisensi |
|---|---|---|
| sentence-transformers/all-MiniLM-L6-v2 | Embedding untuk relevansi dan retrieval | Apache-2.0 |
| MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli | Natural Language Inference | MIT |
| MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli (opsional) | Natural Language Inference, versi large | MIT |
| MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7 (opsional) | Natural Language Inference multibahasa | MIT |
| intfloat/multilingual-e5-base (opsional) | Embedding multibahasa | MIT |
| BAAI/bge-m3 (opsional) | Embedding multibahasa | MIT |

## Komponen pihak ketiga

Aplikasi memakai .NET MAUI, MudBlazor, Python, FastAPI, PyTorch, Transformers, dan pustaka lain dengan lisensinya masing-masing. Daftar lengkap paket Python beserta versi dan lisensinya disertakan di setiap build, dalam berkas `engine-manifest.json`.

## Data dan layanan pihak ketiga

- Metadata dari sumber akademik tunduk pada ketentuan penyedianya masing-masing. Metadata Crossref dan OpenAlex berlisensi CC0. Data Scopus tidak boleh didistribusikan ulang.
- Dataset riset berlisensi non-komersial, seperti SciFact (CC BY-NC 2.0), hanya dipakai untuk evaluasi dan tidak disertakan dalam aplikasi.
