using CiteNalar.Application.Engine;
using CiteNalar.Application.Providers;
using CiteNalar.Infrastructure.Engine;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

/// <summary>.NET ↔ engine nyata: endpoint provider (tanpa jaringan eksternal).</summary>
public class ProviderIntegrationTests
{
    private static EngineLaunchOptions? Options()
    {
        var python = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_PYTHON");
        var dir = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_DIR");
        if (string.IsNullOrWhiteSpace(python) || string.IsNullOrWhiteSpace(dir))
        {
            return null;
        }
        return new EngineLaunchOptions(python, ["-m", "app.main", "--log-level", "warning"], dir,
            Path.Combine(Path.GetTempPath(), "citenalar-it-" + Guid.NewGuid().ToString("N")));
    }

    private sealed class MemorySecrets : ISecretStore
    {
        public Dictionary<string, string> Items { get; } = new();
        public Task<string?> GetAsync(string key) => Task.FromResult(Items.TryGetValue(key, out var v) ? v : null);
        public Task SetAsync(string key, string value) { Items[key] = value; return Task.CompletedTask; }
        public bool Remove(string key) => Items.Remove(key);
    }

    [SkippableFact]
    public async Task Providers_listing_credentials_and_import()
    {
        var options = Options();
        Skip.If(options is null, "CITENALAR_ENGINE_PYTHON / CITENALAR_ENGINE_DIR not set");

        await using var host = new EngineProcessManager(() => options);
        using var client = new EngineProviderClient(host);
        await host.StartAsync();

        var providers = await client.GetProvidersAsync();
        Assert.Equal(8, providers.Count);
        var openalex = providers.Single(p => p.Id == "openalex");
        Assert.Equal("not_configured", openalex.Status);
        Assert.Equal("A", openalex.ReferenceCategory);
        // Google Scholar via SerpApi: opsional, butuh kunci pengguna, tampil sebagai sumber API.
        var serp = providers.Single(p => p.Id == "gscholar_serpapi");
        Assert.Equal("not_configured", serp.Status);
        Assert.Equal("api", serp.AccessMode);
        Assert.Contains("gscholar_serpapi", ProviderCredentialService.KeyedProviders);
        Assert.Equal("manual_import_only", providers.Single(p => p.Id == "gscholar").Status);

        // Kredensial: disimpan di secret store, diteruskan ke engine, tidak pernah dikembalikan
        var secrets = new MemorySecrets();
        var service = new ProviderCredentialService(secrets, client);
        await service.SaveAsync("openalex", "TEST-KEY-NOT-REAL", null);
        Assert.Equal("TEST-KEY-NOT-REAL", secrets.Items["provider.openalex.api_key"]);
        var after = (await client.GetProvidersAsync()).Single(p => p.Id == "openalex");
        Assert.True(after.HasApiKey);
        Assert.Equal("available", after.Status);

        // Engine baru (restart) → PushAllAsync memulihkan kredensial dari secret store
        await host.StopAsync();
        await host.StartAsync();
        Assert.False((await client.GetProvidersAsync()).Single(p => p.Id == "openalex").HasApiKey);
        await service.PushAllAsync();
        Assert.True((await client.GetProvidersAsync()).Single(p => p.Id == "openalex").HasApiKey);

        // Import RIS
        var result = await client.ImportAsync(new ImportRequest("ris", "gscholar",
            "TY  - JOUR\nTI  - Deep learning\nAU  - LeCun, Yann\nPY  - 2015\nDO  - 10.1038/nature14539\nER  -\n", "x.ris"));
        var rec = Assert.Single(result.Records);
        Assert.Equal("10.1038/nature14539", rec.Identifiers.Doi);
        Assert.Equal("import:gscholar", rec.Provider);

        // Google Scholar: tidak ada pencarian otomatis
        var ex = await Assert.ThrowsAsync<EngineApiException>(() =>
            client.SearchAsync("gscholar", new SearchQueryDto { Keywords = "x" }));
        Assert.Equal("QUERY_UNSUPPORTED", ex.Code);

        // OpenAlex tanpa key valid di engine baru → error terstruktur, bukan hasil kosong
        await host.StopAsync();
        await host.StartAsync();
        var ex2 = await Assert.ThrowsAsync<EngineApiException>(() =>
            client.SearchAsync("openalex", new SearchQueryDto { Keywords = "x" }));
        Assert.Equal("not_configured", ex2.ProviderStatus);
    }
}
