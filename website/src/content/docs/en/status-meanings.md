---
title: Status meanings
description: What each verification and recommendation status means in plain words, how CiteNalar decides it, and what you should do.
order: 4
---

The app shows statuses in Indonesian; the Indonesian label is given in brackets.

Every citation is checked twice:

1. **Does the publication really exist, and is it written correctly?** This is the metadata check: title, authors, year, venue and DOI are matched against academic sources.
2. **Does its content support the sentence that cites it?** The sentence in your manuscript is compared with the publication's abstract by an AI model running on your computer.

The status combines both answers. The same explanation is in the app: open a citation's detail panel and read the **Apa artinya?** (what does it mean?) box, or press **Arti status** (status meanings) above the list.

## Safe to use

| Status | What it means | What you should do |
|---|---|---|
| **Supported** (*Didukung*) | The source states what you claim. The publication exists, its reference data matches, and a sentence in the source states your claim. | Nothing. For an important claim, still read the evidence sentence. |

## Needs fixing

| Status | What it means | What you should do |
|---|---|---|
| **Unsupported** (*Tidak didukung*) | The source covers the same topic but does not state your claim. Usually the claim is stronger, broader or more specific than the source's findings. | Compare the claim with the evidence sentence. Align the claim, or find another source in citation recommendations. |
| **Contradictory** (*Bertentangan*) | The source states the opposite of your claim. Citing it as support would mislead readers. | Read the source. Fix the claim, or say that there is a differing finding ("However, X reports the opposite"). |
| **Invalid metadata** (*Metadata tidak valid*) | The publication exists, but the reference data you wrote is badly wrong, such as a DOI belonging to another work or a title that differs a lot. | Copy the correct data from the metadata table and fix the entry in your reference list. |
| **Irrelevant citation** (*Sitasi tidak relevan*) | The publication exists and is written correctly, but its topic is unrelated to the claim. Common causes: reference numbers swapped or shifted during revision, or a source cited too generally. | Check whether the reference number was swapped. Replace it with a source on this claim. |
| **Suspected fabricated** (*Diduga fabrikasi*) | This reference probably does not exist: at least two independent signs, such as an unregistered DOI and a title not found in two sources. This is a suspicion, not a verdict. | Search for the title manually on Google Scholar or the publisher's site. If it really does not exist, remove it and use a legitimate source. |

## Check manually (not an accusation)

| Status | What it means | What you should do |
|---|---|---|
| **Unverified** (*Tidak terverifikasi*) | The selected sources could not confirm that it exists. This is common for books, reports, websites, proceedings or unindexed journals. | Check the title and DOI spelling. Add search sources and run again, or check manually. |
| **Insufficient evidence** (*Bukti tidak cukup*) | The publication exists, but its abstract is not enough to judge. The abstract neither states nor contradicts your claim; support may be in the full text. | Read the full text, especially the results and discussion. If you find no support, look for another source. |
| **Not assessed** (*Belum dinilai*) | Existence was checked but content was not, because the AI models are not installed, the method was metadata-only (M1), or the source has no abstract. | Download the models in Model AI, then verify with method M7. |
| **Failed** (*Gagal diproses*) | A technical error occurred, such as a source that could not be reached. This says nothing about the reference. | Run the verification again. If it repeats, check your connection and the source status under academic APIs. |

**Retracted** (*Ditarik*) can appear next to any status: the publisher withdrew the work. Do not cite it as support; if you still mention it, say that it was retracted.

## How CiteNalar decides

| Status | Rule |
|---|---|
| Supported | Support (NLI entailment) score at least 0.50 and higher than the contradiction score. |
| Contradictory | Contradiction score at least 0.50 and higher than the support score. |
| Irrelevant citation | Topic similarity between the claim and title+abstract below 0.25, and no text passage similar enough. |
| Insufficient evidence | Support score from the abstract below 0.50 without signs of contradiction, or no readable text. |
| Unsupported | As above, but on sufficient text (not only an abstract). |
| Invalid metadata | A serious error in the DOI or title. |
| Suspected fabricated | At least two independent fabrication indicators. |

Example: a sentence about maintaining telecommunication towers cites a review of GIS in agriculture. The publication is found and all its metadata matches, but the topic similarity is only 0.16, below the 0.25 limit. The status is **Irrelevant citation**: the reference is real but placed on the wrong sentence.

### Minor metadata errors

A year that is off by one, or an author name spelled differently, does not automatically make the status *Invalid metadata*. Such errors are still recorded as findings in the evidence panel, and the status follows the support judgement.

### Why are some statuses "not an accusation"?

Academic sources do not cover every publication, and an abstract does not contain everything in a paper. When the evidence is not enough, CiteNalar abstains rather than guess. Missing data is never treated as evidence of fabrication.

### Provisional thresholds

The current decision thresholds have not been calibrated on a labelled dataset. The evidence panel marks such decisions as *provisional*. For scores close to a threshold, check manually.

## Statuses in citation recommendations

In citation recommendations a status answers one question: **can this candidate back your claim?** Candidates come from academic search, so their existence is not checked again.

| Status | Meaning for a candidate |
|---|---|
| **Supported** | Can be used as a supporting citation. Read the evidence sentence first, then check the original source. |
| **Insufficient evidence** | The abstract is not enough to judge. Read the full text before using it. |
| **Unsupported** | Covers the same topic but does not state your claim. Do not use it to back the claim. |
| **Contradictory** | States the opposite of your claim. Useful as a counter-argument, not as support. |
| **Irrelevant citation** | Its topic differs from your claim. Ignore this candidate. |
| **Not assessed** | Content not judged because the AI models are not installed or the source has no abstract. |
