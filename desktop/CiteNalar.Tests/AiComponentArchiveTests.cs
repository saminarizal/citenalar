using System.Formats.Tar;
using System.IO.Compression;
using System.Text;
using CiteNalar.Application.Engine;
using CiteNalar.Infrastructure.Engine;

namespace CiteNalar.Tests;

public sealed class AiComponentArchiveTests : IDisposable
{
    private readonly string _root = Path.Combine(Path.GetTempPath(), "citenalar-ml-" + Guid.NewGuid().ToString("N"));

    public AiComponentArchiveTests() => Directory.CreateDirectory(_root);

    public void Dispose()
    {
        if (Directory.Exists(_root)) { Directory.Delete(_root, true); }
    }

    /// <summary>Arsip seperti buatan pack_ml.py: tar (pax) lalu Brotli.</summary>
    private string MakeArchive(string name, params (string Path, string? Text, TarEntryType Type)[] entries)
    {
        var path = Path.Combine(_root, name);
        using var file = File.Create(path);
        using var br = new BrotliStream(file, CompressionLevel.Fastest);
        using (var tar = new TarWriter(br, TarEntryFormat.Pax, leaveOpen: true))
        {
            foreach (var (p, text, type) in entries)
            {
                var e = new PaxTarEntry(type, p);
                if (type == TarEntryType.SymbolicLink) { e.LinkName = "/etc/passwd"; }
                if (text is not null) { e.DataStream = new MemoryStream(Encoding.UTF8.GetBytes(text)); }
                tar.WriteEntry(e);
            }
        }
        return path;
    }

    [Fact]
    public async Task Extracts_files_under_engine_ml_and_reports_size()
    {
        var a = MakeArchive("ok.tar.br",
            ("engine-ml/", null, TarEntryType.Directory),
            ("engine-ml/ml-manifest.json", """{"ml_fingerprint":"fp"}""", TarEntryType.RegularFile),
            ("engine-ml/site-packages/torch/__init__.py", "x = 1\n", TarEntryType.RegularFile));
        var dest = Path.Combine(_root, "out");

        var (bytes, files) = await AiComponentArchive.ExtractAsync(a, dest, 1_000_000);

        Assert.Equal(2, files);
        Assert.Equal(23 + 6, bytes);
        Assert.Equal("x = 1\n", await File.ReadAllTextAsync(Path.Combine(dest, "engine-ml", "site-packages", "torch", "__init__.py")));
        Assert.Equal("fp", BundledEngineLocator.ReadString(Path.Combine(dest, "engine-ml", "ml-manifest.json"), "ml_fingerprint"));
        Assert.Equal(64, (await AiComponentArchive.Sha256Async(a)).Length);
    }

    [Theory]
    [InlineData("engine-ml/../evil.txt")]
    [InlineData("/engine-ml/evil.txt")]
    [InlineData("other/evil.txt")]
    [InlineData("engine-ml/site-packages/../../../evil.txt")]
    [InlineData("C:/engine-ml/evil.txt")]
    public async Task Rejects_paths_outside_the_component_folder(string bad)
    {
        var a = MakeArchive("bad.tar.br", (bad, "x", TarEntryType.RegularFile));
        await Assert.ThrowsAsync<InvalidDataException>(() => AiComponentArchive.ExtractAsync(a, Path.Combine(_root, "out"), 1_000_000));
        Assert.False(File.Exists(Path.Combine(_root, "evil.txt")));
    }

    [Fact]
    public async Task Rejects_links_oversized_and_empty_archives()
    {
        var link = MakeArchive("link.tar.br", ("engine-ml/site-packages/link", null, TarEntryType.SymbolicLink));
        await Assert.ThrowsAsync<InvalidDataException>(() => AiComponentArchive.ExtractAsync(link, Path.Combine(_root, "o1"), 1_000_000));

        var big = MakeArchive("big.tar.br", ("engine-ml/a.bin", new string('a', 100), TarEntryType.RegularFile));
        await Assert.ThrowsAsync<InvalidDataException>(() => AiComponentArchive.ExtractAsync(big, Path.Combine(_root, "o2"), 50));

        var empty = MakeArchive("empty.tar.br", ("engine-ml/", null, TarEntryType.Directory));
        await Assert.ThrowsAsync<InvalidDataException>(() => AiComponentArchive.ExtractAsync(empty, Path.Combine(_root, "o3"), 1_000));
    }

    [Fact]
    public void Build_info_points_at_the_release_asset_and_needs_a_hash_to_download()
    {
        var info = new AiComponentBuildInfo("0.1.7", "win-x64", new string('a', 64), 160L << 20, 830L << 20, "fp");
        Assert.True(info.CanDownload);
        Assert.Equal("https://github.com/saminarizal/citenalar/releases/download/v0.1.7/CiteNalar-ml-win-x64.tar.br", info.DownloadUri.ToString());
        Assert.True(info.RequiredFreeBytes > (990L << 20));
        Assert.False((info with { Sha256 = null }).CanDownload);
        Assert.Equal(0.5, new AiComponentProgress("download", 5, 10).Fraction);
        Assert.Equal("Memasang", new AiComponentProgress("extract", 0, 0).StageText);
    }
}
