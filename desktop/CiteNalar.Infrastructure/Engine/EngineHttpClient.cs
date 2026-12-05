using System.Net.Http.Json;
using System.Text.Json.Serialization.Metadata;
using CiteNalar.Application.Engine;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>Klien HTTP ke engine lokal; membangun ulang HttpClient bila koneksi (port/token) berubah.</summary>
public sealed class EngineHttpClient(IEngineHost host) : IEngineClient, IDisposable
{
    private HttpClient? _http;
    private EngineHandshake? _boundTo;

    public Task<EngineHealth> GetHealthAsync(CancellationToken cancellationToken = default) =>
        GetAsync("v1/health", EngineJsonContext.Default.EngineHealth, cancellationToken);

    public Task<EngineHardware> GetHardwareAsync(CancellationToken cancellationToken = default) =>
        GetAsync("v1/system/hardware", EngineJsonContext.Default.EngineHardware, cancellationToken);

    public Task<EngineProcessStats> GetProcessStatsAsync(CancellationToken cancellationToken = default) =>
        GetAsync("v1/system/process", EngineJsonContext.Default.EngineProcessStats, cancellationToken);

    private async Task<T> GetAsync<T>(string path, JsonTypeInfo<T> typeInfo, CancellationToken cancellationToken)
    {
        var http = Client();
        using var response = await http.GetAsync(new Uri(path, UriKind.Relative), cancellationToken).ConfigureAwait(false);
        if (!response.IsSuccessStatusCode)
        {
            var envelope = await TryReadError(response, cancellationToken).ConfigureAwait(false);
            throw new EngineApiException((int)response.StatusCode, envelope?.Error.Code ?? "HTTP_ERROR", envelope?.Error.Message ?? response.ReasonPhrase ?? "error");
        }
        return await response.Content.ReadFromJsonAsync(typeInfo, cancellationToken).ConfigureAwait(false)
            ?? throw new EngineApiException((int)response.StatusCode, "EMPTY_BODY", "Engine returned an empty body.");
    }

    private static async Task<EngineErrorEnvelope?> TryReadError(HttpResponseMessage response, CancellationToken ct)
    {
        try
        {
            return await response.Content.ReadFromJsonAsync(EngineJsonContext.Default.EngineErrorEnvelope, ct).ConfigureAwait(false);
        }
        catch (System.Text.Json.JsonException)
        {
            return null;
        }
    }

    private HttpClient Client()
    {
        var connection = host.Connection ?? throw new InvalidOperationException("AI Engine is not running.");
        if (_http is null || !ReferenceEquals(_boundTo, connection))
        {
            _http?.Dispose();
            _http = EngineProcessManager.CreateHttpClient(connection, TimeSpan.FromSeconds(30));
            _boundTo = connection;
        }
        return _http;
    }

    public void Dispose() => _http?.Dispose();
}

public sealed class EngineApiException(int statusCode, string code, string message) : Exception(message)
{
    public int StatusCode { get; } = statusCode;
    public string Code { get; } = code;

    /// <summary>Status provider (mis. "not_configured", "subscription_required") bila error berasal dari provider.</summary>
    public string? ProviderStatus { get; init; }
}
