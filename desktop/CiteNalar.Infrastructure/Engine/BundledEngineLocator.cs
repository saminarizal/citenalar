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

    /// <summary>ML pack yang ikut terpasang bersama aplikasi diutamakan, lalu yang dipasang pengguna.</summary>
    public static string? FindMlSite(string engineDir, string? runtimeDirectory)
    {
        var candidates = new List<string> { Path.Combine(engineDir, "..", "engine-ml", "site-packages") };
        if (!string.IsNullOrWhiteSpace(runtimeDirectory))
        {
            candidates.Add(Path.Combine(runtimeDirectory, "engine-ml", "site-packages"));
        }
        return candidates.Select(Path.GetFullPath).FirstOrDefault(Directory.Exists);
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
