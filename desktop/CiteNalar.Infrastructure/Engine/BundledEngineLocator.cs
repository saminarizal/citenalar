using System.Text.Json;
using CiteNalar.Application.Engine;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>
/// Menemukan runtime AI Engine terbundel (ADR-0004) dari <c>engine-manifest.json</c> yang ditulis
/// scripts/engine/build_engine.py. Manifest adalah satu-satunya sumber cara menjalankan engine
/// (executable + argumen), sehingga Desktop tidak menebak struktur folder Python.
/// </summary>
public static class BundledEngineLocator
{
    public const string ManifestName = "engine-manifest.json";

    /// <param name="engineDataDirectory">Folder data engine (engine.db, dokumen, model).</param>
    /// <param name="searchRoots">Folder tempat mencari subfolder <c>engine/</c>, berurutan.</param>
    /// <param name="runtimeDirectory">Folder runtime milik pengguna (ML pack yang dipasang belakangan).</param>
    public static EngineLaunchOptions? Resolve(
        string engineDataDirectory,
        IEnumerable<string> searchRoots,
        string? runtimeDirectory = null,
        string logLevel = "info")
    {
        foreach (var root in searchRoots)
        {
            var engineDir = Path.GetFullPath(Path.Combine(root, "engine"));
            var manifestPath = Path.Combine(engineDir, ManifestName);
            if (!File.Exists(manifestPath))
            {
                continue;
            }
            var launch = ReadLaunch(manifestPath);
            if (launch is null)
            {
                continue;
            }
            var exe = Path.GetFullPath(Path.Combine(engineDir, launch.Value.Executable));
            if (!exe.StartsWith(engineDir + Path.DirectorySeparatorChar, StringComparison.Ordinal) || !File.Exists(exe))
            {
                continue; // manifest rusak atau menunjuk ke luar folder engine
            }
            var args = new List<string>(launch.Value.Arguments) { "--log-level", logLevel };
            var mlSite = FindMlSite(engineDir, runtimeDirectory);
            if (mlSite is not null)
            {
                args.Add("--ml-site");
                args.Add(mlSite);
            }
            return new EngineLaunchOptions(exe, args, engineDir, engineDataDirectory);
        }
        return null;
    }

    public const string MlManifestName = "ml-manifest.json";

    /// <summary>
    /// ML pack yang ikut terpasang bersama aplikasi (installer offline) diutamakan. Komponen AI yang diunduh ke
    /// &lt;data&gt;/runtime hanya dipakai bila sidik jarinya (platform, versi Python, daftar paket ML) sama dengan
    /// engine terbundel, supaya pembaruan aplikasi yang mengganti paket ML tidak memuat paket lama yang tak cocok.
    /// </summary>
    public static string? FindMlSite(string engineDir, string? runtimeDirectory)
    {
        var bundled = Path.GetFullPath(Path.Combine(engineDir, "..", "engine-ml", "site-packages"));
        if (Directory.Exists(bundled))
        {
            return bundled;
        }
        if (string.IsNullOrWhiteSpace(runtimeDirectory))
        {
            return null;
        }
        var site = Path.GetFullPath(Path.Combine(runtimeDirectory, "engine-ml", "site-packages"));
        if (!Directory.Exists(site))
        {
            return null;
        }
        return RuntimeMlMatches(engineDir, Path.Combine(runtimeDirectory, "engine-ml")) ? site : null;
    }

    /// <summary>
    /// True bila komponen AI di <paramref name="mlDir"/> cocok dengan engine. Engine lama tanpa sidik jari
    /// menerima komponen apa pun (perilaku sebelum 0.1.7).
    /// </summary>
    public static bool RuntimeMlMatches(string engineDir, string mlDir)
    {
        var expected = ReadString(Path.Combine(engineDir, ManifestName), "ml_fingerprint");
        if (expected is null)
        {
            return true;
        }
        return string.Equals(expected, ReadString(Path.Combine(mlDir, MlManifestName), "ml_fingerprint"), StringComparison.Ordinal);
    }

    /// <summary>Membaca satu properti string tingkat atas dari berkas JSON; null bila tidak ada atau rusak.</summary>
    public static string? ReadString(string jsonPath, string property)
    {
        try
        {
            if (!File.Exists(jsonPath))
            {
                return null;
            }
            var bytes = File.ReadAllBytes(jsonPath);
            var start = bytes.AsSpan().StartsWith((ReadOnlySpan<byte>)[0xEF, 0xBB, 0xBF]) ? 3 : 0;
            using var doc = JsonDocument.Parse(bytes.AsMemory(start));
            return doc.RootElement.ValueKind == JsonValueKind.Object
                   && doc.RootElement.TryGetProperty(property, out var v) && v.ValueKind == JsonValueKind.String
                ? v.GetString()
                : null;
        }
        catch (JsonException)
        {
            return null;
        }
        catch (IOException)
        {
            return null;
        }
    }

    private static (string Executable, IReadOnlyList<string> Arguments)? ReadLaunch(string manifestPath)
    {
        try
        {
            var bytes = File.ReadAllBytes(manifestPath);
            var start = bytes.AsSpan().StartsWith((ReadOnlySpan<byte>)[0xEF, 0xBB, 0xBF]) ? 3 : 0; // BOM UTF-8
            using var doc = JsonDocument.Parse(bytes.AsMemory(start));
            if (!doc.RootElement.TryGetProperty("launch", out var launch)
                || !launch.TryGetProperty("executable", out var exe)
                || exe.ValueKind != JsonValueKind.String
                || !launch.TryGetProperty("arguments", out var args)
                || args.ValueKind != JsonValueKind.Array)
            {
                return null;
            }
            var list = args.EnumerateArray().Where(a => a.ValueKind == JsonValueKind.String).Select(a => a.GetString()!).ToList();
            return list.Count == 0 ? null : (exe.GetString()!, list);
        }
        catch (JsonException)
        {
            return null;
        }
        catch (IOException)
        {
            return null;
        }
    }
}
