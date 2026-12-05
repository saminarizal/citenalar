using CiteNalar.Application.Engine;
using CiteNalar.Infrastructure.Engine;

namespace CiteNalar.Desktop.Services;

/// <summary>
/// Cara menjalankan AI Engine, berurutan:
/// 1. Pengembangan: variabel lingkungan
///      CITENALAR_ENGINE_PYTHON = path python di ai-engine/.venv
///      CITENALAR_ENGINE_DIR    = path folder ai-engine
/// 2. Rilis (Phase 7, ADR-0004): runtime terbundel <c>engine/</c> di samping aplikasi
///    (Windows: folder instalasi; Mac Catalyst: Contents/Resources), dibaca dari engine-manifest.json.
///    ML pack opsional di <c>engine-ml/site-packages</c> (ikut terpasang) atau &lt;data&gt;/runtime.
/// Bila tidak ada keduanya, UI menampilkan status "belum dikonfigurasi" — tidak ada engine palsu.
/// </summary>
public static class EngineLaunchConfiguration
{
    public static EngineLaunchOptions? Resolve(string dataDir)
    {
        var engineData = Path.Combine(dataDir, "engine");
        var python = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_PYTHON");
        var engineDir = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_DIR");
        if (!string.IsNullOrWhiteSpace(python) && !string.IsNullOrWhiteSpace(engineDir)
            && File.Exists(python) && Directory.Exists(engineDir))
        {
            return new EngineLaunchOptions(
                FileName: python,
                Arguments: ["-m", "app.main", "--log-level", "info"],
                WorkingDirectory: engineDir,
                DataDirectory: engineData);
        }
        var baseDir = AppContext.BaseDirectory;
        return BundledEngineLocator.Resolve(
            engineData,
            [baseDir, Path.Combine(baseDir, "..", "Resources")],
            Path.Combine(dataDir, "runtime"));
    }
}
