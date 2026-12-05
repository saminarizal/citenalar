using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

/// <summary>GET /v1/health</summary>
public sealed record EngineHealth(
    [property: JsonPropertyName("status")] string Status,
    [property: JsonPropertyName("version")] string Version,
    [property: JsonPropertyName("api")] string Api,
    [property: JsonPropertyName("uptime_s")] double UptimeSeconds,
    [property: JsonPropertyName("models_loaded")] IReadOnlyList<string> ModelsLoaded,
    [property: JsonPropertyName("python")] string Python);

/// <summary>GET /v1/system/hardware</summary>
public sealed record EngineHardware(
    [property: JsonPropertyName("os")] string Os,
    [property: JsonPropertyName("os_version")] string OsVersion,
    [property: JsonPropertyName("machine")] string Machine,
    [property: JsonPropertyName("cpu_logical")] int? CpuLogical,
    [property: JsonPropertyName("cpu_physical")] int? CpuPhysical,
    [property: JsonPropertyName("ram_total_mb")] long RamTotalMb,
    [property: JsonPropertyName("disk_free_mb")] long DiskFreeMb,
    [property: JsonPropertyName("cuda_available")] bool? CudaAvailable,
    [property: JsonPropertyName("mps_available")] bool? MpsAvailable,
    [property: JsonPropertyName("torch_installed")] bool TorchInstalled);

/// <summary>GET /v1/system/process — sumber daya proses engine saja. CpuPercent null pada panggilan pertama.</summary>
public sealed record EngineProcessStats(
    [property: JsonPropertyName("pid")] int Pid,
    [property: JsonPropertyName("rss_mb")] double RssMb,
    [property: JsonPropertyName("cpu_percent")] double? CpuPercent,
    [property: JsonPropertyName("cpu_count")] int? CpuCount,
    [property: JsonPropertyName("threads")] int Threads,
    [property: JsonPropertyName("uptime_s")] double UptimeSeconds);

/// <summary>Envelope error engine (docs/08 §1).</summary>
public sealed record EngineErrorEnvelope([property: JsonPropertyName("error")] EngineError Error);

public sealed record EngineError(
    [property: JsonPropertyName("code")] string Code,
    [property: JsonPropertyName("message")] string Message,
    [property: JsonPropertyName("request_id")] string? RequestId);

[JsonSerializable(typeof(EngineHealth))]
[JsonSerializable(typeof(EngineHardware))]
[JsonSerializable(typeof(EngineProcessStats))]
[JsonSerializable(typeof(EngineErrorEnvelope))]
public sealed partial class EngineJsonContext : JsonSerializerContext
{
}

[JsonSerializable(typeof(EngineHandshake.Wire))]
internal sealed partial class HandshakeJsonContext : JsonSerializerContext
{
}
