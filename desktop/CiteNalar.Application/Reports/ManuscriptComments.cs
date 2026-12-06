using CiteNalar.Application.Verification;
using CiteNalar.Domain.Documents;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Reports;

/// <summary>Satu komentar Word: ditempel pada <see cref="Marker"/> di dalam kalimat <see cref="Claim"/>.
/// Claim null = komentar ringkasan untuk seluruh naskah.</summary>
public sealed record ManuscriptAnnotation(string? Claim, string? Marker, string Text);

/// <summary>Hasil ekspor naskah berkomentar.</summary>
public sealed record ManuscriptExport(string FileName, byte[] Content, int Placed, int NotFound);

/// <summary>Menyusun isi komentar dari hasil verifikasi tersimpan. Teks dari template, bukan teks buatan AI.</summary>
public static class ManuscriptComments
{
    private const int MaxExplanation = 600;

    public static IReadOnlyList<ManuscriptAnnotation> Build(
        IReadOnlyList<VerificationResultRecord> results, bool onlyNeedsReview, string lang, DateTimeOffset verifiedAt)
    {
        ArgumentNullException.ThrowIfNull(results);
        var items = new List<ManuscriptAnnotation>();
        var seen = new HashSet<(string, string?)>();
        var commented = 0;
        foreach (var r in results)
        {
            var notices = NoticeFindings(r);
            var needsReview = r.FinalStatus != "supported" || notices.Count > 0;
            if (onlyNeedsReview && !needsReview) { continue; }
            if (!seen.Add((r.ClaimText.Trim(), r.Marker))) { continue; } // klaim + penanda sama: satu komentar
            items.Add(new ManuscriptAnnotation(r.ClaimText, r.Marker, Comment(r, notices, lang)));
            commented++;
        }
        items.Insert(0, new ManuscriptAnnotation(null, null, Summary(results, commented, onlyNeedsReview, lang, verifiedAt)));
        return items;
    }

    public static string Comment(VerificationResultRecord r, IReadOnlyList<FindingDto> notices, string lang)
    {
        ArgumentNullException.ThrowIfNull(r);
        ArgumentNullException.ThrowIfNull(notices);
        var en = lang == "en";
        var retracted = notices.Any(n => n.Type is "notice_retraction" or "notice_withdrawal");
        var head = $"CiteNalar: {ReportText.Status(r.FinalStatus, lang)}";
        if (retracted) { head += en ? " — the cited work has been RETRACTED" : " — karya yang dikutip telah DITARIK"; }
        var lines = new List<string> { head };
        var expl = r.Explanation.Trim();
        if (expl.Length > 0) { lines.Add(expl.Length <= MaxExplanation ? expl : expl[..MaxExplanation].TrimEnd() + "…"); }
        lines.AddRange(notices.Select(n => n.Detail));
        if (Advice(retracted ? "retracted" : r.FinalStatus, en) is { } a) { lines.Add(a); }
        return string.Join('\n', lines);
    }

    public static string? Advice(string status, bool en) => status switch
    {
        "retracted" => en ? "Do not cite it as support. If you still mention it, state that it was retracted."
                          : "Jangan dikutip sebagai pendukung. Bila tetap disebut, nyatakan bahwa karya ini telah ditarik.",
        "insufficient_evidence" => en ? "Suggestion: find a supporting citation in CiteNalar → Citation recommendations."
                                      : "Saran: cari sitasi pendukung di CiteNalar → Rekomendasi sitasi.",
        "unsupported" => en ? "The source discusses this point but does not match the claim; check the wording or the source."
                            : "Sumber membahas titik ini tetapi tidak cocok dengan klaim; periksa rumusan klaim atau sumbernya.",
        "contradictory" => en ? "The source states the opposite; recheck the claim." : "Sumber menyatakan sebaliknya; periksa kembali klaim ini.",
        "irrelevant_citation" => en ? "The source does not appear to discuss this claim." : "Sumber tampaknya tidak membahas klaim ini.",
        "invalid_metadata" => en ? "Check this reference entry (title, authors, year, venue or DOI)."
                                 : "Periksa entri daftar pustaka ini (judul, penulis, tahun, venue, atau DOI).",
        "suspected_fabricated" => en ? "Make sure this reference exists before using it."
                                     : "Pastikan referensi ini benar-benar ada sebelum dipakai.",
        "unverified" => en ? "The reference could not be checked automatically; check it manually."
                           : "Referensi tidak bisa dicek otomatis; periksa secara manual.",
        "error" => en ? "Processing failed; run the verification again." : "Gagal diproses; jalankan verifikasi lagi.",
        _ => null,
    };

