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
| Windows installer / macOS DMG | ±352 MiB / ±647 MiB |
| Core AI Engine (installed) | ±90–110 MiB |
| AI component (PyTorch, Transformers; installed) | ±1 GiB |
| Embedding model (all-MiniLM-L6-v2) | ±91 MB, downloaded when you ask |
| NLI model (DeBERTa-v3-base) | ±740 MB, downloaded when you ask |

Allow at least 3 GB of free space for a full installation with both models, plus room for your project documents.

## Memory and connection

- RAM: 8 GB target. Metadata-only verification (M1) is much lighter than full HCV-RAG (M7).
- Internet is needed for searching, metadata verification and downloading models. Opening projects and saved verification results works offline.

## Optional: a local LLM for traceable paraphrase

The traceable paraphrase experiment needs [Ollama](https://ollama.com/download) installed on the same computer, plus one model (e.g. `qwen2.5:3b`, ±2 GB of disk). No other feature needs it. Its speed on laptops without a GPU has not been measured yet; the panel in **AI models** measures it on your device.

## Not supported yet

Linux, Windows on ARM, Intel Macs and mobile devices.
