using CiteNalar.Application.Engine;
using CiteNalar.Application.Library;
using CiteNalar.Domain.Library;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Zotero;

/// <summary>Port: endpoint /v1/zotero/* di AI Engine.</summary>
public interface IZoteroClient
{
    Task<ZoteroKeyInfoDto> KeyInfoAsync(string apiKey, CancellationToken ct = default);
    Task<ZoteroCollectionsDto> CollectionsAsync(string apiKey, CancellationToken ct = default);
    Task<ZoteroImportResultDto> ImportAsync(ZoteroImportRequestDto request, CancellationToken ct = default);
    Task<ZoteroExportResultDto> ExportAsync(ZoteroExportRequestDto request, CancellationToken ct = default);
}

public sealed record ZoteroImportSummary(AddResult Added, int Skipped, int Total);

/// <summary>
/// Sinkronisasi pustaka proyek dengan Zotero (Web API). Key hanya di OS secure storage; dikirim ke engine lokal
/// per permintaan dan tidak pernah ditulis ke app.db, berkas, atau log.
/// </summary>
public sealed class ZoteroService(ISecretStore secrets, IZoteroClient engine, LibraryService library)
{
    private const string KeyName = "zotero.api_key";

    public async Task<bool> HasKeyAsync() => !string.IsNullOrEmpty(await secrets.GetAsync(KeyName).ConfigureAwait(false));

    /// <summary>Cek key ke Zotero dulu; hanya disimpan bila valid dan bisa membaca pustaka.</summary>
    public async Task<ZoteroKeyInfoDto> SaveKeyAsync(string apiKey, CancellationToken ct = default)
    {
        var key = (apiKey ?? "").Trim();
        if (key.Length == 0) { throw new ArgumentException("Key Zotero kosong.", nameof(apiKey)); }
        var info = await engine.KeyInfoAsync(key, ct).ConfigureAwait(false);
        if (!info.CanRead) { throw new InvalidOperationException("Key ini tidak punya izin membaca pustaka pribadi."); }
        await secrets.SetAsync(KeyName, key).ConfigureAwait(false);
        return info;
    }

    public void RemoveKey() => secrets.Remove(KeyName);

    public async Task<ZoteroKeyInfoDto> KeyInfoAsync(CancellationToken ct = default) =>
        await engine.KeyInfoAsync(await KeyAsync().ConfigureAwait(false), ct).ConfigureAwait(false);

    public async Task<IReadOnlyList<ZoteroCollectionDto>> CollectionsAsync(CancellationToken ct = default) =>
        (await engine.CollectionsAsync(await KeyAsync().ConfigureAwait(false), ct).ConfigureAwait(false)).Collections;

    /// <summary>Impor ke pustaka proyek (asal "zotero"); duplikat digabung per DOI oleh <see cref="LibraryService"/>.</summary>
    public async Task<ZoteroImportSummary> ImportAsync(Guid projectId, ZoteroCollectionDto? collection, CancellationToken ct = default)
    {
        var res = await engine.ImportAsync(new ZoteroImportRequestDto(await KeyAsync().ConfigureAwait(false), collection?.Key), ct)
            .ConfigureAwait(false);
        var added = await library.AddAsync(projectId, res.Items.Select(p => LibraryEntry.From(p)).ToList(), "zotero", collection?.Name, ct)
            .ConfigureAwait(false);
        return new ZoteroImportSummary(added, res.Skipped, res.Items.Count);
    }

    public async Task<ZoteroExportResultDto> ExportAsync(IReadOnlyList<LibraryItem> items, ZoteroCollectionDto? collection,
        CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(items);
        if (items.Count == 0) { throw new InvalidOperationException("Tidak ada publikasi untuk dikirim."); }
        return await engine.ExportAsync(
            new ZoteroExportRequestDto(await KeyAsync().ConfigureAwait(false), collection?.Key, items.Select(ToExport).ToList()), ct)
            .ConfigureAwait(false);
    }

    public static ZoteroExportItemDto ToExport(LibraryItem i)
    {
        ArgumentNullException.ThrowIfNull(i);
        return new ZoteroExportItemDto(i.Title, LibraryService.Authors(i), i.Year, i.Venue, i.Doi, i.Abstract,
            i.OaUrl ?? (i.Doi is { } d ? $"https://doi.org/{d}" : null), i.DocumentType);
    }

    private async Task<string> KeyAsync() =>
        await secrets.GetAsync(KeyName).ConfigureAwait(false)
        ?? throw new InvalidOperationException("Key Zotero belum diatur.");
}
