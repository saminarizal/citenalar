using CiteNalar.Application.Engine;
using CiteNalar.Infrastructure.Engine;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

/// <summary>.NET ↔ engine nyata untuk unified search, tanpa jaringan eksternal (sumber yang dilewati saja).</summary>
public class SearchIntegrationTests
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

    [SkippableFact]
    public async Task Translate_search_job_results_bibliometrics_and_cache_contracts()
    {
        var options = Options();
        Skip.If(options is null, "CITENALAR_ENGINE_PYTHON / CITENALAR_ENGINE_DIR not set");

        await using var host = new EngineProcessManager(() => options);
        using var client = new EngineSearchClient(host);
        await host.StartAsync();

        var query = new SearchQueryDto { Keywords = "(llm OR gpt) \"citation error\"", Exclude = ["survey"], YearFrom = 2020 };
        var preview = await client.TranslateAsync(new TranslateRequestDto(query, ["pubmed", "crossref", "s2"]));
        Assert.Equal("(llm OR gpt) AND \"citation error\" AND NOT survey", preview.QueryCanonical);
        var pubmed = preview.Translations.Single(t => t.Provider == "pubmed");
        Assert.True(pubmed.Supported);
        Assert.Equal("(llm OR gpt) AND \"citation error\" AND 2020:3000[dp] NOT survey",
            pubmed.Native!.Value.GetProperty("term").GetString());
        Assert.NotEmpty(preview.Translations.Single(t => t.Provider == "crossref").Warnings);

        // Query sintaks salah → 400 VALIDATION_ERROR, bukan hasil kosong
        var bad = await Assert.ThrowsAsync<EngineApiException>(() =>
            client.StartAsync(new SearchRequestDto { Query = new SearchQueryDto { Keywords = "\"open" }, Providers = ["crossref"] }));
        Assert.Equal("VALIDATION_ERROR", bad.Code);

        // Google Scholar tidak dicari otomatis; S2 tanpa kata kunci tidak dapat menjalankan query ISSN → keduanya dilewati
        var job = await client.StartAsync(new SearchRequestDto
        {
            Query = new SearchQueryDto { Issn = "0028-0836" },
            Providers = ["gscholar", "s2"],
        });
        for (var i = 0; i < 100 && job.IsRunning; i++)
        {
            await Task.Delay(50);
            job = await client.GetStatusAsync(job.JobId);
        }
        Assert.Equal("completed", job.State);
        Assert.All(job.Providers, p => Assert.Equal(RunStates.Skipped, p.State));
        Assert.False(job.Partial);
        Assert.NotNull(job.Dedup);

        var page = await client.GetResultsAsync(job.JobId, 0, 10);
        Assert.Equal(0, page.Total);
        var biblio = await client.BibliometricsAsync(new BiblioRequestDto("openalex", job.JobId, 2026));
        Assert.Equal(0, biblio.TotalPublications);
        Assert.Contains("openalex", biblio.ScopeNote, StringComparison.Ordinal);

        var cache = await client.GetCacheStatsAsync();
        Assert.True(cache.Enabled);
        await client.ClearCacheAsync();

        var missing = await Assert.ThrowsAsync<EngineApiException>(() => client.GetStatusAsync("nope"));
        Assert.Equal(404, missing.StatusCode);
        await host.StopAsync();
    }
}
