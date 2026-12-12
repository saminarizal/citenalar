using System.Text;
using CiteNalar.Application.Engine;
using CiteNalar.Application.Verification;
using CiteNalar.Infrastructure.Engine;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

/// <summary>.NET ↔ engine nyata: parse (path di data dir) → klaim → job verifikasi → laporan. Tanpa jaringan.</summary>
public class VerificationIntegrationTests
{
    [SkippableFact]
    public async Task Parse_verify_job_results_and_report()
    {
        var python = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_PYTHON");
        var dir = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_DIR");
        Skip.If(string.IsNullOrWhiteSpace(python) || string.IsNullOrWhiteSpace(dir), "CITENALAR_ENGINE_PYTHON / CITENALAR_ENGINE_DIR not set");
        var dataDir = Path.Combine(Path.GetTempPath(), "citenalar-it-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(Path.Combine(dataDir, "documents"));
        await File.WriteAllTextAsync(Path.Combine(dataDir, "documents", "p.md"),
            "# Intro\n\nDeep learning changed vision [1]. Later work agreed [1], [2].\n\n# References\n\n" +
            "[1] Y. LeCun, Y. Bengio, and G. Hinton, \"Deep learning,\" Nature, vol. 521, 2015, doi: 10.1038/nature14539.\n" +
            "[2] A. Smith, \"Training things well,\" Venue, 2020.\n", Encoding.UTF8);
        var options = new EngineLaunchOptions(python!, ["-m", "app.main", "--log-level", "warning"], dir!, dataDir);

        await using var host = new EngineProcessManager(() => options);
        using var client = new EngineVerificationClient(host);
        await host.StartAsync();

        var parsed = await client.ParseAsync(new ParseRequestDto("documents/p.md", null, null));
        Assert.Equal("numeric", parsed.Extraction.Style);
        Assert.Equal(2, parsed.Extraction.References.Count);
        Assert.Equal("10.1038/nature14539", parsed.Extraction.References[0].Doi);

        var outside = await Assert.ThrowsAsync<EngineApiException>(() => client.ParseAsync(new ParseRequestDto("../escape.md", null, null)));
        Assert.Equal("VALIDATION_ERROR", outside.Code);

        var rows = VerificationService.CreateRows(parsed.Extraction);
        var claims = VerificationService.BuildClaims(rows, parsed.Extraction.References.ToDictionary(r => r.Id));
        Assert.Equal(3, claims.Count);

        // M7 tanpa model → 409 sebelum job dimulai (bukan gagal di tengah)
        var noModels = await Assert.ThrowsAsync<EngineApiException>(() =>
            client.StartAsync(new VerifyRequestDto(claims, new PipelineConfigDto { Method = "M7" }, "p.md")));
        Assert.Equal("MODEL_NOT_INSTALLED", noModels.Code);

        // Google Scholar tidak dicari otomatis → tidak ada sumber yang menjawab → abstain (unverified), offline
        var status = await client.StartAsync(new VerifyRequestDto(claims, new PipelineConfigDto { Method = "M1", Providers = ["gscholar"] }, "p.md"));
        for (var i = 0; i < 200 && status.IsRunning; i++)
        {
            await Task.Delay(50);
            status = await client.GetStatusAsync(status.JobId);
        }
        Assert.Equal("completed", status.State);
        Assert.Equal(3, status.Done);
        Assert.Equal(2, status.ReferencesTotal);
        Assert.Equal(3, status.Counts["unverified"]);

        var page = await client.GetResultsAsync(status.JobId, 0, 10);
        Assert.Equal(claims.Select(c => c.CitationId), page.Items.Select(i => i.CitationId));
        var first = page.Items[0].Result!;
        Assert.Equal("unknown", first.Metadata.Existence);
        Assert.Contains("R1:no_provider_coverage", first.Decision.RulesFired);
        Assert.False(first.Decision.Calibrated);

        var html = Encoding.UTF8.GetString(await client.GetReportAsync(status.JobId, "html", "id"));
        Assert.Contains("Tidak terverifikasi", html, StringComparison.Ordinal);
        var csv = Encoding.UTF8.GetString(await client.GetReportAsync(status.JobId, "csv", "id"));
        Assert.Contains("final_status", csv, StringComparison.Ordinal);

        var models = await client.GetModelsAsync();
        Assert.Equal(6, models.Models.Count);
        Assert.Equal(2, models.Models.Count(m => m.Spec.Default));
        Assert.All(models.Models, m => Assert.False(string.IsNullOrEmpty(m.Spec.Revision)));
        Assert.NotNull(models.Active);
        Assert.Equal("minilm-l6-v2", models.Active!.Embedding);
        Assert.Equal("deberta-v3-base-nli", models.Active.Nli);
        Assert.False(models.ActiveReady);
        Assert.NotNull(models.Memory);
        Assert.True(models.Memory!.TotalMb > 0);
        await host.StopAsync();
    }
}
