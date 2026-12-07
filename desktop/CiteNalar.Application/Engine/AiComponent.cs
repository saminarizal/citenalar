namespace CiteNalar.Application.Engine;

/// <summary>Asal komponen AI lokal (PyTorch, Transformers, sentence-transformers) yang dipakai engine.</summary>
public enum AiComponentSource
{
    /// <summary>Belum ada: installer kecil, belum diunduh.</summary>
    None,

    /// <summary>Ikut terpasang dari installer offline.</summary>
    Bundled,

    /// <summary>Diunduh atau diimpor pengguna ke folder data.</summary>
    Downloaded,

    /// <summary>Ada di folder data tetapi untuk paket ML versi lain; engine tidak memakainya.</summary>
    Outdated,
}

/// <summary>
/// Arsip komponen AI yang cocok dengan build aplikasi ini. Nilainya ditanam saat build (AssemblyMetadata dari
/// properti MSBuild CiteNalarMl*), jadi hanya arsip dari build yang sama yang diterima saat diunduh.
/// </summary>
public sealed record AiComponentBuildInfo(string Version, string Platform, string? Sha256, long Bytes, long UnpackedBytes, string? Fingerprint)
{
    public const string Repository = "saminarizal/citenalar";

    public string ArchiveName => $"CiteNalar-ml-{Platform}.tar.br";

    /// <summary>Unduhan tersedia bila build ini membawa SHA-256 arsipnya.</summary>
    public bool CanDownload => Sha256 is { Length: 64 } && Bytes > 0;

    public Uri DownloadUri => new($"https://github.com/{Repository}/releases/download/v{Version}/{ArchiveName}");

    public static string PlatformId => OperatingSystem.IsWindows() ? "win-x64" : OperatingSystem.IsMacCatalyst() || OperatingSystem.IsMacOS() ? "macos-arm64" : "unknown";

    /// <summary>Ruang kosong yang dibutuhkan: arsip + hasil bongkar + 10% cadangan.</summary>
    public long RequiredFreeBytes => (long)((Bytes + Math.Max(UnpackedBytes, Bytes * 5)) * 1.1);

    public static string Mb(long bytes) => (bytes / 1024.0 / 1024.0).ToString("N0", System.Globalization.CultureInfo.CurrentCulture) + " MB";
}

/// <summary>Kemajuan pemasangan komponen AI.</summary>
public sealed record AiComponentProgress(string Stage, long Done, long Total)
{
    public double Fraction => Total > 0 ? Math.Clamp((double)Done / Total, 0, 1) : 0;

    public string StageText => Stage switch
    {
        "download" => "Mengunduh",
        "verify" => "Memeriksa keaslian berkas",
        "extract" => "Memasang",
        "restart" => "Memulai ulang AI Engine",
        _ => Stage,
    };
}
