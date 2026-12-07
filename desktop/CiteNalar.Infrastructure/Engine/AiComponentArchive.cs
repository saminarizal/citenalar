using System.Formats.Tar;
using System.IO.Compression;
using System.Security.Cryptography;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>
/// Membongkar arsip komponen AI (tar + Brotli, dibuat scripts/engine/pack_ml.py) dengan aman: hanya berkas dan
/// folder biasa di bawah satu folder puncak <c>engine-ml/</c>, tanpa path absolut, "..", tautan, atau berkas
/// perangkat, dan dengan batas ukuran total. Arsip yang melanggar ditolak seluruhnya.
/// </summary>
public static class AiComponentArchive
{
    public const string TopFolder = "engine-ml";

    public static async Task<string> Sha256Async(string path, CancellationToken ct = default)
    {
        await using var f = File.OpenRead(path);
        var hash = await SHA256.HashDataAsync(f, ct).ConfigureAwait(false);
        return Convert.ToHexStringLower(hash);
    }

    /// <summary>
    /// Bongkar <paramref name="archivePath"/> ke <paramref name="destination"/> (dibuat bila belum ada). Hasilnya
    /// <c>destination/engine-ml/...</c>. Melempar <see cref="InvalidDataException"/> untuk arsip yang tidak sah.
    /// </summary>
    public static async Task<(long Bytes, int Files)> ExtractAsync(string archivePath, string destination, long maxBytes,
        IProgress<long>? progress = null, CancellationToken ct = default)
    {
        var root = Path.GetFullPath(destination);
        Directory.CreateDirectory(root);
        long total = 0;
        var files = 0;
        await using var file = File.OpenRead(archivePath);
        await using var brotli = new BrotliStream(file, CompressionMode.Decompress);
        await using var tar = new TarReader(brotli);
        while (await tar.GetNextEntryAsync(copyData: false, ct).ConfigureAwait(false) is { } entry)
        {
            var target = SafeTarget(root, entry.Name);
            switch (entry.EntryType)
            {
                case TarEntryType.Directory:
                    Directory.CreateDirectory(target);
                    break;
                case TarEntryType.RegularFile or TarEntryType.V7RegularFile:
                    total += entry.Length;
                    if (total > maxBytes)
                    {
                        throw new InvalidDataException("Arsip komponen AI lebih besar dari yang diharapkan.");
                    }
                    Directory.CreateDirectory(Path.GetDirectoryName(target)!);
                    await using (var outFile = new FileStream(target, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1 << 16, useAsync: true))
                    {
                        if (entry.DataStream is { } data)
                        {
                            await data.CopyToAsync(outFile, ct).ConfigureAwait(false);
                        }
                    }
                    files++;
                    progress?.Report(total);
                    break;
                case TarEntryType.ExtendedAttributes or TarEntryType.GlobalExtendedAttributes:
                    break;
                default:
                    throw new InvalidDataException($"Jenis entri tidak diizinkan di arsip komponen AI: {entry.EntryType} ({entry.Name}).");
            }
        }
        if (files == 0)
        {
            throw new InvalidDataException("Arsip komponen AI kosong.");
        }
        return (total, files);
    }

    /// <summary>Path tujuan yang sah untuk nama entri tar, atau <see cref="InvalidDataException"/>.</summary>
    public static string SafeTarget(string root, string entryName)
    {
        ArgumentNullException.ThrowIfNull(entryName);
        var name = entryName.Replace('\\', '/');
        if (name.StartsWith('/') || name.Contains(':', StringComparison.Ordinal))
        {
            throw new InvalidDataException($"Path absolut tidak diizinkan: {entryName}");
        }
        var parts = name.Split('/', StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length == 0 || parts[0] != TopFolder || parts.Any(p => p is "." or ".."))
        {
            throw new InvalidDataException($"Entri di luar folder {TopFolder}/: {entryName}");
        }
        var full = Path.GetFullPath(Path.Combine([root, .. parts]));
        var prefix = Path.TrimEndingDirectorySeparator(root) + Path.DirectorySeparatorChar;
        if (!full.StartsWith(prefix, OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal))
        {
            throw new InvalidDataException($"Entri keluar dari folder tujuan: {entryName}");
        }
        return full;
    }
}
