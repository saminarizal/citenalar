namespace CiteNalar.Domain.Search;

/// <summary>
/// Konfigurasi pencarian tersimpan (tabel search_queries, docs/07). Query disimpan sebagai JSON
/// kontrak engine agar re-run memakai parameter yang persis sama.
/// </summary>
public sealed class SavedSearch
{
    public const int MaxNameLength = 200;

    private SavedSearch()
    {
        Name = string.Empty;
        QueryJson = string.Empty;
        ProvidersJson = string.Empty;
    }

    public SavedSearch(string name, string queryJson, string providersJson, DateTimeOffset now)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(queryJson);
        ArgumentException.ThrowIfNullOrWhiteSpace(providersJson);
        Id = Guid.CreateVersion7(now);
        Name = NormalizeName(name);
        QueryJson = queryJson;
        ProvidersJson = providersJson;
        CreatedAt = now;
        UpdatedAt = now;
    }

    public Guid Id { get; private set; }
    public string Name { get; private set; }
    public string QueryJson { get; private set; }
    public string ProvidersJson { get; private set; }
    public DateTimeOffset CreatedAt { get; private set; }
    public DateTimeOffset UpdatedAt { get; private set; }
    public DateTimeOffset? LastRunAt { get; private set; }
    public int RunCount { get; private set; }

    public void Rename(string name, DateTimeOffset now)
    {
        Name = NormalizeName(name);
        UpdatedAt = now;
    }

    public void MarkRun(DateTimeOffset now)
    {
        LastRunAt = now;
        RunCount++;
        UpdatedAt = now;
    }

    public static string NormalizeName(string name)
    {
        ArgumentNullException.ThrowIfNull(name);
        var trimmed = name.Trim();
        if (trimmed.Length == 0)
        {
            throw new ArgumentException("Name is required.", nameof(name));
        }
        return trimmed.Length <= MaxNameLength ? trimmed : trimmed[..MaxNameLength];
    }
}

/// <summary>Satu eksekusi pencarian (tabel search_history): status & jumlah hasil per provider.</summary>
public sealed class SearchRun
{
    private SearchRun()
    {
        TranslatedQueriesJson = string.Empty;
        ProviderStatusJson = string.Empty;
    }

    public SearchRun(Guid savedSearchId, string translatedQueriesJson, string providerStatusJson, int resultCount,
        DateTimeOffset startedAt, DateTimeOffset? finishedAt)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(resultCount);
        Id = Guid.CreateVersion7(startedAt);
        SavedSearchId = savedSearchId;
        TranslatedQueriesJson = translatedQueriesJson;
        ProviderStatusJson = providerStatusJson;
        ResultCount = resultCount;
        StartedAt = startedAt;
        FinishedAt = finishedAt;
    }

    public Guid Id { get; private set; }
    public Guid SavedSearchId { get; private set; }
    public Guid? ProjectId { get; private set; }
    public string TranslatedQueriesJson { get; private set; }
    public string ProviderStatusJson { get; private set; }
    public int ResultCount { get; private set; }
    public string? SnapshotRef { get; private set; }
    public DateTimeOffset StartedAt { get; private set; }
    public DateTimeOffset? FinishedAt { get; private set; }
}
