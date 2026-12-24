using CiteNalar.Application.Engine;

namespace CiteNalar.Application.Providers;

/// <summary>
/// Kredensial provider disimpan HANYA di OS secure storage (ISecretStore) dan diteruskan ke engine
/// (memori) setiap kali engine dijalankan. Tidak pernah ditulis ke app.db, file, atau log.
/// </summary>
public sealed class ProviderCredentialService(ISecretStore secrets, IProviderClient engine)
{
    public static readonly IReadOnlyList<string> KeyedProviders = ["openalex", "pubmed", "s2", "scopus", "gscholar_serpapi"];
    private const string ContactKey = "contact.email";

    private static string ApiKeyName(string providerId) => $"provider.{providerId}.api_key";
    private static string InstTokenName(string providerId) => $"provider.{providerId}.insttoken";

    public Task<string?> GetContactEmailAsync() => secrets.GetAsync(ContactKey);

    public async Task<bool> HasApiKeyAsync(string providerId) =>
        !string.IsNullOrEmpty(await secrets.GetAsync(ApiKeyName(providerId)).ConfigureAwait(false));

    public async Task SaveContactEmailAsync(string? email, CancellationToken ct = default)
    {
        var value = string.IsNullOrWhiteSpace(email) ? null : email.Trim();
        if (value is null)
        {
            secrets.Remove(ContactKey);
        }
        else
        {
            await secrets.SetAsync(ContactKey, value).ConfigureAwait(false);
        }
        await engine.SetContactEmailAsync(value, ct).ConfigureAwait(false);
    }

    /// <summary>Simpan key (null/kosong = hapus) lalu kirim ke engine.</summary>
    public async Task SaveAsync(string providerId, string? apiKey, string? insttoken, CancellationToken ct = default)
    {
        await StoreAsync(ApiKeyName(providerId), apiKey).ConfigureAwait(false);
        await StoreAsync(InstTokenName(providerId), insttoken).ConfigureAwait(false);
        await engine.SetCredentialsAsync(providerId, Clean(apiKey), Clean(insttoken), ct).ConfigureAwait(false);
    }

    /// <summary>Dorong semua kredensial tersimpan ke engine (dipanggil setelah engine start).</summary>
    public async Task PushAllAsync(CancellationToken ct = default)
    {
        await engine.SetContactEmailAsync(await secrets.GetAsync(ContactKey).ConfigureAwait(false), ct).ConfigureAwait(false);
        foreach (var id in KeyedProviders)
        {
            var key = await secrets.GetAsync(ApiKeyName(id)).ConfigureAwait(false);
            var inst = await secrets.GetAsync(InstTokenName(id)).ConfigureAwait(false);
            if (key is not null || inst is not null)
            {
                await engine.SetCredentialsAsync(id, key, inst, ct).ConfigureAwait(false);
            }
        }
    }

    private async Task StoreAsync(string name, string? value)
    {
        var v = Clean(value);
        if (v is null)
        {
            secrets.Remove(name);
        }
        else
        {
            await secrets.SetAsync(name, v).ConfigureAwait(false);
        }
    }

    private static string? Clean(string? value) => string.IsNullOrWhiteSpace(value) ? null : value.Trim();
}
