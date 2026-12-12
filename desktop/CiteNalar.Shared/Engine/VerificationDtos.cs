using System.Text.Json;
using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

// ------------------------------------------------------------ parse / extraction
public sealed record ParseRequestDto(string? Path, string? Filename, string? ContentBase64, bool IncludeSentences = false);

public sealed record SectionViewDto(int Index, string? Heading, string Kind, int Paragraphs, int? PageStart);

public sealed record DocumentViewDto(
    string SourceName,
    string Format,
    int? Pages,
    IReadOnlyList<SectionViewDto> Sections,
    int SentenceCount,
    IReadOnlyList<string> Warnings,
    IReadOnlyDictionary<string, string> Parser);

public sealed record InTextCitationDto(
    string Id,
    int SentenceIndex,
    string Marker,
    string Style,
    IReadOnlyList<int> Numbers,
    string? AuthorKey,
    string? Year,
    IReadOnlyList<string> ReferenceIds,
    string MapStatus,
    IReadOnlyList<string> Candidates);

public sealed record ReferenceEntryDto(
    string Id,
    int? Number,
    string Raw,
    string? Doi,
    string? Url,
    string? Year,
    string? Title,
    IReadOnlyList<string> Authors,
    string? Venue,
    string ParseConfidence);

public sealed record ClaimDto(
    string CitationId,
    int SentenceIndex,
    string Text,
    string Sentence,
    string Context,
    string? Section,
    int? Page,
    IReadOnlyList<string> ReferenceIds);

public sealed record ExtractionDto(
    string Style,
    IReadOnlyList<InTextCitationDto> Citations,
    IReadOnlyList<ReferenceEntryDto> References,
    IReadOnlyList<ClaimDto> Claims,
    IReadOnlyDictionary<string, int> Stats,
    IReadOnlyList<string> Warnings);

public sealed record ParseResultDto(DocumentViewDto Document, ExtractionDto Extraction);

// ------------------------------------------------------------ verify request
public sealed record ReferenceInputDto
{
    public string? Raw { get; init; }
    public string? Doi { get; init; }
    public string? Title { get; init; }
    public IReadOnlyList<string> Authors { get; init; } = [];
    public string? Year { get; init; }
    public string? Venue { get; init; }
}

public sealed record VerifyClaimDto(
    string CitationId,
    string Claim,
    string? Context,
    string? Marker,
    string ReferenceId,
    ReferenceInputDto Reference);

public sealed record PipelineConfigDto
{
    public string Method { get; init; } = "M7";
    public IReadOnlyList<string>? Providers { get; init; }
    public string Lang { get; init; } = "id";
}

public sealed record VerifyRequestDto(
    IReadOnlyList<VerifyClaimDto> Claims,
    PipelineConfigDto Config,
    string? DocumentName,
    int ReferenceConcurrency = 4);

// ------------------------------------------------------------ job status / results
public sealed record VerifyJobStatusDto(
    string JobId,
    string State,
    string Phase,
    string PipelineVersion,
    string? DocumentName,
    string Method,
    int Total,
    int Done,
    int ReferencesTotal,
    int ReferencesDone,
    IReadOnlyDictionary<string, int> Counts,
    int Errors,
    IReadOnlyDictionary<string, string> Models,
    string CreatedAt,
    string? FinishedAt,
    string? Error)
{
    public bool IsRunning => State == "running";
}

public sealed record FieldCheckDto(string Field, JsonElement? Cited, JsonElement? Found, double? Score, string Status);

public sealed record IndicatorDto(string Code, string Detail);

public sealed record ProviderAttemptDto(
    string Provider, string Operation, string Outcome, string? Detail, string? ErrorCode, string? ProviderStatus);

public sealed record MetadataDto(
    string Existence,
    string Coverage,
    string? MatchMethod,
    double? MatchScore,
    UnifiedRecordDto? Matched,
    UnifiedRecordDto? DoiResolvesTo,
    IReadOnlyList<FieldCheckDto> Fields,
    string Severity,
    IReadOnlyList<IndicatorDto> Indicators,
    IReadOnlyList<ProviderAttemptDto> Attempts,
    IReadOnlyList<string> ChecksNotImplemented,
    string VerifiedAt);

public sealed record EvidenceChunkDto(
    string Id,
    string Text,
    string SourceType,
    string? Doi,
    string? Url,
    string? Section,
    int? Page,
    string? SourceProvider,
    string? RetrievedAt,
    string? Label);

public sealed record RetrievedEvidenceDto(
    EvidenceChunkDto Chunk,
    int Rank,
    [property: JsonPropertyName("bm25")] double Bm25,
    [property: JsonPropertyName("bm25_rank")] int Bm25Rank,
    double? Dense,
    int? DenseRank,
    double Rrf);

public sealed record SupportDto(
    string EvidenceScope,
    int EvidenceCount,
    double? Relevance,
    double? MaxRetrievalScore,
    double? Entail,
    double? Neutral,
    double? Contradict);

public sealed record NliScoresDto(double Entail, double Neutral, double Contradict);

public sealed record NliDto(
    double Entail,
    double Neutral,
    double Contradict,
    int BestEntailIndex,
    int BestContradictIndex,
    IReadOnlyList<NliScoresDto> PerChunk);

public sealed record FindingDto(string Type, string Severity, string Detail);

public sealed record ThresholdProfileDto(string Profile, bool Provisional);

