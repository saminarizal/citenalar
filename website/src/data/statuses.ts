import type { Lang } from "../i18n/ui";

// Selaras dengan StatusChip (Desktop) dan app/reporting (engine). Warna dari design tokens.
export const STATUSES = [
  { id: "supported", color: "var(--cn-status-supported-light)", dark: "var(--cn-status-supported-dark)",
    id_label: "Didukung", en_label: "Supported",
    id_desc: "Bukti yang dapat diakses mendukung klaim.", en_desc: "The accessible evidence supports the claim." },
  { id: "unsupported", color: "var(--cn-status-unsupported)",
    id_label: "Tidak didukung", en_label: "Unsupported",
    id_desc: "Bukti membahas hal yang sama, tetapi tidak mendukung klaim seperti yang ditulis.", en_desc: "The evidence discusses the same point but does not support the claim as written." },
  { id: "contradictory", color: "var(--cn-status-contradictory)",
    id_label: "Bertentangan", en_label: "Contradictory",
    id_desc: "Bukti menyatakan kebalikan dari klaim.", en_desc: "The evidence states the opposite of the claim." },
  { id: "invalid_metadata", color: "var(--cn-status-metadata)",
    id_label: "Metadata tidak valid", en_label: "Invalid metadata",
    id_desc: "Publikasinya ada, tetapi DOI, judul, penulis, tahun, atau venue yang dikutip salah.", en_desc: "The publication exists, but the cited DOI, title, authors, year or venue is wrong." },
  { id: "irrelevant_citation", color: "var(--cn-status-irrelevant)",
    id_label: "Sitasi tidak relevan", en_label: "Irrelevant citation",
    id_desc: "Publikasi yang dikutip tidak berhubungan dengan klaim.", en_desc: "The cited publication is unrelated to the claim." },
  { id: "suspected_fabricated", color: "var(--cn-status-fabricated)",
    id_label: "Diduga fabrikasi", en_label: "Suspected fabricated",
    id_desc: "Minimal dua indikator independen menunjukkan referensi ini mungkin tidak ada. Tetap periksa sendiri.", en_desc: "At least two independent indicators suggest the reference may not exist. Check it yourself." },
  { id: "unverified", color: "var(--cn-status-neutral)",
    id_label: "Tidak terverifikasi", en_label: "Unverified",
    id_desc: "Sumber yang dipilih tidak bisa memastikan. Ini bukan tuduhan.", en_desc: "The selected sources could not confirm it. This is not an accusation." },
  { id: "insufficient_evidence", color: "var(--cn-status-neutral)",
    id_label: "Bukti tidak cukup", en_label: "Insufficient evidence",
    id_desc: "Publikasinya ada, tetapi teks yang dapat diakses tidak cukup untuk menilai klaim. Ini bukan tuduhan.", en_desc: "The publication exists, but the accessible text is not enough to judge the claim. This is not an accusation." },
] as const;

export function statusLabel(lang: Lang, s: (typeof STATUSES)[number]): string {
  return lang === "id" ? s.id_label : s.en_label;
}
export function statusDesc(lang: Lang, s: (typeof STATUSES)[number]): string {
  return lang === "id" ? s.id_desc : s.en_desc;
}
