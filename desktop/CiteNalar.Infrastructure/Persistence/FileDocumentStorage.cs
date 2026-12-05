using System.Text.RegularExpressions;
using CiteNalar.Application.Verification;

namespace CiteNalar.Infrastructure.Persistence;

/// <summary>Menyimpan dokumen di &lt;engine data&gt;/documents/&lt;sha256&gt;&lt;ext&gt; (engine hanya membaca path di dalam data dir-nya).</summary>
public sealed partial class FileDocumentStorage(string engineDataDirectory) : IDocumentStorage
{
    private const string Folder = "documents";

    [GeneratedRegex("^[0-9a-f]{64}$")]
    private static partial Regex ShaPattern();

    [GeneratedRegex(@"^\.[a-z0-9]{1,10}$")]
    private static partial Regex ExtPattern();

    public async Task<string> SaveAsync(Stream content, string sha256, string extension, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(content);
        if (!ShaPattern().IsMatch(sha256) || !ExtPattern().IsMatch(extension))
        {
            throw new ArgumentException("Nama berkas tidak valid.");
        }
        var dir = Path.Combine(engineDataDirectory, Folder);
        Directory.CreateDirectory(dir);
        var relative = $"{Folder}/{sha256}{extension}";
        var full = Path.Combine(dir, sha256 + extension);
        if (!File.Exists(full))
        {
            var tmp = full + ".tmp";
            await using (var fs = new FileStream(tmp, FileMode.Create, FileAccess.Write, FileShare.None))
            {
                await content.CopyToAsync(fs, ct).ConfigureAwait(false);
            }
            File.Move(tmp, full, overwrite: true);
        }
        return relative;
    }

    public bool Delete(string relativePath)
    {
        ArgumentNullException.ThrowIfNull(relativePath);
        var baseDir = Path.GetFullPath(engineDataDirectory);
        var full = Path.GetFullPath(Path.Combine(baseDir, relativePath));
        if (!full.StartsWith(baseDir + Path.DirectorySeparatorChar, StringComparison.Ordinal) || !File.Exists(full))
        {
            return false;
        }
        File.Delete(full);
        return true;
    }
}
