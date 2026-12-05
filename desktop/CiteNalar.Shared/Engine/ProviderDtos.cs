using System.Text.Json;
using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

/// <summary>GET /v1/providers — kategori referensi (PoP-style) terpisah dari status akses aktual.</summary>
public sealed record ProviderView(
    string Id,
    string DisplayName,
    string ReferenceCategory,
    string AccessMode,
    IReadOnlyList<string> Capabilities,
    bool RequiresApiKey,
    bool HasApiKey,
    bool HasInsttoken,
    string Status,
    string? LastError,
    string Homepage,
    string? KeySignupUrl,
    IReadOnlyList<string> Notes);

public sealed record ConnectionResultDto(
    string Status,
    int? LatencyMs,
    string Detail,
    JsonElement? Quota,
    string? AccessLevel);

/// <summary>
/// Query terstruktur. <see cref="Keywords"/> menerima sintaks boolean: AND/OR/NOT (huruf besar),
/// "frasa", -kata, title:/author:, kurung. Diterjemahkan per provider oleh engine.
/// </summary>
public sealed record SearchQueryDto
{
    public string? Keywords { get; init; }
    public string? Title { get; init; }
    public string? Author { get; init; }
    public string? Doi { get; init; }
    public string? Pmid { get; init; }
    public string? ExactPhrase { get; init; }
    public IReadOnlyList<string>? Exclude { get; init; }
    public string? Journal { get; init; }
    public string? Issn { get; init; }
    public int? YearFrom { get; init; }
    public int? YearTo { get; init; }
    public int MaxResults { get; init; } = 50;
}

public sealed record AuthorDto(string Name, string? Given, string? Family, string? Orcid);

public sealed record CitationCountDto(string Provider, int Count, string RetrievedAt);

public sealed record IdentifiersDto(
    string? Doi,
    string? Pmid,
    string? Pmcid,
    string? Openalex,
    string? S2,
    string? ScopusEid,
    string? Arxiv);

public sealed record PublicationDto(
    string Provider,
    string? ProviderRecordId,
    string? Title,
    IReadOnlyList<AuthorDto> Authors,
    int? Year,
    string? Venue,
    string? Publisher,
    IReadOnlyList<string> Issn,
    string? DocumentType,
    string? Language,
    string? Abstract,
    IdentifiersDto Identifiers,
    bool? IsOpenAccess,
    string? OaUrl,
    CitationCountDto? CitationCount,
    string? SourceUrl,
    string RetrievedAt,
    string? AccessNote);

public sealed record ProviderSearchResultDto(
    string Provider,
    IReadOnlyList<PublicationDto> Items,
    int? Total,
    IReadOnlyList<string> Warnings,
    JsonElement? TranslatedQuery);

public sealed record CredentialsRequest(string? ApiKey, string? Insttoken);

public sealed record ContactRequest(string? ContactEmail);

public sealed record ImportRequest(string Format, string Origin, string Content, string? Filename);

public sealed record ImportResultDto(
    string Format,
    string Origin,
    IReadOnlyList<PublicationDto> Records,
    IReadOnlyList<string> Errors,
    int Skipped);

public sealed record OutgoingRequestDto(
    string At,
    string Provider,
    string Method,
    string Url,
    int? Status,
    int LatencyMs,
    int Attempt);

public sealed record BrowserLinkDto(string Url, string Note);

public sealed record AuthorLinkRequest(string Name);

/// <summary>GET /v1/authors/search — kandidat per sumber; penggabungan diputuskan pengguna.</summary>
public sealed record YearCountDto(int Year, int? Works, int? Citations);

public sealed record AuthorCandidateDto(
    string Provider,
    string AuthorId,
    string Name,
    string? Orcid,
    IReadOnlyList<string> Affiliations,
    int? WorksCount,
    int? CitedByCount,
    int? HIndex,
    [property: JsonPropertyName("i10_index")] int? I10Index,
    IReadOnlyList<string> Topics,
    IReadOnlyList<YearCountDto> CountsByYear,
    string? ProfileUrl,
    string RetrievedAt);

public sealed record AuthorProviderErrorDto(string Provider, string Code, string Message);

public sealed record AuthorSearchResultDto(
    string Query,
    string? Orcid,
    IReadOnlyList<AuthorCandidateDto> Results,
    IReadOnlyList<AuthorProviderErrorDto> Errors,
    IReadOnlyList<string> Notes);

public sealed record AuthorWorksDto(string Provider, string AuthorId, IReadOnlyList<PublicationDto> Items, int? Total, bool Truncated);

/// <summary>Kontrak engine memakai snake_case; null tidak dikirim.</summary>
[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(AuthorSearchResultDto))]
[JsonSerializable(typeof(AuthorWorksDto))]
[JsonSerializable(typeof(List<ProviderView>))]
[JsonSerializable(typeof(ConnectionResultDto))]
[JsonSerializable(typeof(SearchQueryDto))]
[JsonSerializable(typeof(ProviderSearchResultDto))]
[JsonSerializable(typeof(CredentialsRequest))]
[JsonSerializable(typeof(ContactRequest))]
[JsonSerializable(typeof(ImportRequest))]
[JsonSerializable(typeof(ImportResultDto))]
[JsonSerializable(typeof(List<OutgoingRequestDto>))]
[JsonSerializable(typeof(BrowserLinkDto))]
[JsonSerializable(typeof(AuthorLinkRequest))]
[JsonSerializable(typeof(ProviderErrorEnvelope))]
public sealed partial class ProviderJsonContext : JsonSerializerContext
{
}

public sealed record ProviderErrorEnvelope(ProviderErrorBody Error);

public sealed record ProviderErrorBody(
    string Code,
    string Message,
    string? Provider,
    string? ProviderStatus,
    int? HttpStatus,
    double? RetryAfterS);
