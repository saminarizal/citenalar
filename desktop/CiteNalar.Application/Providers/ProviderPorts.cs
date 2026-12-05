using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Providers;

/// <summary>Port: operasi provider akademik di AI Engine (docs/08 §3).</summary>
public interface IProviderClient
{
    Task<IReadOnlyList<ProviderView>> GetProvidersAsync(CancellationToken ct = default);
    Task SetCredentialsAsync(string providerId, string? apiKey, string? insttoken, CancellationToken ct = default);
    Task SetContactEmailAsync(string? email, CancellationToken ct = default);
    Task<ConnectionResultDto> TestConnectionAsync(string providerId, CancellationToken ct = default);
    Task<ProviderSearchResultDto> SearchAsync(string providerId, SearchQueryDto query, CancellationToken ct = default);
    Task<ImportResultDto> ImportAsync(ImportRequest request, CancellationToken ct = default);
    Task<IReadOnlyList<OutgoingRequestDto>> GetOutgoingRequestsAsync(int limit = 100, CancellationToken ct = default);
    Task<BrowserLinkDto> GetScholarSearchLinkAsync(SearchQueryDto query, CancellationToken ct = default);
    Task<BrowserLinkDto> GetScholarProfileLinkAsync(string authorName, CancellationToken ct = default);
    Task<AuthorSearchResultDto> SearchAuthorsAsync(string query, int limit = 10, CancellationToken ct = default);
    Task<AuthorWorksDto> GetAuthorWorksAsync(string providerId, string authorId, int limit = 200, CancellationToken ct = default);
}