public sealed record DecisionDto(
    string FinalStatus,
    string? SecondaryStatus,
    string? SupportStatus,
    bool SupportAssessed,
    double? Confidence,
    bool Calibrated,
    IReadOnlyList<string> RulesFired,
    IReadOnlyList<FindingDto> Findings,
    ThresholdProfileDto Thresholds);

public sealed record ExplanationDto(string Mode, string Lang, string StatusLabel, string Text, IReadOnlyList<string> Points);

public sealed record CitationResultDto(
    string Method,
    string Claim,
    MetadataDto Metadata,
    IReadOnlyList<RetrievedEvidenceDto> Evidence,
    SupportDto? Support,
    NliDto? Nli,
    double? Similarity,
    DecisionDto Decision,
    ExplanationDto Explanation,
    IReadOnlyDictionary<string, string> Models,
    IReadOnlyDictionary<string, int> TimingsMs);

/// <summary>POST /v1/documents/annotate: salinan naskah DOCX dengan komentar Word (aslinya tidak diubah).</summary>
public sealed record DocxAnnotationDto(string? Claim, string? Marker, string Text);

public sealed record AnnotateRequestDto(string Path, IReadOnlyList<DocxAnnotationDto> Annotations, string Author = "CiteNalar");

public sealed record AnnotationPlacementDto(int Index, string? Anchor, int? Paragraph);

public sealed record AnnotateReportDto(int Placed, int NotFound, IReadOnlyList<AnnotationPlacementDto> Placements);

public sealed record AnnotateResultDto(string Filename, string ContentBase64, AnnotateReportDto Report);

public sealed record ItemResultDto(
    string CitationId,
    string ReferenceId,
    string? Marker,
    string State,
    CitationResultDto? Result,
    JsonElement? Error);

public sealed record VerifyResultsPageDto(VerifyJobStatusDto Status, int Offset, int Limit, IReadOnlyList<ItemResultDto> Items);

// ------------------------------------------------------------ models
public sealed record ModelSpecDto(
    string Id, string RepoId, string Task, string License, string? Revision, int ApproxSizeMb, string Notes,
    bool Default = false, string Lang = "en", int RamMb = 0, string Speed = "medium");

public sealed record InstalledFileDto(string Path, long Size, [property: JsonPropertyName("sha256")] string Sha256);

public sealed record ManifestDto(string Id, string RepoId, string Revision, string License, string InstalledAt, IReadOnlyList<InstalledFileDto> Files);

/// <param name="ActiveAs">"embedding", "nli", "nli_id" (NLI untuk klaim berbahasa Indonesia), atau null.</param>
/// <param name="RamNeededMb">RAM yang dibutuhkan CiteNalar bila model ini dipakai bersama model aktif lainnya.</param>
public sealed record ModelStateDto(ModelSpecDto Spec, bool Installed, ManifestDto? Manifest, bool Downloading, string? Error,
    string? ActiveAs = null, int RamNeededMb = 0, bool RamOk = true);

public sealed record ActiveModelsDto(string Embedding, string Nli, string? NliId);

/// <param name="BudgetMb">Batas RAM untuk CiteNalar (separuh RAM perangkat).</param>
public sealed record SystemMemoryDto(int TotalMb, int BudgetMb, int BaseMb);

/// <param name="Ready">Model embedding dan NLI yang aktif sudah terpasang (cukup untuk metode M7).</param>
public sealed record ModelsDto(bool MlAvailable, IReadOnlyList<ModelStateDto> Models, ActiveModelsDto? Active = null,
    bool Ready = false, SystemMemoryDto? Memory = null)
{
    /// <summary>Kompatibel dengan engine lama tanpa field ready: semua model default terpasang.</summary>
    public bool ActiveReady => Active is null ? Models.All(m => m.Installed) : Ready;
}

/// <summary>Body PUT /v1/models/active. Null = model default (embedding/NLI) atau tanpa NLI khusus bahasa Indonesia.</summary>
public sealed record SetActiveModelsDto(string? Embedding, string? Nli, string? NliId);

public sealed record ModelVerifyDto(string ModelId, bool Ok, IReadOnlyList<string> MismatchedFiles);

public sealed record ModelDeleteDto(string ModelId, bool Removed);

[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(ParseRequestDto))]
[JsonSerializable(typeof(ParseResultDto))]
[JsonSerializable(typeof(VerifyRequestDto))]
[JsonSerializable(typeof(PipelineConfigDto))]
[JsonSerializable(typeof(VerifyJobStatusDto))]
[JsonSerializable(typeof(VerifyResultsPageDto))]
[JsonSerializable(typeof(ItemResultDto))]
[JsonSerializable(typeof(List<ItemResultDto>))]
[JsonSerializable(typeof(ExtractionDto))]
[JsonSerializable(typeof(ModelsDto))]
[JsonSerializable(typeof(ModelStateDto))]
[JsonSerializable(typeof(ActiveModelsDto))]
[JsonSerializable(typeof(SetActiveModelsDto))]
[JsonSerializable(typeof(ModelVerifyDto))]
[JsonSerializable(typeof(ModelDeleteDto))]
[JsonSerializable(typeof(ProviderErrorEnvelope))]
[JsonSerializable(typeof(Dictionary<string, int>))]
[JsonSerializable(typeof(Dictionary<string, string>))]
[JsonSerializable(typeof(AnnotateRequestDto))]
[JsonSerializable(typeof(AnnotateResultDto))]
public sealed partial class VerificationJsonContext : JsonSerializerContext
{
}
