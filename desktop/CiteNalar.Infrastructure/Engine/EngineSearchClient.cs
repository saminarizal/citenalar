using System.Globalization;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization.Metadata;
using CiteNalar.Application.Engine;
using CiteNalar.Application.Search;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>Implementasi ISearchClient di atas API lokal engine (/v1/search, /v1/bibliometrics, /v1/cache).</summary>
public sealed class EngineSearchClient(IEngineHost host) : ISearchClient, IDisposable
{
    private static readonly SearchJsonContext Json = SearchJsonContext.Default;
    private HttpClient? _http;
    private HttpClient? _slow;
    private EngineHandshake? _boundTo;

    public Task<TranslatePreviewDto> TranslateAsync(TranslateRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/search/translate", JsonContent.Create(request, Json.TranslateRequestDto),
            Json.TranslatePreviewDto, ct);

    public Task<JobStatusDto> StartAsync(SearchRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/search", JsonContent.Create(request, Json.SearchRequestDto), Json.JobStatusDto, ct);

    public Task<JobStatusDto> GetStatusAsync(string jobId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, $"v1/search/{Uri.EscapeDataString(jobId)}", null, Json.JobStatusDto, ct);

    public Task<ResultsPageDto> GetResultsAsync(string jobId, int offset, int limit, string sort = "relevance",
        CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get,
            string.Create(CultureInfo.InvariantCulture,
                $"v1/search/{Uri.EscapeDataString(jobId)}/results?offset={offset}&limit={limit}&sort={Uri.EscapeDataString(sort)}"),
            null, Json.ResultsPageDto, ct);

    public Task<JobStatusDto> CancelAsync(string jobId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Delete, $"v1/jobs/{Uri.EscapeDataString(jobId)}", null, Json.JobStatusDto, ct);

    public Task<BiblioMetricsDto> BibliometricsAsync(BiblioRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/bibliometrics", JsonContent.Create(request, Json.BiblioRequestDto),
            Json.BiblioMetricsDto, ct);

    public Task<CacheStatsDto> GetCacheStatsAsync(CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, "v1/cache/stats", null, Json.CacheStatsDto, ct);

    public async Task ClearCacheAsync(string? provider = null, CancellationToken ct = default)
    {
        var path = provider is null ? "v1/cache" : $"v1/cache?provider={Uri.EscapeDataString(provider)}";
        using var request = new HttpRequestMessage(HttpMethod.Delete, new Uri(path, UriKind.Relative));
        using var response = await Client().SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, ct).ConfigureAwait(false);
    }

    public async Task<RecommendResultDto> RecommendAsync(RecommendRequestDto request, CancellationToken ct = default)
    {
        // Pencarian beberapa sumber + NLI tiap kandidat di CPU bisa lebih dari 60 detik: klien tersendiri, batas 5 menit.
        Client();
        _slow ??= EngineProcessManager.CreateHttpClient(_boundTo!, TimeSpan.FromMinutes(5));
        using var msg = new HttpRequestMessage(HttpMethod.Post, new Uri("v1/recommend", UriKind.Relative))
        {
            Content = JsonContent.Create(request, Json.RecommendRequestDto),
        };
        using var response = await _slow.SendAsync(msg, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, ct).ConfigureAwait(false);
        return await response.Content.ReadFromJsonAsync(Json.RecommendResultDto, ct).ConfigureAwait(false)
            ?? throw new EngineApiException((int)response.StatusCode, "EMPTY_BODY", "Engine returned an empty body.");
    }

    public Task<RecommendJobStatusDto> StartRecommendAsync(RecommendRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/recommend/jobs", JsonContent.Create(request, Json.RecommendRequestDto),
            Json.RecommendJobStatusDto, ct);

    public Task<RecommendJobStatusDto> GetRecommendJobAsync(string jobId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, $"v1/recommend/jobs/{Uri.EscapeDataString(jobId)}", null, Json.RecommendJobStatusDto, ct);

    public Task<RecommendJobStatusDto> CancelRecommendAsync(string jobId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Delete, $"v1/recommend/jobs/{Uri.EscapeDataString(jobId)}", null, Json.RecommendJobStatusDto, ct);

    public async Task<ModelWarmupDto> WarmupModelsAsync(CancellationToken ct = default)
    {
        // Memuat model di CPU bisa lebih dari 60 detik pada laptop lama: pakai klien berbatas 5 menit.
        Client();
        _slow ??= EngineProcessManager.CreateHttpClient(_boundTo!, TimeSpan.FromMinutes(5));
        using var msg = new HttpRequestMessage(HttpMethod.Post, new Uri("v1/models/warmup", UriKind.Relative));
        using var response = await _slow.SendAsync(msg, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, ct).ConfigureAwait(false);
        return await response.Content.ReadFromJsonAsync(Json.ModelWarmupDto, ct).ConfigureAwait(false)
            ?? throw new EngineApiException((int)response.StatusCode, "EMPTY_BODY", "Engine returned an empty body.");
    }

    private async Task<T> SendAsync<T>(HttpMethod method, string path, HttpContent? content, JsonTypeInfo<T> typeInfo,
        CancellationToken ct)
    {
        using var request = new HttpRequestMessage(method, new Uri(path, UriKind.Relative)) { Content = content };
        using var response = await Client().SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, ct).ConfigureAwait(false);
        return await response.Content.ReadFromJsonAsync(typeInfo, ct).ConfigureAwait(false)
            ?? throw new EngineApiException((int)response.StatusCode, "EMPTY_BODY", "Engine returned an empty body.");
    }

    private static async Task EnsureSuccessAsync(HttpResponseMessage response, CancellationToken ct)
    {
        if (response.IsSuccessStatusCode)
        {
            return;
        }
        ProviderErrorEnvelope? envelope = null;
        try
        {
            envelope = await response.Content.ReadFromJsonAsync(Json.ProviderErrorEnvelope, ct).ConfigureAwait(false);
        }
        catch (JsonException)
        {
        }
        throw new EngineApiException(
            (int)response.StatusCode,
            envelope?.Error.Code ?? "HTTP_ERROR",
            envelope?.Error.Message ?? response.ReasonPhrase ?? "error")
        {
            ProviderStatus = envelope?.Error.ProviderStatus,
        };
    }

    private HttpClient Client()
    {
        var connection = host.Connection ?? throw new InvalidOperationException("AI Engine is not running.");
        if (_http is null || !ReferenceEquals(_boundTo, connection))
        {
            _http?.Dispose();
            _slow?.Dispose();
            _slow = null;
            _http = EngineProcessManager.CreateHttpClient(connection, TimeSpan.FromSeconds(60));
            _boundTo = connection;
        }
        return _http;
    }

    public void Dispose()
    {
        _http?.Dispose();
        _slow?.Dispose();
    }
}
