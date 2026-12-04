using CiteNalar.Application.Engine;

namespace CiteNalar.Desktop.Services;

/// <summary>
/// Phase 1 (pengembangan): engine dijalankan dari source dengan variabel lingkungan
///   CITENALAR_ENGINE_PYTHON = path python.exe di ai-engine/.venv
///   CITENALAR_ENGINE_DIR    = path folder ai-engine
/// Phase 7 menggantinya dengan runtime terbundel (ADR-0004). Bila tidak diset, UI
/// menampilkan status "belum dikonfigurasi" — tidak ada engine palsu.
/// </summary>
public static class EngineLaunchConfiguration
{
    public static EngineLaunchOptions? Resolve(string dataDir)
    {
        var python = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_PYTHON");
        var engineDir = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_DIR");
        if (string.IsNullOrWhiteSpace(python) || string.IsNullOrWhiteSpace(engineDir))
        {
            return null;
        }
        if (!File.Exists(python) || !Directory.Exists(engineDir))
        {
            return null;
        }
        return new EngineLaunchOptions(
            FileName: python,
            Arguments: ["-m", "app.main", "--log-level", "info"],
            WorkingDirectory: engineDir,
            DataDirectory: Path.Combine(dataDir, "engine"));
    }
}
