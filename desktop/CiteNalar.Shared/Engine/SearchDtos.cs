using System.Text.Json;
using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

/// <summary>POST /v1/search — job pencarian multi-sumber.</summary>
public sealed record SearchRequestDto
{
    public required SearchQueryDto Query { get; init; }
    public required IReadOnlyList<string> Providers { get; init; }
    public int MaxResultsPerProvider { get; init; } = 50;
    public bool UseCache { get; init; } = true;
    public bool Dedup { get; init; } = true;
    public double TimeoutS { get; init; } = 120;
}

public sealed record TranslateRequestDto(SearchQueryDto Query, IReadOnlyList<string> Providers);

public sealed record TranslationDto(
    string Provider,
    bool Supported,
    string Mode,
    JsonElement? Native,
    IReadOnlyList<string> Warnings,
    JsonElement? PostFilters,
    IReadOnlyList<string>? AuthorLookup,
    string? Reason,
    string? ProviderStatus);

public sealed record TranslatePreviewDto(string? QueryCanonical, IReadOnlyList<TranslationDto> Translations);

public static class RunStates
{
    public const string Pending = "pending";
    public const string Running = "running";
    public const string Completed = "completed";
    public const string Failed = "failed";
    public const string TimedOut = "timed_out";
    public const string Skipped = "skipped";
    public const string Cancelled = "cancelled";
}

public sealed record ProviderRunDto(
    string Provider,
    string State,
    int Count,
    int? Total,
    bool Cached,
    string? CachedAt,
    IReadOnlyList<string> Warnings,
    JsonElement? TranslatedQuery,
    ProviderErrorBody? Error,
    string? StartedAt,
    string? FinishedAt,
    int? DurationMs);

public sealed record DedupStatsDto(
    int InputRecords,
    int Clusters,
    int MergedRecords,
    int PossibleDuplicatePairs,
    int DoiConflictsBlocked,
    bool DedupEnabled);

public sealed record JobStatusDto(
    string JobId,
    string State,
    SearchQueryDto Query,
    string? QueryCanonical,
    IReadOnlyList<ProviderRunDto> Providers,
    bool Partial,
    DedupStatsDto? Dedup,
    string CreatedAt,
    string? FinishedAt)
{
    public bool IsRunning => State == "running";
}

public sealed record ClusterMemberDto(
    string Provider,
    string? ProviderRecordId,
    int? Rank,
    string? Title,
    int? Year,
    string? Doi,
    string RetrievedAt);

public sealed record FieldConflictDto(string Field, IReadOnlyDictionary<string, JsonElement> Values);

/// <summary>Pemberitahuan editorial dari Crossref <c>updated-by</c> (penerbit atau Retraction Watch).</summary>
public sealed record EditorialNoticeDto(
    string Type,
    string? Label,
    string? NoticeDoi,
    string? Date,
    string? Source,
    string Provider = "crossref")
{
    /// <summary>Retraksi atau penarikan: karya tidak boleh dikutip sebagai pendukung.</summary>
    public bool IsRetraction => Type is "retraction" or "withdrawal";
}

/// <summary>Satu klaster hasil dedup. Jumlah sitasi per provider — tidak pernah dijumlahkan.</summary>
public sealed record UnifiedRecordDto(
    string ClusterId,
    string? Title,
    IReadOnlyList<AuthorDto> Authors,
    int? Year,
    string? Venue,
    string? Publisher,
    IReadOnlyList<string> Issn,
    string? DocumentType,
    string? Language,
    string? Abstract,
    bool AbstractAvailable,
    IdentifiersDto Identifiers,
    IReadOnlyList<CitationCountDto> CitationCounts,
    bool? IsOpenAccess,
    string? OaUrl,
    string? SourceUrl,
    IReadOnlyList<string> Sources,
    IReadOnlyList<ClusterMemberDto> Members,
    IReadOnlyDictionary<string, string> FieldProvenance,
    double? RelevanceScore,
    string MetadataStatus,
    IReadOnlyList<FieldConflictDto> Conflicts,
    IReadOnlyList<string> PossibleDuplicates,
    IReadOnlyList<string> AccessNotes,
    // Opsional: rekaman lama (pustaka, riwayat) tidak memuatnya.
    IReadOnlyList<EditorialNoticeDto>? Notices = null,
    bool NoticesChecked = false)
{
    public int? CitationsFrom(string provider) =>
        CitationCounts.FirstOrDefault(c => c.Provider == provider)?.Count;

    public IReadOnlyList<EditorialNoticeDto> NoticeList => Notices ?? [];

    public bool IsRetracted => NoticeList.Any(n => n.IsRetraction);
}