    public static string Summary(IReadOnlyList<VerificationResultRecord> results, int commented, bool onlyNeedsReview, string lang,
        DateTimeOffset verifiedAt)
    {
        ArgumentNullException.ThrowIfNull(results);
        var en = lang == "en";
        var counts = results.GroupBy(r => r.FinalStatus)
            .OrderBy(g => Array.IndexOf(ReportText.Order, g.Key) is var i && i < 0 ? int.MaxValue : i)
            .Select(g => $"{g.Count()} {ReportText.Status(g.Key, lang).ToLowerInvariant()}");
        var date = ReportText.Date(verifiedAt, lang);
        var first = en
            ? $"CiteNalar checked {results.Count} citations on {date}: {string.Join(", ", counts)}."
            : $"CiteNalar memeriksa {results.Count} sitasi pada {date}: {string.Join(", ", counts)}.";
        var second = en
            ? $"{commented} comments mark {(onlyNeedsReview ? "citations that need review" : "every checked citation")}."
            : $"{commented} komentar menandai {(onlyNeedsReview ? "sitasi yang perlu ditinjau" : "setiap sitasi yang diperiksa")}.";
        var third = en
            ? "Comments are generated from source abstracts; scores are not calibrated. Read the source before changing the manuscript."
            : "Komentar dibuat otomatis dari abstrak sumber; skor belum dikalibrasi. Baca sumbernya sebelum mengubah naskah.";
        return string.Join('\n', first, second, third);
    }

    private static IReadOnlyList<FindingDto> NoticeFindings(VerificationResultRecord r) =>
        VerificationService.ParseResult(r)?.Result?.Decision.Findings
            .Where(f => f.Type.StartsWith("notice_", StringComparison.Ordinal)).ToList() ?? [];
}

/// <summary>Salinan naskah DOCX dengan komentar dari hasil verifikasi terakhir sebuah job.</summary>
public sealed class ManuscriptExportService(IWorkspaceStore store, IVerificationClient engine)
{
    public async Task<ManuscriptExport> ExportAsync(Guid projectId, Guid jobId, bool onlyNeedsReview, string lang,
        CancellationToken ct = default)
    {
        var latest = (await store.ListLatestJobResultsAsync(projectId, ct).ConfigureAwait(false))
            .FirstOrDefault(l => l.Job.Id == jobId) ?? throw new InvalidOperationException("Hasil verifikasi tidak ditemukan.");
        var doc = latest.Job.DocumentId is { } d ? await store.GetDocumentAsync(d, ct).ConfigureAwait(false) : null;
        if (doc is null) { throw new InvalidOperationException("Verifikasi ini tidak berasal dari dokumen."); }
        if (!doc.FileName.EndsWith(".docx", StringComparison.OrdinalIgnoreCase))
        {
            throw new NotSupportedException($"{doc.FileName}: komentar hanya bisa ditambahkan ke naskah Word (.docx).");
        }
        var notes = ManuscriptComments.Build(latest.Results, onlyNeedsReview, lang, latest.Job.FinishedAt ?? latest.Job.StartedAt);
        var res = await engine.AnnotateDocxAsync(new AnnotateRequestDto(doc.StoredPath,
            notes.Select(n => new DocxAnnotationDto(n.Claim, n.Marker, n.Text)).ToList()), ct).ConfigureAwait(false);
        return new ManuscriptExport(FileNameFor(doc.FileName), Convert.FromBase64String(res.ContentBase64), res.Report.Placed,
            res.Report.NotFound);
    }

    /// <summary>Nama dari nama naskah asli (bukan nama hash di folder data): "Bab 2 (CiteNalar).docx".</summary>
    public static string FileNameFor(string original)
    {
        var stem = Path.GetFileNameWithoutExtension(original ?? "");
        var safe = new string(stem.Where(c => char.IsLetterOrDigit(c) || c is ' ' or '.' or '_' or '-').ToArray()).Trim();
        return $"{(safe.Length == 0 ? "naskah" : safe)} (CiteNalar).docx";
    }
}
