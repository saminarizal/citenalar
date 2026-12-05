using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization.Metadata;
using CiteNalar.Application.Engine;
using CiteNalar.Application.Providers;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>Implementasi IProviderClient di atas API lokal engine.</summary>
public sealed class EngineProviderClient(IEngineHost host) : IProviderClient, IDisposable
{
    private static readonly ProviderJsonContext Json = ProviderJsonContext.Default;
    private HttpClient? _http;
    private EngineHandshake? _boundTo;

    public async Task<IReadOnlyList<ProviderView>> GetProvidersAsync(CancellationToken ct = default) =>
        await SendAsync(HttpMethod.Get, "v1/providers", null, Json.ListProviderView, ct).ConfigureAwait(false);

    public Task SetCredentialsAsync(string providerId, string? apiKey, string? insttoken, CancellationToken ct = default) =>
        SendNoContentAsync(HttpMethod.Put, $"v1/providers/{Uri.EscapeDataString(providerId)}/credentials",
            JsonContent.Create(new CredentialsRequest(apiKey, insttoken), Json.CredentialsRequest), ct);

    public Task SetContactEmailAsync(string? email, CancellationToken ct = default) =>
        SendNoContentAsync(HttpMethod.Put, "v1/providers/contact",
            JsonContent.Create(new ContactRequest(email), Json.ContactRequest), ct);

    public Task<ConnectionResultDto> TestConnectionAsync(string providerId, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, $"v1/providers/{Uri.EscapeDataString(providerId)}/test", null, Json.ConnectionResultDto, ct);

    public Task<ProviderSearchResultDto> SearchAsync(string providerId, SearchQueryDto query, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, $"v1/providers/{Uri.EscapeDataString(providerId)}/search",
            JsonContent.Create(query, Json.SearchQueryDto), Json.ProviderSearchResultDto, ct);

    public Task<ImportResultDto> ImportAsync(ImportRequest request, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/import/bibliographic",
            JsonContent.Create(request, Json.ImportRequest), Json.ImportResultDto, ct);

    public async Task<IReadOnlyList<OutgoingRequestDto>> GetOutgoingRequestsAsync(int limit = 100, CancellationToken ct = default) =>
        await SendAsync(HttpMethod.Get, $"v1/providers/requests?limit={limit}", null, Json.ListOutgoingRequestDto, ct)
            .ConfigureAwait(false);

    public Task<BrowserLinkDto> GetScholarSearchLinkAsync(SearchQueryDto query, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/providers/gscholar/browser-link",
            JsonContent.Create(query, Json.SearchQueryDto), Json.BrowserLinkDto, ct);

    public Task<BrowserLinkDto> GetScholarProfileLinkAsync(string authorName, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, "v1/providers/gscholar_profile/browser-link",
            JsonContent.Create(new AuthorLinkRequest(authorName), Json.AuthorLinkRequest), Json.BrowserLinkDto, ct);

    public Task<AuthorSearchResultDto> SearchAuthorsAsync(string query, int limit = 10, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, $"v1/authors/search?q={Uri.EscapeDataString(query)}&limit={limit}", null, Json.AuthorSearchResultDto, ct);

    public Task<AuthorWorksDto> GetAuthorWorksAsync(string providerId, string authorId, int limit = 200, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Get, $"v1/authors/{Uri.EscapeDataString(providerId)}/{Uri.EscapeDataString(authorId)}/works?limit={limit}",
            null, Json.AuthorWorksDto, ct);

    private async Task<T> SendAsync<T>(HttpMethod method, string path, HttpContent? content, JsonTypeInfo<T> typeInfo,
        CancellationToken ct)
    {
        using var request = new HttpRequestMessage(method, new Uri(path, UriKind.Relative)) { Content = content };
        using var response = await Client().SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, ct).ConfigureAwait(false);
        return await response.Content.ReadFromJsonAsync(typeInfo, ct).ConfigureAwait(false)
            ?? throw new EngineApiException((int)response.StatusCode, "EMPTY_BODY", "Engine returned an empty body.");
    }

    private async Task SendNoContentAsync(HttpMethod method, string path, HttpContent content, CancellationToken ct)
    {
        using var request = new HttpRequestMessage(method, new Uri(path, UriKind.Relative)) { Content = content };
        using var response = await Client().SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, ct).ConfigureAwait(false);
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
            _http = EngineProcessManager.CreateHttpClient(connection, TimeSpan.FromMinutes(3));
            _boundTo = connection;
        }
        return _http;
    }

    public void Dispose() => _http?.Dispose();
}
