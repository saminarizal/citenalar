---
title: Installation guide
description: Installing, first run and removing CiteNalar on Windows and macOS.
---

> CiteNalar's installers are **not digitally signed yet**. Windows and macOS will warn you when you open them. The steps below explain how to continue safely: always compare the file's SHA-256 with the value on the Download page.

## Windows

1. Download `CiteNalar-win-x64.exe` from the [Download page](/en/download/).
2. Check the checksum in PowerShell: `Get-FileHash .\CiteNalar-win-x64.exe -Algorithm SHA256`. The result must match the SHA-256 value on the Download page.
3. Run the installer. If "Windows protected your PC" appears, choose **More info**, then **Run anyway**.
4. CiteNalar is installed for your user only, in `%LOCALAPPDATA%\Programs\CiteNalar`, without administrator rights.

## macOS

1. Download `CiteNalar-macos-arm64.dmg` from the [Download page](/en/download/).
2. Check the checksum in Terminal: `shasum -a 256 CiteNalar-macos-arm64.dmg`.
3. Open the DMG and drag **CiteNalar** to **Applications**.
4. Open CiteNalar with a right-click, choose **Open**, then **Open** again. If it is still blocked, go to **System Settings → Privacy & Security** and choose **Open Anyway**.

## Local AI component

The installer is complete: the local AI component (PyTorch and Transformers) for judging claim support (M7) and Buat paragraf (draft a paragraph) is installed with it. There is nothing to choose or download separately. AI models (NLI and embedding) are still downloaded from **Model AI**.


## First run

1. The Dashboard shows the AI Engine status. The app starts the engine automatically.
2. Open **Model AI** and download the embedding and NLI models. Model integrity is checked after download.
3. Open **API Akademik** (academic APIs). Add a contact email (sent to Crossref and PubMed/NCBI as their guidelines ask) and any API keys you have. See [API configuration](/en/docs/api-configuration/).
4. Create a project, import a manuscript, then run a verification. See [Verifying citations](/en/docs/verifying-citations/).

The app interface is in Indonesian for now; screen names are given in Indonesian above.

## Removing

- **Windows:** Settings → Apps → CiteNalar → Uninstall.
- **macOS:** move CiteNalar from Applications to the Trash.

Project data, history and models are **not** removed. Delete the folder manually if you want to clean up:

- Windows: `%LOCALAPPDATA%\CiteNalar`
- macOS: `~/Library/CiteNalar`

API keys are kept in the operating system's secret storage. Remove them from the **API Akademik** screen before uninstalling.
