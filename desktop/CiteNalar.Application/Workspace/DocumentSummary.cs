using System.Globalization;
using System.Text.Json;
using CiteNalar.Domain.Documents;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Workspace;

/// <summary>Satu potongan bilah status di kartu dokumen.</summary>
public sealed record StatusSegment(string Status, int Count, double Percent);

/// <summary>Ringkasan satu dokumen untuk daftar naskah di Verifikasi sitasi.</summary>
public sealed record DocumentCard(
    ProjectDocument Doc,
    VerificationJobRecord? LastJob,
    string FormatLabel,
    string SizeLabel,
    string ImportedLabel,
    string LastLine,
    string LastShort,
    string? Legend,
    IReadOnlyList<StatusSegment> Segments)
{
    public bool Verified => LastJob is not null;
}

/// <summary>
/// Menyusun ringkasan dokumen dari riwayat verifikasinya: status job terakhir, jumlah sitasi, dan bilah status.
/// Dipakai daftar naskah di Verifikasi sitasi (menggantikan menu Dokumen).
/// </summary>
public static class DocumentSummary
{
    /// <summary>Urutan potongan bilah: didukung dulu, lalu masalah, lalu yang abstain.</summary>
    public static readonly string[] SegmentOrder =
    [
        "supported", "unsupported", "contradictory", "invalid_metadata", "irrelevant_citation", "suspected_fabricated",
        "insufficient_evidence", "unverified", "error",
    ];

    /// <summary>Status yang perlu ditinjau penulis (bukan abstain).</summary>
    public static readonly string[] ReviewStatuses =
        ["unsupported", "contradictory", "invalid_metadata", "irrelevant_citation", "suspected_fabricated"];

    /// <summary>Job terbaru untuk setiap dokumen proyek.</summary>
    public static Dictionary<Guid, VerificationJobRecord> LastJobs(IEnumerable<VerificationJobRecord> jobs, Guid projectId)
    {
        ArgumentNullException.ThrowIfNull(jobs);
        return jobs.Where(j => j.ProjectId == projectId && j.DocumentId is not null)
            .GroupBy(j => j.DocumentId!.Value)
            .ToDictionary(g => g.Key, g => g.OrderByDescending(j => j.StartedAt).First());
    }

    public static DocumentCard Build(ProjectDocument doc, VerificationJobRecord? job, DateTimeOffset now, CultureInfo culture)
    {
        ArgumentNullException.ThrowIfNull(doc);
        ArgumentNullException.ThrowIfNull(culture);
        var imported = doc.CreatedAt.ToLocalTime().ToString("d MMM yyyy", culture);
        var fmt = doc.Format.ToUpperInvariant();
        if (job is null)
        {
            return new DocumentCard(doc, null, fmt, Size(doc.SizeBytes, culture), imported, "Belum pernah diverifikasi", "belum", null, []);
        }
        var counts = Counts(job.CountsJson);
        var when = (job.FinishedAt ?? job.StartedAt).ToLocalTime();
        var state = StateWord(job.Status);
        var amount = job.Status == "completed" && job.Done == job.Total
            ? $"{job.Total} sitasi"
            : $"{job.Done} dari {job.Total} sitasi";
        var line = $"{state} {when.ToString("d MMM", culture)} · {amount}";
        var shortLine = $"{state} · {job.Done}/{job.Total} · {Ago(job.FinishedAt ?? job.StartedAt, now, culture)}";
        string? legend = null;
        if (counts.Count > 0)
        {
            var ok = counts.GetValueOrDefault("supported");
            var review = ReviewStatuses.Sum(s => counts.GetValueOrDefault(s));
            legend = $"{ok} didukung · {review} perlu ditinjau";
        }
        return new DocumentCard(doc, job, fmt, Size(doc.SizeBytes, culture), imported, line, shortLine, legend, Segments(counts, job.Total));
    }

    /// <summary>
    /// Potongan bilah dalam persen dari total sitasi. Sitasi yang belum diperiksa (job dibatalkan atau gagal di
    /// tengah) menjadi potongan "pending", supaya bilah tidak terlihat seolah selesai.
    /// </summary>
    public static IReadOnlyList<StatusSegment> Segments(IReadOnlyDictionary<string, int> counts, int total)
    {
        ArgumentNullException.ThrowIfNull(counts);
        var known = SegmentOrder.Select(s => (s, n: counts.GetValueOrDefault(s))).ToList();
        var other = counts.Where(kv => !SegmentOrder.Contains(kv.Key)).Sum(kv => kv.Value);
        if (other > 0) { known.Add(("error", other)); }
        var sum = known.Sum(k => k.n);
        var denom = Math.Max(total, sum);
        if (denom <= 0) { return []; }
        var segs = known.Where(k => k.n > 0)
            .GroupBy(k => k.s).Select(g => new StatusSegment(g.Key, g.Sum(x => x.n), 100.0 * g.Sum(x => x.n) / denom)).ToList();
        if (denom > sum) { segs.Add(new StatusSegment("pending", denom - sum, 100.0 * (denom - sum) / denom)); }
        return segs;
    }

    /// <summary>Saring dokumen berdasarkan nama (tanpa membedakan huruf besar/kecil).</summary>
    public static IReadOnlyList<DocumentCard> Filter(IEnumerable<DocumentCard> cards, string? query)
    {
        ArgumentNullException.ThrowIfNull(cards);
        var q = (query ?? "").Trim();
        return q.Length == 0
            ? cards.ToList()
            : cards.Where(c => c.Doc.FileName.Contains(q, StringComparison.OrdinalIgnoreCase)).ToList();
    }

    public static string Size(long bytes, CultureInfo culture) => bytes >= 1024 * 1024
        ? (bytes / 1024.0 / 1024.0).ToString("0.#", culture) + " MB"
        : Math.Max(1, (int)Math.Round(bytes / 1024.0)).ToString("N0", culture) + " KB";

    public static string StateWord(string status) => status switch
    {
        "completed" => "Selesai",
        "cancelled" => "Dibatalkan",
        "failed" => "Gagal",
        "running" => "Berjalan",
        "interrupted" => "Terhenti",
        _ => status,
    };

    public static string Ago(DateTimeOffset at, DateTimeOffset now, CultureInfo culture)
    {
        ArgumentNullException.ThrowIfNull(culture);
        var d = now - at;
        return d.TotalMinutes < 1 ? "baru saja"
            : d.TotalHours < 1 ? $"{(int)d.TotalMinutes} mnt lalu"
            : d.TotalDays < 1 ? $"{(int)d.TotalHours} jam lalu"
            : d.TotalDays < 7 ? $"{(int)d.TotalDays} hari lalu"
            : at.ToLocalTime().ToString("d MMM yyyy", culture);
    }

    /// <summary>Teks dialog hapus tentang riwayat verifikasi dokumen.</summary>
    public static string DeleteHistoryText(DocumentCard card, CultureInfo culture)
    {
        ArgumentNullException.ThrowIfNull(card);
        ArgumentNullException.ThrowIfNull(culture);
        if (card.LastJob is not { } j) { return "Dokumen ini belum pernah diverifikasi, jadi tidak ada riwayat yang terpengaruh."; }
        var when = (j.FinishedAt ?? j.StartedAt).ToLocalTime().ToString("d MMM", culture);
        return $"Riwayat verifikasinya ({when}, {j.Total} sitasi) tetap ada di Riwayat verifikasi.";
    }

    private static Dictionary<string, int> Counts(string json)
    {
        try { return JsonSerializer.Deserialize(json, VerificationJsonContext.Default.DictionaryStringInt32) ?? []; }
        catch (JsonException) { return []; }
    }
}
