using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

/// <summary>Satu jurnal yang dicari peringkatnya. <c>Key</c> bebas (dipakai untuk mencocokkan hasil).</summary>
public sealed record JournalQueryDto(string Key, IReadOnlyList<string> Issn, string? Venue);

public sealed record JournalRankLookupRequestDto(IReadOnlyList<JournalQueryDto> Journals, bool Sinta);

public sealed record SjrCategoryDto(string Name, string? Quartile);

/// <summary>Kuartil Scopus menurut SCImago (SJR Best Quartile) dari data yang diimpor pengguna.</summary>
public sealed record SjrRankDto(string Title, string? Quartile, double? Sjr, int? Year,
    IReadOnlyList<SjrCategoryDto> Categories, string? Country, string? Url);

/// <param name="Status">found | not_found | unavailable (SINTA tidak bisa dicek; bukan berarti tidak terakreditasi).</param>
public sealed record SintaRankDto(string Status, int? Grade, string? Name, string? ProfileUrl, string SearchUrl,
    bool? ScopusIndexed, string CheckedAt, string? Message);

public sealed record JournalRankDto(string Key, SjrRankDto? Sjr, SintaRankDto? Sinta, string? SintaSkipped);

public sealed record SjrInfoDto(bool Loaded, int? Year, int Count, string? ImportedAt, string? SourceName);

public sealed record JournalRankLookupDto(IReadOnlyList<JournalRankDto> Results, SjrInfoDto Sjr);

public sealed record SintaCacheInfoDto(int Cached);

public sealed record JournalRankStatusDto(SjrInfoDto Sjr, SintaCacheInfoDto Sinta);

public sealed record SjrUploadDto(string Filename, string ContentBase64);

[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(JournalRankLookupRequestDto))]
[JsonSerializable(typeof(JournalRankLookupDto))]
[JsonSerializable(typeof(JournalRankStatusDto))]
[JsonSerializable(typeof(SjrUploadDto))]
[JsonSerializable(typeof(SjrInfoDto))]
public sealed partial class JournalRankJsonContext : JsonSerializerContext
{
}
