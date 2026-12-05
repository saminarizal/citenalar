using System.Globalization;
using System.Text.Json;
using CiteNalar.Domain.Search;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Search;

/// <summary>
/// Riwayat pencarian: setiap pencarian yang dijalankan dicatat; permintaan identik memakai entri
/// yang sama (RunCount bertambah). Pengguna dapat mengganti nama, menjalankan ulang, dan menghapus.
/// </summary>
public sealed class SearchHistoryService(ISearchHistoryStore store, TimeProvider? clock = null)
{
    private readonly TimeProvider _clock = clock ?? TimeProvider.System;

    public static string SerializeRequest(SearchRequestDto request) =>
        JsonSerializer.Serialize(request, SearchJsonContext.Default.SearchRequestDto);

    public static SearchRequestDto DeserializeRequest(SavedSearch saved)
    {
        ArgumentNullException.ThrowIfNull(saved);
        return JsonSerializer.Deserialize(saved.QueryJson, SearchJsonContext.Default.SearchRequestDto)
            ?? throw new InvalidOperationException("Saved search is empty.");
    }

    public static string DefaultName(SearchRequestDto request, string? canonical)
    {
        ArgumentNullException.ThrowIfNull(request);
        var q = request.Query;
        var basis = canonical
            ?? (q.Doi is not null ? $"DOI {q.Doi}" : null)
            ?? (q.Pmid is not null ? $"PMID {q.Pmid}" : null)
            ?? q.Title ?? q.Author ?? q.Journal ?? q.Issn ?? "Pencarian";
        var years = q.YearFrom is null && q.YearTo is null ? "" : $" [{q.YearFrom}–{q.YearTo}]";
        return SavedSearch.NormalizeName(basis + years);
    }

    public Task<IReadOnlyList<SavedSearch>> ListAsync(CancellationToken ct = default) => store.ListAsync(ct);

    public Task<SavedSearch?> GetAsync(Guid id, CancellationToken ct = default) => store.GetAsync(id, ct);

    public Task<IReadOnlyList<SearchRun>> ListRunsAsync(Guid id, CancellationToken ct = default) => store.ListRunsAsync(id, ct);

    /// <summary>Catat satu eksekusi yang sudah selesai (berhasil, parsial, atau dibatalkan).</summary>
    public async Task<SavedSearch> RecordRunAsync(SearchRequestDto request, JobStatusDto status, int resultCount,
        CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(status);
        var now = _clock.GetUtcNow();
        var json = SerializeRequest(request);
        var saved = await store.FindByQueryJsonAsync(json, ct).ConfigureAwait(false);
        if (saved is null)
        {
            saved = new SavedSearch(DefaultName(request, status.QueryCanonical), json,
                JsonSerializer.Serialize(request.Providers.ToList(), HistoryJsonContext.Default.ListString), now);
            saved.MarkRun(now);
            await store.AddAsync(saved, ct).ConfigureAwait(false);
        }
        else
        {
            saved.MarkRun(now);
            await store.UpdateAsync(saved, ct).ConfigureAwait(false);
        }

        var translated = status.Providers.ToDictionary(p => p.Provider, p => p.TranslatedQuery);
        var providerStatus = status.Providers.Select(p => new ProviderRunSummary(
            p.Provider, p.State, p.Count, p.Total, p.Cached, p.Error?.Code, p.Error?.ProviderStatus)).ToList();
        var started = ParseTime(status.CreatedAt) ?? now;
        var finished = ParseTime(status.FinishedAt);
        await store.AddRunAsync(new SearchRun(saved.Id,
            JsonSerializer.Serialize(translated, HistoryJsonContext.Default.DictionaryStringNullableJsonElement),
            JsonSerializer.Serialize(providerStatus, HistoryJsonContext.Default.ListProviderRunSummary),
            resultCount, started, finished), ct).ConfigureAwait(false);
        return saved;
    }

    public async Task RenameAsync(Guid id, string name, CancellationToken ct = default)
    {
        var saved = await store.GetAsync(id, ct).ConfigureAwait(false)
            ?? throw new KeyNotFoundException($"Saved search {id} not found.");
        saved.Rename(name, _clock.GetUtcNow());
        await store.UpdateAsync(saved, ct).ConfigureAwait(false);
    }

    public Task<bool> DeleteAsync(Guid id, CancellationToken ct = default) => store.DeleteAsync(id, ct);

    private static DateTimeOffset? ParseTime(string? value) =>
        DateTimeOffset.TryParse(value, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out var t) ? t : null;

    public static IReadOnlyList<ProviderRunSummary> ParseProviderStatus(SearchRun run)
    {
        ArgumentNullException.ThrowIfNull(run);
        return JsonSerializer.Deserialize(run.ProviderStatusJson, HistoryJsonContext.Default.ListProviderRunSummary) ?? [];
    }
}

public sealed record ProviderRunSummary(
    string Provider, string State, int Count, int? Total, bool Cached, string? ErrorCode, string? ProviderStatus);
