using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using CiteNalar.Application.Dashboard;
using CiteNalar.Application.Verification;
using CiteNalar.Domain.Library;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Library;

/// <summary>Bentuk bersama untuk publikasi yang masuk ke pustaka, dari hasil pencarian, impor, atau profil penulis.</summary>
public sealed record LibraryEntry(
    string? Doi,
    string Title,
    IReadOnlyList<string> Authors,
    int? Year,
    string? Venue,
    string? DocumentType,
    bool? IsOpenAccess,
    string? OaUrl,
    string? Abstract,
    IdentifiersDto Identifiers,
    IReadOnlyList<CitationCountDto> CitationCounts,
    IReadOnlyList<string> Sources,
    string RecordJson)
{
    public static LibraryEntry? From(UnifiedRecordDto r)
    {
        ArgumentNullException.ThrowIfNull(r);
        if (string.IsNullOrWhiteSpace(r.Title)) { return null; }
        return new(r.Identifiers.Doi, r.Title, r.Authors.Select(a => a.Name).ToList(), r.Year, r.Venue, r.DocumentType,
            r.IsOpenAccess, r.OaUrl, r.Abstract, r.Identifiers, r.CitationCounts, r.Sources,
            JsonSerializer.Serialize(r, SearchJsonContext.Default.UnifiedRecordDto));
    }

    public static LibraryEntry? From(PublicationDto p)
    {
        ArgumentNullException.ThrowIfNull(p);
        if (string.IsNullOrWhiteSpace(p.Title)) { return null; }
        return new(p.Identifiers.Doi, p.Title, p.Authors.Select(a => a.Name).ToList(), p.Year, p.Venue, p.DocumentType,
            p.IsOpenAccess, p.OaUrl, p.Abstract, p.Identifiers, p.CitationCount is { } c ? [c] : [], [p.Provider],
            JsonSerializer.Serialize(p, ProviderJsonContext.Default.PublicationDto));
    }
}

/// <summary>Pemakaian satu item pustaka di hasil verifikasi terakhir.</summary>
public sealed record LibraryUsage(int Citations, IReadOnlyList<string> Documents, string? WorstStatus, Guid? JobId);

public sealed record AddResult(int Added, int Merged, int Skipped);

/// <summary>Pustaka referensi proyek: tambah dengan dedup, organisasi (koleksi, tag, catatan), pemakaian, ekspor.</summary>
public sealed class LibraryService(ILibraryStore store, IWorkspaceStore workspace, TimeProvider? clock = null)
{
    private readonly TimeProvider _clock = clock ?? TimeProvider.System;
    private static readonly LibraryJsonContext Json = LibraryJsonContext.Default;

    public Task<IReadOnlyList<LibraryItem>> ListAsync(Guid projectId, CancellationToken ct = default) => store.ListAsync(projectId, ct);

    public static string NormalizeTitle(string? title)
    {
        if (string.IsNullOrWhiteSpace(title)) { return ""; }
        var sb = new StringBuilder(title.Length);
        foreach (var ch in title.Normalize(NormalizationForm.FormD))
        {
            if (char.IsLetterOrDigit(ch)) { sb.Append(char.ToLowerInvariant(ch)); }
            else if (sb.Length > 0 && sb[^1] != ' ' && (char.IsWhiteSpace(ch) || char.IsPunctuation(ch))) { sb.Append(' '); }
        }
        return sb.ToString().Trim();
    }

