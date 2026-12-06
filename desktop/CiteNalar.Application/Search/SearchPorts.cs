using CiteNalar.Domain.Search;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Search;

/// <summary>Port: unified search di AI Engine (docs/08 §3).</summary>
public interface ISearchClient
{
    Task<TranslatePreviewDto> TranslateAsync(TranslateRequestDto request, CancellationToken ct = default);
    Task<JobStatusDto> StartAsync(SearchRequestDto request, CancellationToken ct = default);
    Task<JobStatusDto> GetStatusAsync(string jobId, CancellationToken ct = default);
    Task<ResultsPageDto> GetResultsAsync(string jobId, int offset, int limit, string sort = "relevance", CancellationToken ct = default);
    Task<JobStatusDto> CancelAsync(string jobId, CancellationToken ct = default);
    Task<BiblioMetricsDto> BibliometricsAsync(BiblioRequestDto request, CancellationToken ct = default);
    Task<CacheStatsDto> GetCacheStatsAsync(CancellationToken ct = default);
    Task ClearCacheAsync(string? provider = null, CancellationToken ct = default);

    /// <summary>Rekomendasi sitasi untuk sebuah klaim. Bisa memakan waktu (pencarian + NLI tiap kandidat).</summary>
    Task<RecommendResultDto> RecommendAsync(RecommendRequestDto request, CancellationToken ct = default);

    /// <summary>Mulai rekomendasi bertahap; ambil progres dan hasil parsial dengan <see cref="GetRecommendJobAsync"/>.</summary>
    Task<RecommendJobStatusDto> StartRecommendAsync(RecommendRequestDto request, CancellationToken ct = default);
    Task<RecommendJobStatusDto> GetRecommendJobAsync(string jobId, CancellationToken ct = default);
    Task<RecommendJobStatusDto> CancelRecommendAsync(string jobId, CancellationToken ct = default);

    /// <summary>Muat model embedding + NLI lebih awal. Melempar EngineApiException MODEL_NOT_INSTALLED bila belum terpasang.</summary>
    Task<ModelWarmupDto> WarmupModelsAsync(CancellationToken ct = default);
}

/// <summary>Port: riwayat pencarian di app.db (hanya .NET yang menulis, ADR-0003).</summary>
public interface ISearchHistoryStore
{
    Task<IReadOnlyList<SavedSearch>> ListAsync(CancellationToken ct = default);
    Task<SavedSearch?> GetAsync(Guid id, CancellationToken ct = default);
    Task<SavedSearch?> FindByQueryJsonAsync(string queryJson, CancellationToken ct = default);
    Task AddAsync(SavedSearch search, CancellationToken ct = default);
    Task UpdateAsync(SavedSearch search, CancellationToken ct = default);
    Task<bool> DeleteAsync(Guid id, CancellationToken ct = default);
    Task AddRunAsync(SearchRun run, CancellationToken ct = default);
    Task<IReadOnlyList<SearchRun>> ListRunsAsync(Guid savedSearchId, CancellationToken ct = default);
}
