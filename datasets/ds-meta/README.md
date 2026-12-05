# DS-META — datasheet (v0.1.0, belum dibekukan)

Dataset untuk RQ1 (keberadaan/metadata/fabrikasi) dan RQ5 (evaluasi provider). Cara membangun: docs/24 §6.

| Aspek | Isi |
|---|---|
| Sumber | Sampel acak karya jurnal dari Crossref REST API (`sample`, tipe `journal-article`, 2000–2024). Metadata Crossref berlisensi CC0. |
| Isi | Per karya: 1 referensi valid (natural) + 1 perturbasi sintetis; + referensi fiktif sintetis tiap 5 karya. |
| Label | `meta_label` ∈ {valid, incorrect_title, incorrect_author, incorrect_year, incorrect_venue, invalid_doi, fabricated}; `ground_truth` = pemetaan ke 8 status (docs/24 §6). |
| Split | val/test 50/50, grouped per karya seed (hash DOI). Tanpa train (tidak ada fine-tuning). |
| Berkas beku | `seeds.jsonl` (sampel Crossref + tanggal ambil), `ds-meta.jsonl`, `ds-meta.build.json`; sha256 dicatat di laporan run. |
| Batasan | Perturbasi sintetis tidak mewakili seluruh pola kesalahan alami. Referensi fiktif disusun dari potongan judul dan nama nyata, jadi realistis tetapi tidak meniru pola generasi LLM tertentu. Sampel Crossref condong ke penerbit yang mendaftarkan metadata lengkap. Hasil **natural vs synthetic dilaporkan terpisah**. |
| Pengecualian kebijakan repo | Dataset ini di-commit karena hanya berisi metadata CC0 + perturbasi buatan sendiri (berbeda dari data riset lain di `datasets/`). |
