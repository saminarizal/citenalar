using CiteNalar.Application.Engine;
using CiteNalar.Infrastructure.Engine;

namespace CiteNalar.Tests;

/// <summary>
/// Integrasi lintas bahasa (CN-003): .NET menjalankan engine Python sungguhan.
/// Dijalankan bila CITENALAR_ENGINE_PYTHON dan CITENALAR_ENGINE_DIR di-set (CI & spike T470);
/// selain itu di-skip — tidak pernah dianggap lulus dengan mock.
/// </summary>
public class EngineProcessIntegrationTests
{
    private static EngineLaunchOptions? OptionsFromEnvironment()
    {
        var python = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_PYTHON");
        var dir = Environment.GetEnvironmentVariable("CITENALAR_ENGINE_DIR");
        if (string.IsNullOrWhiteSpace(python) || string.IsNullOrWhiteSpace(dir))
        {
            return null;
        }
        var data = Path.Combine(Path.GetTempPath(), "citenalar-it-" + Guid.NewGuid().ToString("N"));
        return new EngineLaunchOptions(python, ["-m", "app.main", "--log-level", "warning"], dir, data);
    }

    [SkippableFact]
    public async Task Start_handshake_health_and_stop()
    {
        var options = OptionsFromEnvironment();
        Skip.If(options is null, "CITENALAR_ENGINE_PYTHON / CITENALAR_ENGINE_DIR not set");

        await using var host = new EngineProcessManager(() => options);
        using var client = new EngineHttpClient(host);

        var hs = await host.StartAsync();
        Assert.Equal(EngineState.Running, host.State);
        Assert.Equal("v1", hs.Api);

        var health = await client.GetHealthAsync();
        Assert.Equal("ok", health.Status);

        var hw = await client.GetHardwareAsync();
        Assert.True(hw.RamTotalMb > 0);

        var ps = await client.GetProcessStatsAsync();
        Assert.True(ps.RssMb > 0);
        Assert.True(ps.Threads >= 1);

        await host.StopAsync();
        Assert.Equal(EngineState.Stopped, host.State);
        Assert.Null(host.Connection);
    }

    [SkippableFact]
    public async Task Request_without_token_is_rejected()
    {
        var options = OptionsFromEnvironment();
        Skip.If(options is null, "CITENALAR_ENGINE_PYTHON / CITENALAR_ENGINE_DIR not set");

        await using var host = new EngineProcessManager(() => options);
        var hs = await host.StartAsync();
        using var anon = new HttpClient { BaseAddress = hs.BaseAddress };
        using var resp = await anon.GetAsync(new Uri("v1/health", UriKind.Relative));
        Assert.Equal(System.Net.HttpStatusCode.Unauthorized, resp.StatusCode);
    }

    [Fact]
    public async Task Unconfigured_engine_reports_not_configured()
    {
        await using var host = new EngineProcessManager(() => null);
        Assert.Equal(EngineState.NotConfigured, host.State);
        await Assert.ThrowsAsync<InvalidOperationException>(() => host.StartAsync());
    }
}
