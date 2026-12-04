using System.Text.Json;
using System.Text.Json.Serialization;

namespace CiteNalar.Shared.Engine;

/// <summary>
/// Baris pertama stdout engine (docs/08 §2):
/// <c>{"citenalar_engine":"ready","port":53127,"token":"…","version":"0.1.0","api":"v1"}</c>.
/// </summary>
public sealed record EngineHandshake(int Port, string Token, string Version, string Api)
{
    public const string SupportedApi = "v1";
    private const int MinTokenLength = 43; // 32 byte base64url

    public Uri BaseAddress => new($"http://127.0.0.1:{Port}/");

    public override string ToString() => $"EngineHandshake {{ Port = {Port}, Version = {Version}, Api = {Api}, Token = *** }}";

    /// <summary>Parse dan validasi handshake. Melempar <see cref="FormatException"/> bila tidak valid.</summary>
    public static EngineHandshake Parse(string? line)
    {
        if (string.IsNullOrWhiteSpace(line))
        {
            throw new FormatException("Engine produced no handshake line.");
        }

        Wire? wire;
        try
        {
            wire = JsonSerializer.Deserialize(line, HandshakeJsonContext.Default.Wire);
        }
        catch (JsonException ex)
        {
            throw new FormatException("Engine handshake is not valid JSON.", ex);
        }

        if (wire is null || wire.Status != "ready")
        {
            throw new FormatException("Engine handshake does not signal 'ready'.");
        }
        if (wire.Port is < 1024 or > 65535)
        {
            throw new FormatException("Engine handshake port out of range.");
        }
        if (string.IsNullOrEmpty(wire.Token) || wire.Token.Length < MinTokenLength)
        {
            throw new FormatException("Engine handshake token missing or too short.");
        }
        if (wire.Api != SupportedApi)
        {
            throw new FormatException($"Unsupported engine API '{wire.Api}', expected '{SupportedApi}'.");
        }
        return new EngineHandshake(wire.Port, wire.Token, wire.Version ?? "unknown", wire.Api);
    }

    internal sealed record Wire(
        [property: JsonPropertyName("citenalar_engine")] string? Status,
        [property: JsonPropertyName("port")] int Port,
        [property: JsonPropertyName("token")] string? Token,
        [property: JsonPropertyName("version")] string? Version,
        [property: JsonPropertyName("api")] string? Api);
}
