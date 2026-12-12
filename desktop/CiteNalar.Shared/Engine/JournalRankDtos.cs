using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

/// <summary>Satu jurnal yang dicari peringkatnya. <c>Key</c> bebas (dipakai untuk mencocokkan hasil).</summary>
public sealed record JournalQueryDto(string Key, IReadOnlyList<string> Issn, string? Venue);

public sealed record JournalRankLookupRequestDto(IReadOnlyList<JournalQueryDto> Journals, bool Sinta);

public sealed record ScopusSubjectDto(string Code, string? Name, int? Percentile, int? Rank);

/// <summary>Metrik jurnal dari Scopus API. Kuartil = dari persentil CiteScore tertinggi di subjek Scopus-nya.</summary>
/// <param name="Status">found | not_found | unavailable | no_key</param>
/// <param name="Active">false = Scopus tidak lagi memperbarui jurnal ini (kemungkinan dihentikan); kuartilnya kuartil lama.</param>
public sealed record ScopusRankDto(string Status, string? Title, string? SourceId, string? Publisher, string? Quartile,
    int? Percentile, string? BestSubject, double? Citescore, int? CitescoreYear, double? Sjr, int? SjrYear,
    IReadOnlyList<ScopusSubjectDto> Subjects, string? ScopusUrl, string? View, string CheckedAt, string? Message,
    int? CoverageStart = null, int? CoverageEnd = null, bool? Active = null)
{
    /// <summary>Kuartil yang berlaku sekarang: null bila jurnal tidak aktif lagi di Scopus.</summary>
    public string? CurrentQuartile => Status == "found" && Active != false ? Quartile : null;
}

/// <param name="Status">found | not_found | unavailable (SINTA tidak bisa dicek; bukan berarti tidak terakreditasi).</param>
public sealed record SintaRankDto(string Status, int? Grade, string? Name, string? ProfileUrl, string SearchUrl,
    bool? ScopusIndexed, string CheckedAt, string? Message);

public sealed record JournalRankDto(string Key, ScopusRankDto? Scopus, SintaRankDto? Sinta, string? Country, string? SintaSkipped);

public sealed record JournalRankLookupDto(IReadOnlyList<JournalRankDto> Results, bool ScopusConfigured);

public sealed record RankSourceStatusDto(bool Configured, int Cached);

public sealed record RankKeyStatusDto(bool Configured);

public sealed record RankCacheDto(int Cached);

public sealed record JournalRankStatusDto(RankSourceStatusDto Scopus, RankKeyStatusDto Openalex, RankCacheDto Sinta);

[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(JournalRankLookupRequestDto))]
[JsonSerializable(typeof(JournalRankLookupDto))]
[JsonSerializable(typeof(JournalRankStatusDto))]
public sealed partial class JournalRankJsonContext : JsonSerializerContext
{
}
