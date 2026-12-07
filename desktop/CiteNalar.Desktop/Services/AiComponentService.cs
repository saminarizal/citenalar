using System.Reflection;
using CiteNalar.Application.Engine;
using CiteNalar.Infrastructure.Engine;

namespace CiteNalar.Desktop.Services;

/// <summary>
/// Komponen AI lokal (PyTorch + Transformers) yang diunduh saat dibutuhkan, sehingga installer standar kecil.
/// Unduhan hanya dari rilis GitHub CiteNalar untuk versi aplikasi ini dan hanya diterima bila SHA-256-nya sama
/// dengan yang ditanam saat build. Berkas juga bisa diimpor dari disk (mis. diunduh di komputer lain).
/// Hasilnya di &lt;data&gt;/runtime/engine-ml; engine memakainya setelah dimulai ulang. Berjalan di latar belakang:
/// halaman boleh ditinggalkan. Satu proses pada satu waktu.
/// </summary>
public sealed class AiComponentService(IEngineHost host, EngineMonitor monitor, NotificationCenter notifications)
{
    private static readonly HttpClient Http = CreateHttp();
    private CancellationTokenSource? _cts;

    public AiComponentBuildInfo Build { get; } = ReadBuildInfo();

    public AiComponentProgress? Progress { get; private set; }

    public bool Busy => Progress is not null;

    public string? LastError { get; private set; }

    public event Action? Changed;

    private static string RuntimeDir => Path.Combine(AppPaths.DataDirectory, "runtime");

    private static string TargetDir => Path.Combine(RuntimeDir, AiComponentArchive.TopFolder);

    /// <summary>Asal komponen AI saat ini (dibaca dari disk setiap kali, murah).</summary>
    public AiComponentSource Source()
    {
        var engineDir = EngineLaunchConfiguration.Resolve(AppPaths.DataDirectory)?.WorkingDirectory;
        if (engineDir is not null && Directory.Exists(Path.Combine(engineDir, "..", "engine-ml", "site-packages")))
        {
            return AiComponentSource.Bundled;
        }
        if (!Directory.Exists(Path.Combine(TargetDir, "site-packages")))
        {
            return AiComponentSource.None;
        }
        return engineDir is null || BundledEngineLocator.RuntimeMlMatches(engineDir, TargetDir)
            ? AiComponentSource.Downloaded
            : AiComponentSource.Outdated;
    }

    public long InstalledBytes() => Directory.Exists(TargetDir)
        ? new DirectoryInfo(TargetDir).EnumerateFiles("*", SearchOption.AllDirectories).Sum(f => f.Length)
        : 0;

    public void Cancel() => _cts?.Cancel();