    public static string? NormalizeDoi(string? doi)
    {
        if (string.IsNullOrWhiteSpace(doi)) { return null; }
        var d = doi.Trim();
        foreach (var prefix in new[] { "https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "doi:" })
        {
            if (d.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)) { d = d[prefix.Length..]; }
        }
        return d.StartsWith("10.", StringComparison.Ordinal) ? d.ToLowerInvariant() : null;
    }

    /// <summary>Cari item yang sama: DOI sama, atau tanpa DOI di salah satu sisi dengan judul+tahun sama.</summary>
    public static LibraryItem? FindDuplicate(IEnumerable<LibraryItem> items, LibraryEntry e)
    {
        var doi = NormalizeDoi(e.Doi);
        var title = NormalizeTitle(e.Title);
        foreach (var it in items)
        {
            if (doi is not null && it.Doi is not null) { if (it.Doi == doi) { return it; } continue; }
            if (title.Length > 0 && NormalizeTitle(it.Title) == title && (it.Year is null || e.Year is null || it.Year == e.Year)) { return it; }
        }
        return null;
    }

    public async Task<AddResult> AddAsync(Guid projectId, IEnumerable<LibraryEntry?> entries, string origin, string? collection = null,
        CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(entries);
        var items = (await store.ListAsync(projectId, ct).ConfigureAwait(false)).ToList();
        int added = 0, merged = 0, skipped = 0;
        var now = _clock.GetUtcNow();
        foreach (var e in entries)
        {
            if (e is null) { skipped++; continue; }
            if (FindDuplicate(items, e) is { } dup)
            {
                Merge(dup, e, now);
                await store.UpdateAsync(dup, ct).ConfigureAwait(false);
                merged++;
                continue;
            }
            var item = new LibraryItem(projectId, origin, now);
            Apply(item, e, now);
            if (collection is not null) { item.Organize(collection, "[]", null, now); }
            await store.AddAsync(item, ct).ConfigureAwait(false);
            items.Add(item);
            added++;
        }
        return new AddResult(added, merged, skipped);
    }

    private static void Apply(LibraryItem item, LibraryEntry e, DateTimeOffset now) =>
        item.SetMetadata(NormalizeDoi(e.Doi), e.Title, JsonSerializer.Serialize(e.Authors.ToList(), Json.ListString), e.Year, e.Venue,
            e.DocumentType, e.IsOpenAccess, e.OaUrl, e.Abstract, JsonSerializer.Serialize(e.Identifiers, Json.IdentifiersDto),
            JsonSerializer.Serialize(e.CitationCounts.ToList(), Json.ListCitationCountDto),
            JsonSerializer.Serialize(e.Sources.Distinct().ToList(), Json.ListString), e.RecordJson, now);

    /// <summary>Gabung: isi field kosong, jumlah sitasi per sumber diganti nilai yang lebih baru, sumber disatukan.</summary>
    private static void Merge(LibraryItem item, LibraryEntry e, DateTimeOffset now)
    {
        var counts = CitationCounts(item).ToDictionary(c => c.Provider, StringComparer.Ordinal);
        foreach (var c in e.CitationCounts)
        {
            if (!counts.TryGetValue(c.Provider, out var old) || string.CompareOrdinal(c.RetrievedAt, old.RetrievedAt) >= 0) { counts[c.Provider] = c; }
        }
        var authors = Authors(item);
        var ids = Identifiers(item);
        var merged = new LibraryEntry(item.Doi ?? e.Doi, item.Title, authors.Count > 0 ? authors : e.Authors, item.Year ?? e.Year,
            item.Venue ?? e.Venue, item.DocumentType ?? e.DocumentType, item.IsOpenAccess ?? e.IsOpenAccess, item.OaUrl ?? e.OaUrl,
            item.Abstract ?? e.Abstract,
            ids with
            {
                Doi = ids.Doi ?? e.Identifiers.Doi, Pmid = ids.Pmid ?? e.Identifiers.Pmid, Pmcid = ids.Pmcid ?? e.Identifiers.Pmcid,
                Openalex = ids.Openalex ?? e.Identifiers.Openalex, S2 = ids.S2 ?? e.Identifiers.S2,
                ScopusEid = ids.ScopusEid ?? e.Identifiers.ScopusEid, Arxiv = ids.Arxiv ?? e.Identifiers.Arxiv,
            },
            counts.Values.OrderBy(c => c.Provider, StringComparer.Ordinal).ToList(), Sources(item).Concat(e.Sources).Distinct().ToList(),
            item.RecordJson);
        Apply(item, merged, now);
    }

    public async Task OrganizeAsync(LibraryItem item, string? collection, IEnumerable<string> tags, string? note, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(item);
        var clean = tags.Select(t => t.Trim()).Where(t => t.Length > 0).Distinct(StringComparer.OrdinalIgnoreCase).Take(30).ToList();
        item.Organize(collection, JsonSerializer.Serialize(clean, Json.ListString), note, _clock.GetUtcNow());
        await store.UpdateAsync(item, ct).ConfigureAwait(false);
    }

    public Task DeleteAsync(Guid id, CancellationToken ct = default) => store.DeleteAsync(id, ct);

    /// <summary>Item pustaka yang dikutip di hasil verifikasi terakhir (dicocokkan lewat DOI, lalu judul).</summary>
    public async Task<IReadOnlyDictionary<Guid, LibraryUsage>> UsageAsync(Guid projectId, IReadOnlyList<LibraryItem> items,
        CancellationToken ct = default)
    {
        var latest = await workspace.ListLatestJobResultsAsync(projectId, ct).ConfigureAwait(false);
        var docs = (await workspace.ListAllDocumentsAsync(ct).ConfigureAwait(false)).ToDictionary(d => d.Id, d => d.FileName);
        var byDoi = items.Where(i => i.Doi is not null).GroupBy(i => i.Doi!).ToDictionary(g => g.Key, g => g.First());
        var byTitle = items.GroupBy(i => NormalizeTitle(i.Title)).Where(g => g.Key.Length > 0).ToDictionary(g => g.Key, g => g.First());
        var acc = new Dictionary<Guid, (int N, HashSet<string> Docs, string? Worst, Guid Job)>();
        foreach (var (job, results) in latest)
        {
            var doc = job.DocumentId is { } d && docs.TryGetValue(d, out var n) ? n : "—";
            foreach (var r in results)
            {
                var res = VerificationService.ParseResult(r)?.Result;
                LibraryItem? hit = null;
                var doi = NormalizeDoi(res?.Metadata.Matched?.Identifiers.Doi);
                if (doi is not null) { byDoi.TryGetValue(doi, out hit); }
                if (hit is null)
                {
                    var t = NormalizeTitle(res?.Metadata.Matched?.Title);
                    if (t.Length > 0) { byTitle.TryGetValue(t, out hit); }
                }
                if (hit is null) { continue; }
                var cur = acc.TryGetValue(hit.Id, out var v) ? v : (0, new HashSet<string>(StringComparer.Ordinal), null, job.Id);
                cur.N++;
                cur.Docs.Add(doc);
                cur.Worst = Worse(cur.Worst, r.FinalStatus);
                acc[hit.Id] = cur;
            }
        }
        return acc.ToDictionary(kv => kv.Key, kv => new LibraryUsage(kv.Value.N, kv.Value.Docs.Order(StringComparer.Ordinal).ToList(), kv.Value.Worst, kv.Value.Job));
    }

    private static readonly string[] Severity =
        ["suspected_fabricated", "contradictory", "invalid_metadata", "irrelevant_citation", "unsupported", "insufficient_evidence", "unverified", "supported"];

    private static string Worse(string? a, string b)
    {
        if (a is null) { return b; }
        var ia = Array.IndexOf(Severity, a);
        var ib = Array.IndexOf(Severity, b);
        return (ib >= 0 && (ia < 0 || ib < ia)) ? b : a;
    }

    public static IReadOnlyList<string> Authors(LibraryItem i) => Read(i.AuthorsJson, Json.ListString) ?? [];
    public static IReadOnlyList<string> Tags(LibraryItem i) => Read(i.TagsJson, Json.ListString) ?? [];
    public static IReadOnlyList<string> Sources(LibraryItem i) => Read(i.SourcesJson, Json.ListString) ?? [];
    public static IReadOnlyList<CitationCountDto> CitationCounts(LibraryItem i) => Read(i.CitationCountsJson, Json.ListCitationCountDto) ?? [];
    public static IdentifiersDto Identifiers(LibraryItem i) => Read(i.IdentifiersJson, Json.IdentifiersDto) ?? new IdentifiersDto(null, null, null, null, null, null, null);

    private static T? Read<T>(string json, System.Text.Json.Serialization.Metadata.JsonTypeInfo<T> info) where T : class
    {
        try { return JsonSerializer.Deserialize(json, info); }
        catch (JsonException) { return null; }
    }

    public static string? CitationsLabel(LibraryItem i) =>
        string.Join(" · ", CitationCounts(i).Select(c => $"{c.Provider} {c.Count.ToString(CultureInfo.CurrentCulture)}")) is { Length: > 0 } s ? s : null;
}

[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower)]
[JsonSerializable(typeof(List<string>))]
[JsonSerializable(typeof(List<CitationCountDto>))]
[JsonSerializable(typeof(IdentifiersDto))]
public sealed partial class LibraryJsonContext : JsonSerializerContext;
