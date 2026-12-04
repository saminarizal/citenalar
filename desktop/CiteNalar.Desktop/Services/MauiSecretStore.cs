using CiteNalar.Application.Engine;

namespace CiteNalar.Desktop.Services;

/// <summary>
/// Adapter ke MAUI SecureStorage: Windows (data terlindungi per pengguna) dan
/// Mac Catalyst (Keychain). Nilai secret tidak pernah dicatat ke log.
/// </summary>
public sealed class MauiSecretStore : ISecretStore
{
    private const string Prefix = "citenalar.";

    public Task<string?> GetAsync(string key) => SecureStorage.Default.GetAsync(Prefix + key);

    public Task SetAsync(string key, string value) => SecureStorage.Default.SetAsync(Prefix + key, value);

    public bool Remove(string key) => SecureStorage.Default.Remove(Prefix + key);
}
