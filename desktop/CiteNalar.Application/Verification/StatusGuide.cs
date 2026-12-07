namespace CiteNalar.Application.Verification;

/// <summary>Kelompok status untuk pembaca: aman, perlu diperbaiki, atau perlu dicek manual (bukan tuduhan).</summary>
public enum StatusGroup
{
    Ok,
    Fix,
    Check,
}

/// <summary>
/// Penjelasan satu status dalam bahasa sehari-hari.
/// <see cref="Short"/>: satu kalimat (tooltip, legenda). <see cref="Meaning"/>: apa artinya bagi naskah.
/// <see cref="Decided"/>: cara CiteNalar memutuskannya (ambang sementara, belum dikalibrasi).
/// <see cref="Actions"/>: yang sebaiknya dilakukan penulis. <see cref="ForSearch"/>: arti status untuk kandidat di
/// Rekomendasi sitasi (null bila status itu tidak muncul di sana).
/// </summary>
public sealed record StatusInfo(
    string Status,
    string Label,
    StatusGroup Group,
    string Short,
    string Meaning,
    string Decided,
    IReadOnlyList<string> Actions,
    string? ForSearch)
{
    /// <summary>Status abstain: sistem tidak bisa memastikan, jadi tidak boleh dibaca sebagai tuduhan.</summary>
    public bool NotAnAccusation => Group == StatusGroup.Check;
}

