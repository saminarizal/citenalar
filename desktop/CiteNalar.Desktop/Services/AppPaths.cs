namespace CiteNalar.Desktop.Services;

/// <summary>Lokasi data lokal (docs/04 §8). Tidak ada data yang ditulis ke folder instalasi.</summary>
public static class AppPaths
{
    public static string DataDirectory => Path.Combine(FileSystem.AppDataDirectory, "CiteNalar");

    public static string EngineDataDirectory => Path.Combine(DataDirectory, "engine");

    public static string ExportsDirectory => Path.Combine(DataDirectory, "exports");
}