    /// <summary>Unduh arsip dari rilis GitHub, periksa SHA-256, pasang, lalu mulai ulang engine.</summary>
    public Task DownloadAsync() => RunAsync(async ct =>
    {
        if (!Build.CanDownload)
        {
            throw new InvalidOperationException("Build ini tidak membawa sidik jari arsip komponen AI. Pakai installer offline atau Impor berkas.");
        }
        EnsureFreeSpace();
        var tmp = Path.Combine(RuntimeDir, "_download");
        Directory.CreateDirectory(tmp);
        var file = Path.Combine(tmp, Build.ArchiveName + ".partial");
        try
        {
            using var resp = await Http.GetAsync(Build.DownloadUri, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
            if (resp.StatusCode == System.Net.HttpStatusCode.NotFound)
            {
                throw new InvalidOperationException($"Komponen AI untuk CiteNalar {Build.Version} belum tersedia di halaman rilis. Pakai installer offline, atau unduh berkas {Build.ArchiveName} lalu pilih Impor berkas.");
            }
            resp.EnsureSuccessStatusCode();
            var total = resp.Content.Headers.ContentLength ?? Build.Bytes;
            Report("download", 0, total);
            await using (var src = await resp.Content.ReadAsStreamAsync(ct).ConfigureAwait(false))
            await using (var dst = new FileStream(file, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 16, useAsync: true))
            {
                var buf = new byte[1 << 16];
                long done = 0;
                var last = Environment.TickCount64;
                int n;
                while ((n = await src.ReadAsync(buf, ct).ConfigureAwait(false)) > 0)
                {
                    await dst.WriteAsync(buf.AsMemory(0, n), ct).ConfigureAwait(false);
                    done += n;
                    if (Environment.TickCount64 - last > 250) { Report("download", done, total); last = Environment.TickCount64; }
                }
            }
            Report("verify", 0, 1);
            var sha = await AiComponentArchive.Sha256Async(file, ct).ConfigureAwait(false);
            if (!string.Equals(sha, Build.Sha256, StringComparison.OrdinalIgnoreCase))
            {
                throw new InvalidDataException("Berkas yang diunduh tidak cocok dengan sidik jari build ini (SHA-256 berbeda), jadi tidak dipasang.");
            }
            await InstallAsync(file, ct).ConfigureAwait(false);
        }
        finally
        {
            TryDelete(tmp);
        }
        notifications.Add("Komponen AI lokal terpasang", "Verifikasi isi klaim (NLI) dan Buat paragraf kini bisa dipakai setelah model diunduh.", "settings/models", NotificationKind.Success);
    });

    /// <summary>Pasang dari berkas yang dipilih pengguna. Diterima bila SHA-256-nya sama dengan build ini, atau
    /// sidik jari paketnya cocok dengan engine (mis. arsip rilis lain dengan paket ML yang sama).</summary>
    public Task ImportAsync(string archivePath) => RunAsync(async ct =>
    {
        EnsureFreeSpace();
        Report("verify", 0, 1);
        var sha = await AiComponentArchive.Sha256Async(archivePath, ct).ConfigureAwait(false);
        var exact = Build.Sha256 is { } want && string.Equals(sha, want, StringComparison.OrdinalIgnoreCase);
        await InstallAsync(archivePath, ct, requireFingerprint: !exact).ConfigureAwait(false);
        notifications.Add("Komponen AI lokal terpasang", "Dipasang dari berkas yang Anda pilih.", "settings/models", NotificationKind.Success);
    });

    /// <summary>Hapus komponen AI yang diunduh (bukan yang ikut installer offline), lalu mulai ulang engine.</summary>
    public Task RemoveAsync() => RunAsync(async ct =>
    {
        Report("restart", 0, 1);
        await host.StopAsync(ct).ConfigureAwait(false);
        TryDelete(TargetDir);
        await monitor.RestartAsync().ConfigureAwait(false);
    });

    private async Task InstallAsync(string archive, CancellationToken ct, bool requireFingerprint = false)
    {
        var staging = Path.Combine(RuntimeDir, "_staging");
        TryDelete(staging);
        try
        {
            var limit = Build.UnpackedBytes > 0 ? (long)(Build.UnpackedBytes * 1.5) : 6L * 1024 * 1024 * 1024;
            var expected = Build.UnpackedBytes > 0 ? Build.UnpackedBytes : 0;
            Report("extract", 0, expected);
            await AiComponentArchive.ExtractAsync(archive, staging, limit,
                new Progress<long>(b => Report("extract", b, expected)), ct).ConfigureAwait(false);
            var mlDir = Path.Combine(staging, AiComponentArchive.TopFolder);
            if (!Directory.Exists(Path.Combine(mlDir, "site-packages")))
            {
                throw new InvalidDataException("Berkas ini bukan arsip komponen AI CiteNalar (site-packages tidak ada).");
            }
            var engineDir = EngineLaunchConfiguration.Resolve(AppPaths.DataDirectory)?.WorkingDirectory;
            if (requireFingerprint && (engineDir is null || BundledEngineLocator.ReadString(Path.Combine(engineDir, BundledEngineLocator.ManifestName), "ml_fingerprint") is null
                || !BundledEngineLocator.RuntimeMlMatches(engineDir, mlDir)))
            {
                throw new InvalidDataException("Komponen AI di berkas ini dibuat untuk versi CiteNalar lain dan tidak cocok dengan AI Engine Anda.");
            }
            // Engine dihentikan dulu: di Windows berkas komponen lama terkunci selama engine memakainya.
            Report("restart", 0, 1);
            await host.StopAsync(ct).ConfigureAwait(false);
            TryDelete(TargetDir);
            Directory.Move(mlDir, TargetDir);
            await monitor.RestartAsync().ConfigureAwait(false);
        }
        finally
        {
            TryDelete(staging);
        }
    }

    private async Task RunAsync(Func<CancellationToken, Task> work)
    {
        if (Busy) { throw new InvalidOperationException("Pemasangan komponen AI sedang berjalan."); }
        _cts = new CancellationTokenSource();
        LastError = null;
        Report("verify", 0, 1);
        try
        {
            await work(_cts.Token).ConfigureAwait(false);
        }
        catch (OperationCanceledException)
        {
            LastError = "Dibatalkan.";
        }
        catch (Exception ex)
        {
            LastError = ex is HttpRequestException ? $"Unduhan gagal: {ex.Message} Periksa koneksi internet lalu coba lagi." : ex.Message;
            notifications.Add("Komponen AI gagal dipasang", LastError, "settings/models", NotificationKind.Error);
        }
        finally
        {
            _cts.Dispose();
            _cts = null;
            Progress = null;
            Changed?.Invoke();
        }
    }

    private void EnsureFreeSpace()
    {
        Directory.CreateDirectory(RuntimeDir);
        var need = Build.RequiredFreeBytes;
        var free = new DriveInfo(Path.GetPathRoot(Path.GetFullPath(RuntimeDir))!).AvailableFreeSpace;
        if (need > 0 && free < need)
        {
            throw new IOException($"Ruang disk tidak cukup: perlu sekitar {AiComponentBuildInfo.Mb(need)}, tersedia {AiComponentBuildInfo.Mb(free)}.");
        }
    }

    private void Report(string stage, long done, long total)
    {
        Progress = new AiComponentProgress(stage, done, total);
        Changed?.Invoke();
    }

    private static void TryDelete(string path)
    {
        try
        {
            if (Directory.Exists(path)) { Directory.Delete(path, recursive: true); }
            else if (File.Exists(path)) { File.Delete(path); }
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private static HttpClient CreateHttp()
    {
        var h = new HttpClient { Timeout = Timeout.InfiniteTimeSpan };
        h.DefaultRequestHeaders.UserAgent.ParseAdd("CiteNalar-Desktop");
        return h;
    }

    private static AiComponentBuildInfo ReadBuildInfo()
    {
        var asm = Assembly.GetExecutingAssembly();
        var meta = asm.GetCustomAttributes<AssemblyMetadataAttribute>().ToDictionary(a => a.Key, a => a.Value);
        var version = (asm.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion ?? "0.0.0").Split('+')[0];
        static long L(string? s) => long.TryParse(s, out var v) ? v : 0;
        return new AiComponentBuildInfo(version, AiComponentBuildInfo.PlatformId,
            meta.GetValueOrDefault("CiteNalar.MlSha256") is { Length: > 0 } sha ? sha : null,
            L(meta.GetValueOrDefault("CiteNalar.MlBytes")), L(meta.GetValueOrDefault("CiteNalar.MlUnpackedBytes")),
            meta.GetValueOrDefault("CiteNalar.MlFingerprint") is { Length: > 0 } fp ? fp : null);
    }
}
