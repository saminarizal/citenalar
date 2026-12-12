using CiteNalar.Application.Verification;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Desktop.Services;

/// <summary>
/// Peringkat jurnal untuk daftar publikasi (hasil pencarian, kandidat rekomendasi, sitasi yang diverifikasi).
/// Satu jurnal dicari sekali per sesi aplikasi; hasil engine sendiri juga di-cache (SINTA di disk).
/// </summary>
public sealed class JournalRankService(IVerificationClient client, UiPreferences prefs) : IDisposable
{
    private readonly Dictionary<string, JournalRankDto> _cache = new(StringComparer.Ordinal);
    private readonly SemaphoreSlim _gate = new(1, 1);

    /// <summary>Kunci API Elsevier terpasang (tanpa kunci, kuartil Scopus tidak bisa dicari). Null = belum diketahui.</summary>
    public bool? ScopusConfigured { get; private set; }

    public bool SintaEnabled => prefs.SintaLookup;

    public async Task RefreshInfoAsync(CancellationToken ct = default)
    {
        try { ScopusConfigured = (await client.GetJournalRankStatusAsync(ct).ConfigureAwait(false)).Scopus.Configured; }
        catch (Exception ex) when (ex is not OperationCanceledException) { }
    }

    /// <summary>Dipicu saat data SJR diimpor/dihapus atau cache SINTA dikosongkan.</summary>
    public event Action? Changed;

    public static string KeyOf(UnifiedRecordDto r) => JournalRanks.KeyOf(r);

    public JournalRankDto? Get(UnifiedRecordDto r) => _cache.GetValueOrDefault(KeyOf(r));

    /// <summary>Cari peringkat untuk publikasi yang belum diketahui. Kegagalan engine tidak dilempar (label tidak muncul).</summary>
    public async Task<bool> EnsureAsync(IEnumerable<UnifiedRecordDto> records, CancellationToken ct = default)
    {
        var todo = new Dictionary<string, JournalQueryDto>(StringComparer.Ordinal);
        foreach (var r in records)
        {
            var key = KeyOf(r);
            if (key == "venue:" || _cache.ContainsKey(key) || todo.ContainsKey(key))
            {
                continue;
            }
            todo[key] = new JournalQueryDto(key, r.Issn, r.Venue);
        }
        if (todo.Count == 0)
        {
            return false;
        }
        await _gate.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            foreach (var chunk in todo.Values.Chunk(100))
            {
                var res = await client.LookupJournalRanksAsync(new JournalRankLookupRequestDto(chunk, prefs.SintaLookup), ct)
                    .ConfigureAwait(false);
                ScopusConfigured = res.ScopusConfigured;
                foreach (var r in res.Results)
                {
                    // SINTA yang belum dicek (batas per permintaan) tidak disimpan, supaya dicoba lagi nanti.
                    if (r.SintaSkipped?.StartsWith("Batas", StringComparison.Ordinal) == true
                        || r.Scopus?.Status == "unavailable")
                    {
                        continue;
                    }
                    _cache[r.Key] = r;
                }
            }
            return true;
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            return false;
        }
        finally
        {
            _gate.Release();
        }
    }

    public void Dispose() => _gate.Dispose();

    public void Invalidate()
    {
        _cache.Clear();
        Changed?.Invoke();
    }

    public static bool Matches(JournalRankDto? rank, IReadOnlyCollection<string> filter) => JournalRanks.Matches(rank, filter);
}
