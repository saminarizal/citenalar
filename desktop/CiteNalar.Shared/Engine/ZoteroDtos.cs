using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

/// <summary>/v1/zotero/* — key dikirim per permintaan dari OS secure storage, tidak disimpan engine.</summary>
public sealed record ZoteroKeyRequestDto(string ApiKey);

public sealed record ZoteroKeyInfoDto(long UserId, string? Username, bool CanRead, bool CanWrite);

public sealed record ZoteroCollectionDto(string Key, string Name, string? Parent, int? NumItems);

public sealed record ZoteroCollectionsDto(long UserId, IReadOnlyList<ZoteroCollectionDto> Collections);

public sealed record ZoteroImportRequestDto(string ApiKey, string? CollectionKey);

public sealed record ZoteroImportResultDto(IReadOnlyList<PublicationDto> Items, long? LibraryVersion, int Skipped);

public sealed record ZoteroExportItemDto(
    string Title,
    IReadOnlyList<string> Authors,
    int? Year,
    string? Venue,
    string? Doi,
    string? Abstract,
    string? Url,
    string? DocumentType);

public sealed record ZoteroExportRequestDto(string ApiKey, string? CollectionKey, IReadOnlyList<ZoteroExportItemDto> Items);

public sealed record ZoteroExportOutcomeDto(int Index, string Outcome, string? Key, string? Message);

public sealed record ZoteroExportResultDto(int Created, int Existing, int Failed, IReadOnlyList<ZoteroExportOutcomeDto> Outcomes);

[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(ZoteroKeyRequestDto))]
[JsonSerializable(typeof(ZoteroKeyInfoDto))]
[JsonSerializable(typeof(ZoteroCollectionsDto))]
[JsonSerializable(typeof(ZoteroImportRequestDto))]
[JsonSerializable(typeof(ZoteroImportResultDto))]
[JsonSerializable(typeof(ZoteroExportRequestDto))]
[JsonSerializable(typeof(ZoteroExportResultDto))]
[JsonSerializable(typeof(ProviderErrorEnvelope))]
public sealed partial class ZoteroJsonContext : JsonSerializerContext
{
}
