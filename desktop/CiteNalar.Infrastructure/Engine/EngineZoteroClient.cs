using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization.Metadata;
using CiteNalar.Application.Engine;
using CiteNalar.Application.Zotero;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>IZoteroClient di atas /v1/zotero/* engine lokal. Key ada di body (bukan URL) dan tidak dicatat.</summary>
public sealed class EngineZoteroClient(IEngineHost host) : IZoteroClient, IDisposable
{
    private static readonly ZoteroJsonContext Json = ZoteroJsonContext.Default;
    private HttpClient? _http;
    private EngineHandshake? _boundTo;

    public Task<ZoteroKeyInfoDto> KeyInfoAsync(string apiKey, CancellationToken ct = default) =>
        PostAsync("v1/zotero/key", JsonContent.Create(new ZoteroKeyRequestDto(apiKey), Json.ZoteroKeyRequestDto), Json.ZoteroKeyInfoDto, ct);

    public Task<ZoteroCollectionsDto> CollectionsAsync(string apiKey, CancellationToken ct = default) =>
        PostAsync("v1/zotero/collections", JsonContent.Create(new ZoteroKeyRequestDto(apiKey), Json.ZoteroKeyRequestDto),
            Json.ZoteroCollectionsDto, ct);

    public Task<ZoteroImportResultDto> ImportAsync(ZoteroImportRequestDto request, CancellationToken ct = default) =>
        PostAsync("v1/zotero/import", JsonContent.Create(request, Json.ZoteroImportRequestDto), Json.ZoteroImportResultDto, ct);

    public Task<ZoteroExportResultDto> ExportAsync(ZoteroExportRequestDto request, CancellationToken ct = default) =>
        PostAsync("v1/zotero/export", JsonContent.Create(request, Json.ZoteroExportRequestDto), Json.ZoteroExportResultDto, ct);

    private async Task<T> PostAsync<T>(string path, HttpContent content, JsonTypeInfo<T> typeInfo, CancellationToken ct)
    {
        using var request = new HttpRequestMessage(HttpMethod.Post, new Uri(path, UriKind.Relative)) { Content = content };
        using var response = await Client().SendAsync(request, ct).ConfigureAwait(false);
        if (!response.IsSuccessStatusCode)
        {
            ProviderErrorEnvelope? envelope = null;
            try { envelope = await response.Content.ReadFromJsonAsync(Json.ProviderErrorEnvelope, ct).ConfigureAwait(false); }
            catch (JsonException) { }
            throw new EngineApiException((int)response.StatusCode, envelope?.Error.Code ?? "HTTP_ERROR",
                envelope?.Error.Message ?? response.ReasonPhrase ?? "error");
        }
        return await response.Content.ReadFromJsonAsync(typeInfo, ct).ConfigureAwait(false)
            ?? throw new EngineApiException((int)response.StatusCode, "EMPTY_BODY", "Engine returned an empty body.");
    }

    private HttpClient Client()
    {
        var connection = host.Connection ?? throw new InvalidOperationException("AI Engine is not running.");
        if (_http is null || !ReferenceEquals(_boundTo, connection))
        {
            _http?.Dispose();
            _http = EngineProcessManager.CreateHttpClient(connection, TimeSpan.FromMinutes(5));
            _boundTo = connection;
        }
        return _http;
    }

    public void Dispose() => _http?.Dispose();
}