public sealed record ResultsPageDto(
    string JobId,
    string State,
    int Total,
    int Offset,
    int Limit,
    string Sort,
    IReadOnlyList<UnifiedRecordDto> Items);

public sealed record BiblioRequestDto(string CitationSourceProvider, string? JobId, int? ReferenceYear);

public sealed record CountItemDto(string Key, int Count);

public sealed record MostCitedDto(string? Ref, string? Title, int? Year, int Citations);

public sealed record BiblioMetricsDto(
    string ScopeNote,
    string CitationSourceProvider,
    int ReferenceYear,
    int TotalPublications,
    int PublicationsWithCitationData,
    int TotalCitations,
    double? CitesPerPaper,
    double? CitesPerYear,
    int? YearsSpan,
    [property: JsonPropertyName("h_index")] int HIndex,
    [property: JsonPropertyName("g_index")] int GIndex,
    [property: JsonPropertyName("i10_index")] int I10Index,
    IReadOnlyList<CountItemDto> YearDistribution,
    int UnknownYear,
    IReadOnlyList<CountItemDto> VenueDistribution,
    IReadOnlyList<CountItemDto> SourceDistribution,
    IReadOnlyList<MostCitedDto> MostCited);

public sealed record CacheProviderStatsDto(string Provider, int Entries, string? Oldest, string? Newest, long Bytes);

public sealed record CacheStatsDto(bool Enabled, int? TtlHours, IReadOnlyList<CacheProviderStatsDto>? Providers);

// ---------------------------------------------------------------- rekomendasi sitasi (POST /v1/recommend)
public sealed record RecommendRequestDto(
    string Claim,
    string? Query,
    IReadOnlyList<string> Providers,
    int? YearFrom,
    int? YearTo,
    int PerProvider = 15,
    int MaxCandidates = 15,
    bool RequireAbstract = true,
    int TopK = 3);

public sealed record EvidenceSentenceDto(string ChunkId, string Text, double? Entail, double? Contradict);

/// <summary>Status: delapan status verifikasi atau "not_assessed" (model belum terpasang / tanpa abstrak).</summary>
public sealed record RecommendCandidateDto(
    UnifiedRecordDto Record,
    int SearchRank,
    string Status,
    bool Assessed,
    double? Entail,
    double? Contradict,
    double? Neutral,
    double? Relevance,
    double? LexicalSimilarity,
    IReadOnlyList<EvidenceSentenceDto> Evidence,
    IReadOnlyList<string> RulesFired);

public sealed record RecommendIssueDto(string Provider, string Code, string Message);

public sealed record RecommendResultDto(
    string Claim,
    string Query,
    bool QueryGenerated,
    IReadOnlyList<string> ProvidersSearched,
    int TotalFound,
    int Assessed,
    int WithoutAbstract,
    string ModelStatus,
    string? ModelMessage,
    IReadOnlyDictionary<string, string> Models,
    IReadOnlyList<RecommendCandidateDto> Candidates,
    IReadOnlyList<RecommendIssueDto> Errors,
    IReadOnlyList<string> Notes,
    IReadOnlyDictionary<string, int> TimingsMs);

/// <summary>State: running | completed | failed | cancelled. Stage: searching | loading_models | assessing | done.</summary>
public sealed record RecommendJobStatusDto(
    string JobId,
    string State,
    string Stage,
    int Assessed,
    int ToAssess,
    string StartedAt,
    string? Error,
    RecommendResultDto? Result);

public sealed record ModelWarmupDto(string Embedding, string Nli, int LoadMs);

[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(SearchRequestDto))]
[JsonSerializable(typeof(TranslateRequestDto))]
[JsonSerializable(typeof(TranslatePreviewDto))]
[JsonSerializable(typeof(JobStatusDto))]
[JsonSerializable(typeof(ResultsPageDto))]
[JsonSerializable(typeof(UnifiedRecordDto))]
[JsonSerializable(typeof(BiblioRequestDto))]
[JsonSerializable(typeof(BiblioMetricsDto))]
[JsonSerializable(typeof(CacheStatsDto))]
[JsonSerializable(typeof(ProviderErrorEnvelope))]
[JsonSerializable(typeof(RecommendRequestDto))]
[JsonSerializable(typeof(RecommendResultDto))]
[JsonSerializable(typeof(RecommendJobStatusDto))]
[JsonSerializable(typeof(ModelWarmupDto))]
public sealed partial class SearchJsonContext : JsonSerializerContext
{
}
