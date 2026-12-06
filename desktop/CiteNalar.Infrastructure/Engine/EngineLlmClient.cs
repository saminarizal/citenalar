using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization.Metadata;
using CiteNalar.Application.Engine;
using CiteNalar.Application.Llm;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>ILlmClient di atas /v1/llm/* engine lokal. Generasi di CPU bisa beberapa menit; batas waktu 15 menit.</summary>
public sealed class EngineLlmClient(IEngineHost host) : ILlmClient, IDisposable
{
    private static readonly LlmJsonContext Json = LlmJsonContext.Default;
    private HttpClient? _http;
    private EngineHandshake? _boundTo;

    public Task<LlmStatusDto> StatusAsync(CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, "v1/llm/status", null, Json.LlmStatusDto, ct);

    public Task<ParaphraseResultDto> BenchmarkAsync(LlmBenchmarkRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/llm/benchmark", JsonContent.Create(request, Json.LlmBenchmarkRequestDto), Json.ParaphraseResultDto, ct);

    public Task<ParaphraseResultDto> ParaphraseAsync(ParaphraseRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/paraphrase", JsonContent.Create(request, Json.ParaphraseRequestDto), Json.ParaphraseResultDto, ct);

    private async Task<T> SendAsync<T>(HttpMethod method, string path, HttpContent? content, JsonTypeInfo<T> typeInfo, CancellationToken ct)
    {
        using var request = new HttpRequestMessage(method, new Uri(path, UriKind.Relative)) { Content = content };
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
            _http = EngineProcessManager.CreateHttpClient(connection, TimeSpan.FromMinutes(15));
            _boundTo = connection;
        }
        return _http;
    }

    public void Dispose() => _http?.Dispose();
}
