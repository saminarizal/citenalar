---
title: System requirements
description: The hardware and operating systems CiteNalar needs, based on the builds tested so far.
---

> The sizes below are approximate; the exact size of each file is shown on the Download page. Memory needs and processing times have not been measured on real devices yet, so they are still targets.

## Windows

| | Requirement |
|---|---|
| Operating system | Windows 10 version 1809 (build 17763) or later, 64-bit (x64) |
| Extra component | Microsoft Edge WebView2 Runtime (included in Windows 11) |
| Processor | x64. Windows on ARM is not supported yet. |
| GPU | Not required. Models run on the CPU. |

## macOS

| | Requirement |
|---|---|
| Operating system | macOS 14 Sonoma or later (the AI component needs macOS 14) |
| Processor | Apple Silicon (M1 or later). Intel Macs are not supported because PyTorch no longer ships builds for them. |

## Disk space

| Part | Size |
|---|---|
| Windows installer / macOS DMG | ±229 MiB / ±461 MiB |
| Core AI Engine (installed) | ±90–110 MiB |
| AI component (PyTorch, Transformers; installed) | ±1 GiB |
| Embedding model (all-MiniLM-L6-v2) | ±91 MB, downloaded when you ask |
| NLI model (DeBERTa-v3-base) | ±740 MB, downloaded when you ask |

Allow at least 3 GB of free space for a full installation with both models, plus room for your project documents.

## Memory and connection

- RAM: 8 GB target. Metadata-only verification (M1) is much lighter than full HCV-RAG (M7).
- Internet is needed for searching, metadata verification and downloading models. Opening projects and saved verification results works offline.

## Optional models

The two models above are the defaults and cover every feature. The **Model AI** menu offers four optional models you can use when the device has enough RAM. CiteNalar uses at most half of the device's RAM; a model that does not fit is marked **RAM tidak cukup** (not enough RAM) and cannot be downloaded.

| Model | Purpose | Download | Working memory (measured) | 8 GB device |
|---|---|---|---|---|
| DeBERTa-v3-large (NLI) | Judges English claims; about 3 times slower | ±880 MB | ±1.3 GB | Yes |
| mDeBERTa-v3-base multilingual (NLI) | Judges Indonesian claims | ±580 MB | ±1.0 GB | Yes |
| multilingual-e5-base (embedding) | Relevance for Indonesian claims | ±1.1 GB | ±1.3 GB | Yes |
| BGE-M3 (embedding) | Multilingual relevance, heaviest | ±2.3 GB | ±2.2 GB | Yes, but not together with another optional model |

Working memory was measured in the CiteNalar Lab (memory increase after loading the model). Decision thresholds for the optional models are still provisional.

## Optional: a local LLM for traceable paraphrase

The traceable paraphrase experiment needs [Ollama](https://ollama.com/download) installed on the same computer, plus one model (e.g. `qwen2.5:3b`, ±2 GB of disk). No other feature needs it. Its speed on laptops without a GPU has not been measured yet; the panel in **AI models** measures it on your device.

## Not supported yet

Linux, Windows on ARM, Intel Macs and mobile devices.