/// <summary>
/// Satu sumber penjelasan status untuk aplikasi (panel detail, panduan Arti status, tooltip). Teks yang sama dipakai
/// di laporan (ai-engine app/explainability) dan halaman portal Arti status; ubah ketiganya bersama.
/// </summary>
public static class StatusGuide
{
    public static readonly IReadOnlyList<StatusInfo> All =
    [
        new("supported", "Didukung", StatusGroup.Ok,
            "Sumber menyatakan hal yang Anda klaim.",
            "Publikasinya ada, data referensinya cocok, dan ada kalimat di sumber yang menyatakan klaim Anda.",
            "Skor dukungan (NLI) minimal 0,50 dan lebih tinggi daripada skor bertentangan.",
            ["Tidak perlu tindakan.", "Untuk klaim yang penting, tetap baca kalimat buktinya."],
            "Bisa dipakai sebagai sitasi pendukung. Baca kalimat buktinya dulu, lalu cek sumber aslinya."),
        new("unsupported", "Tidak didukung", StatusGroup.Fix,
            "Sumber membahas topik yang sama, tetapi tidak menyatakan klaim Anda.",
            "Sumbernya relevan dan teksnya bisa dibaca, tetapi tidak ada kalimat yang menyatakan klaim seperti yang Anda tulis. Biasanya klaim lebih kuat, lebih umum, atau lebih spesifik daripada temuan sumbernya.",
            "Topiknya relevan, tetapi skor dukungan (NLI) di bawah 0,50 pada teks yang tersedia.",
            ["Bandingkan rumusan klaim dengan kalimat bukti.", "Sesuaikan klaim dengan temuan sumber, atau cari sumber lain di Rekomendasi sitasi."],
            "Membahas topik yang sama tetapi tidak menyatakan klaim Anda. Jangan dipakai sebagai penopang klaim."),
        new("contradictory", "Bertentangan", StatusGroup.Fix,
            "Sumber menyatakan kebalikan dari klaim Anda.",
            "Ada kalimat di sumber yang membantah atau berlawanan dengan klaim. Mengutipnya sebagai pendukung akan menyesatkan pembaca.",
            "Skor bertentangan (NLI) minimal 0,50 dan lebih tinggi daripada skor dukungan.",
            ["Baca kalimat buktinya dan sumber aslinya.", "Perbaiki klaim, atau tulis bahwa ada temuan yang berbeda (mis. \"Namun, X melaporkan sebaliknya\")."],
            "Menyatakan kebalikan klaim Anda. Bisa berguna sebagai kontra-argumen, bukan sebagai penopang."),
        new("invalid_metadata", "Metadata tidak valid", StatusGroup.Fix,
            "Publikasinya ada, tetapi data referensi yang Anda tulis salah.",
            "Publikasi yang dimaksud ditemukan, tetapi ada kesalahan berat di entri daftar pustaka, misalnya DOI milik karya lain atau judul yang jauh berbeda.",
            "Kesalahan berat pada DOI atau judul. Kesalahan ringan (tahun meleset satu, ejaan nama penulis) hanya dicatat sebagai temuan dan tidak mengubah status.",
            ["Salin data yang benar dari tabel Pengecekan metadata.", "Perbaiki entri itu di daftar pustaka naskah."],
            null),
        new("irrelevant_citation", "Sitasi tidak relevan", StatusGroup.Fix,
            "Publikasinya ada, tetapi topiknya tidak berhubungan dengan klaim.",
            "Referensinya asli dan ditulis benar, tetapi sumber itu membahas hal lain. Penyebab yang sering: nomor referensi tertukar atau bergeser saat naskah direvisi, atau sumber dikutip terlalu umum.",
            "Kemiripan topik antara klaim dan judul+abstrak di bawah 0,25, dan tidak ada potongan teks yang cukup mirip dengan klaim.",
            ["Cek apakah nomor referensinya tertukar dengan entri lain.", "Ganti dengan sumber yang membahas klaim ini (Rekomendasi sitasi)."],
            "Topiknya berbeda dari klaim Anda. Abaikan kandidat ini."),
        new("suspected_fabricated", "Diduga fabrikasi", StatusGroup.Fix,
            "Referensi ini kemungkinan tidak ada.",
            "Minimal dua tanda yang saling lepas menunjukkan publikasi ini tidak ada, misalnya DOI tidak terdaftar dan judulnya tidak ditemukan di dua sumber akademik. Ini masih dugaan, bukan putusan.",
            "Minimal dua indikator fabrikasi yang independen. Satu indikator saja tidak cukup.",
            ["Cari judulnya secara manual di Google Scholar atau situs penerbit.", "Bila memang tidak ada, hapus referensi itu dan ganti dengan sumber yang sah."],
            null),
        new("unverified", "Tidak terverifikasi", StatusGroup.Check,
            "Keberadaannya tidak bisa dipastikan. Ini bukan tuduhan.",
            "Sumber akademik yang dipilih tidak bisa memastikan keberadaan atau isi publikasi. Ini sering terjadi pada buku, laporan, situs web, prosiding, atau jurnal yang tidak terindeks.",
            "Tidak ditemukan kecocokan yang cukup, tetapi juga tidak ada dua tanda fabrikasi. CiteNalar memilih abstain daripada menebak.",
            ["Periksa ejaan judul dan DOI di daftar pustaka.", "Tambah sumber pencarian (mis. Semantic Scholar, Scopus) lalu jalankan lagi, atau cek secara manual."],
            null),
        new("insufficient_evidence", "Bukti tidak cukup", StatusGroup.Check,
            "Publikasinya ada, tetapi abstraknya tidak cukup untuk menilai klaim. Ini bukan tuduhan.",
            "CiteNalar hanya membaca abstrak, atau abstraknya tidak tersedia. Abstrak tidak menyatakan klaim Anda tetapi juga tidak membantahnya, jadi dukungannya bisa saja ada di teks lengkap.",
            "Skor dukungan (NLI) dari abstrak di bawah 0,50 tanpa tanda bertentangan, atau tidak ada teks yang bisa dibaca.",
            ["Baca teks lengkap sumbernya, terutama bagian hasil dan pembahasan.", "Bila tidak menemukan dukungan, cari sumber lain di Rekomendasi sitasi."],
            "Abstraknya tidak cukup untuk menilai. Baca teks lengkapnya sebelum dipakai."),
        new("not_assessed", "Belum dinilai", StatusGroup.Check,
            "Kesesuaian isi belum dinilai.",
            "Keberadaan publikasi sudah dicek, tetapi kesesuaian isinya dengan klaim belum, karena model AI belum terpasang, metode yang dipakai hanya metadata (M1), atau sumber tidak menyediakan abstrak.",
            "Penilaian isi tidak dijalankan.",
            ["Unduh model di menu Model AI, lalu jalankan verifikasi dengan metode M7."],
            "Isinya belum dinilai karena model AI belum terpasang atau sumber tidak menyediakan abstrak."),
        new("error", "Gagal diproses", StatusGroup.Check,
            "Terjadi galat teknis; item ini belum selesai diperiksa.",
            "Pemeriksaan berhenti di tengah jalan, misalnya karena sumber akademik tidak bisa dihubungi atau batas permintaan tercapai. Status ini tidak mengatakan apa pun tentang referensinya.",
            "Galat saat menghubungi sumber atau menjalankan model.",
            ["Jalankan verifikasi lagi.", "Bila berulang, periksa koneksi internet dan status sumber di menu API akademik."],
            null),
    ];

    /// <summary>Catatan editorial yang bisa muncul di samping status apa pun.</summary>
    public const string RetractedNote =
        "Ditarik (retracted): penerbit menarik karya ini. Jangan dikutip sebagai pendukung; bila tetap disebut, nyatakan bahwa karya ini telah ditarik.";

    public const string ThresholdNote =
        "Ambang keputusan masih sementara dan belum dikalibrasi pada data berlabel. Untuk skor yang dekat dengan ambang, cek manual.";

    private static readonly Dictionary<string, StatusInfo> ByStatus = All.ToDictionary(s => s.Status, StringComparer.Ordinal);

    public static StatusInfo? Of(string? status) => status is not null && ByStatus.TryGetValue(status, out var s) ? s : null;

    public static string GroupTitle(StatusGroup g) => g switch
    {
        StatusGroup.Ok => "Aman dipakai",
        StatusGroup.Fix => "Perlu diperbaiki",
        _ => "Perlu dicek manual (bukan tuduhan)",
    };

    public static string GroupText(StatusGroup g) => g switch
    {
        StatusGroup.Ok => "Sumber mendukung klaim.",
        StatusGroup.Fix => "Ada masalah pada referensi atau kesesuaian isinya.",
        _ => "CiteNalar tidak bisa memastikan. Ketiadaan data tidak pernah dianggap bukti kesalahan.",
    };
}
