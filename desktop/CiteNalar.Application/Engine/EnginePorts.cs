using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Engine;

public enum EngineState
{
    NotConfigured,
    Stopped,
    Starting,
    Running,
    Failed,
}

/// <summary>Cara menjalankan proses AI Engine. Phase 1: dari variabel lingkungan; Phase 7: runtime terbundel.</summary>
public sealed record EngineLaunchOptions(string FileName, IReadOnlyList<string> Arguments, string WorkingDirectory, string DataDirectory)
{
    public TimeSpan HandshakeTimeout { get; init; } = TimeSpan.FromSeconds(60);
}

/// <summary>Port: siklus hidup proses engine lokal (ADR-0005).</summary>
public interface IEngineHost : IAsyncDisposable
{
    EngineState State { get; }
    string? LastError { get; }
    EngineHandshake? Connection { get; }
    event EventHandler? StateChanged;
    Task<EngineHandshake> StartAsync(CancellationToken cancellationToken = default);
    Task StopAsync(CancellationToken cancellationToken = default);
}

/// <summary>Port: panggilan API engine (docs/08).</summary>
public interface IEngineClient
{
    Task<EngineHealth> GetHealthAsync(CancellationToken cancellationToken = default);
    Task<EngineHardware> GetHardwareAsync(CancellationToken cancellationToken = default);
    Task<EngineProcessStats> GetProcessStatsAsync(CancellationToken cancellationToken = default);
}

/// <summary>Port: penyimpanan rahasia OS (Windows Credential Locker / macOS Keychain).</summary>
public interface ISecretStore
{
    Task<string?> GetAsync(string key);
    Task SetAsync(string key, string value);
    bool Remove(string key);
}
