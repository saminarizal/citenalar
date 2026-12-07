using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

/// <summary>/v1/llm/* dan /v1/paraphrase — Ollama lokal (eksperimen parafrase berjejak).</summary>
public sealed record OllamaModelDto(string Name, long? SizeBytes, string? ParameterSize, string? Quantization);

public sealed record LlmStatusDto(bool Available, string Url, string? Version, IReadOnlyList<OllamaModelDto> Models, string DefaultModel,
    string? Message);

public sealed record LlmBenchmarkRequestDto(string Model, string Lang = "en");

public sealed record ParaSourceDto(string SourceId, string Citation, IReadOnlyList<string> Sentences);

public sealed record ParaphraseRequestDto(IReadOnlyList<ParaSourceDto> Sources, string? Topic, string Lang, string Model, int MaxSentences = 4);

public sealed record OllamaStatsDto(int TotalMs, int LoadMs, int PromptTokens, int PromptMs, int OutputTokens, int OutputMs);

public sealed record ParaEvidenceDto(string Id, string SourceId, string Citation, string Text);

public sealed record SentenceCheckDto(
    int Index,
    string Text,
    string CitedText,
    IReadOnlyList<string> Claimed,
    string Status,
    double? Entail,
    double? Contradict,
    double? CopyOverlap,
    string? BestMatch,
    double? BestMatchScore,
    IReadOnlyList<ParaEvidenceDto> Evidence,
    IReadOnlyList<string> Notes,
    double? SingleEntail = null,
    string? Translation = null,
    string? CitedTranslation = null,
    bool Repaired = false);

public sealed record ParaphraseResultDto(
    string Model,
    string Lang,
    string Paragraph,
    IReadOnlyList<SentenceCheckDto> Sentences,
    int Accepted,
    int Rejected,
    OllamaStatsDto Llm,
    double? TokensPerS,
    IReadOnlyDictionary<string, string> Checks,
    IReadOnlyDictionary<string, double> Thresholds,
    IReadOnlyDictionary<string, int> TimingsMs,
    IReadOnlyList<string> Notes,
    int Attempts = 1,
    string CheckedLang = "en",
    int RejectedFirstRound = 0,
    int Repaired = 0,
    bool Translated = false);

[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(LlmStatusDto))]
[JsonSerializable(typeof(LlmBenchmarkRequestDto))]
[JsonSerializable(typeof(ParaphraseRequestDto))]
[JsonSerializable(typeof(ParaphraseResultDto))]
[JsonSerializable(typeof(ProviderErrorEnvelope))]
public sealed partial class LlmJsonContext : JsonSerializerContext
{
}
