using System.Globalization;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization.Metadata;
using CiteNalar.Application.Engine;
using CiteNalar.Application.Verification;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>IVerificationClient di atas API lokal engine (/v1/documents, /v1/verify, /v1/models).</summary>
public sealed class EngineVerificationClient(IEngineHost host) : IVerificationClient, IDisposable
{
    private static readonly VerificationJsonContext Json = VerificationJsonContext.Default;
    private HttpClient? _http;
    private EngineHandshake? _boundTo;

    public Task<ParseResultDto> ParseAsync(ParseRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/documents/parse", JsonContent.Create(request, Json.ParseRequestDto), Json.ParseResultDto, ct);

    public Task<VerifyJobStatusDto> StartAsync(VerifyRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/verify", JsonContent.Create(request, Json.VerifyRequestDto), Json.VerifyJobStatusDto, ct);

    public Task<VerifyJobStatusDto> GetStatusAsync(string jobId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, $"v1/verify/{Uri.EscapeDataString(jobId)}", null, Json.VerifyJobStatusDto, ct);

    public Task<VerifyResultsPageDto> GetResultsAsync(string jobId, int offset, int limit, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get,
            string.Create(CultureInfo.InvariantCulture, $"v1/verify/{Uri.EscapeDataString(jobId)}/results?offset={offset}&limit={limit}"),
            null, Json.VerifyResultsPageDto, ct);

    public Task<VerifyJobStatusDto> CancelAsync(string jobId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Delete, $"v1/jobs/{Uri.EscapeDataString(jobId)}", null, Json.VerifyJobStatusDto, ct);

    public async Task<byte[]> GetReportAsync(string jobId, string format, string lang, CancellationToken ct = default)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, new Uri(
            $"v1/verify/{Uri.EscapeDataString(jobId)}/report?format={Uri.EscapeDataString(format)}&lang={Uri.EscapeDataString(lang)}",
            UriKind.Relative));
        using var response = await Client().SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, ct).ConfigureAwait(false);
        return await response.Content.ReadAsByteArrayAsync(ct).ConfigureAwait(false);
    }

    public Task<AnnotateResultDto> AnnotateDocxAsync(AnnotateRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/documents/annotate", JsonContent.Create(request, Json.AnnotateRequestDto), Json.AnnotateResultDto, ct);

    public Task<ModelsDto> GetModelsAsync(CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, "v1/models", null, Json.ModelsDto, ct);

    public Task<ModelStateDto> DownloadModelAsync(string modelId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, $"v1/models/{Uri.EscapeDataString(modelId)}/download", null, Json.ModelStateDto, ct);

    public Task<ModelVerifyDto> VerifyModelAsync(string modelId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, $"v1/models/{Uri.EscapeDataString(modelId)}/verify", null, Json.ModelVerifyDto, ct);

    public Task<ModelDeleteDto> DeleteModelAsync(string modelId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Delete, $"v1/models/{Uri.EscapeDataString(modelId)}", null, Json.ModelDeleteDto, ct);

    public Task<ActiveModelsDto> SetActiveModelsAsync(SetActiveModelsDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Put, "v1/models/active", JsonContent.Create(request, Json.SetActiveModelsDto), Json.ActiveModelsDto, ct);

    private static readonly JournalRankJsonContext RankJson = JournalRankJsonContext.Default;

    public Task<JournalRankStatusDto> GetJournalRankStatusAsync(CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, "v1/journal-rank/status", null, RankJson.JournalRankStatusDto, ct);

    public Task<SjrInfoDto> ImportSjrAsync(SjrUploadDto upload, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/journal-rank/sjr", JsonContent.Create(upload, RankJson.SjrUploadDto), RankJson.SjrInfoDto, ct);

    public Task DeleteSjrAsync(CancellationToken ct = default) => SendNoResultAsync(HttpMethod.Delete, "v1/journal-rank/sjr", ct);

    public Task<JournalRankLookupDto> LookupJournalRanksAsync(JournalRankLookupRequestDto request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/journal-rank/lookup", JsonContent.Create(request, RankJson.JournalRankLookupRequestDto),
            RankJson.JournalRankLookupDto, ct);

    public Task ClearSintaCacheAsync(CancellationToken ct = default) =>
        SendNoResultAsync(HttpMethod.Delete, "v1/journal-rank/sinta-cache", ct);

    private async Task SendNoResultAsync(HttpMethod method, string path, CancellationToken ct)
    {
        using var request = new HttpRequestMessage(method, new Uri(path, UriKind.Relative));
        using var response = await Client().SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, ct).ConfigureAwait(false);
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
            _http = EngineProcessManager.CreateHttpClient(connection, TimeSpan.FromMinutes(5));
            _boundTo = connection;
        }
        return _http;
    }

    public void Dispose() => _http?.Dispose();
}
