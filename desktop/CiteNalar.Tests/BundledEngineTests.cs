using System.Text;
using CiteNalar.Infrastructure.Engine;

namespace CiteNalar.Tests;

public sealed class BundledEngineTests : IDisposable
{
    private readonly string _root = Path.Combine(Path.GetTempPath(), "citenalar-bundle-" + Guid.NewGuid().ToString("N"));

    public void Dispose()
    {
        if (Directory.Exists(_root)) { Directory.Delete(_root, true); }
    }

    private string MakeEngine(string root, string manifest, string exeRel = "python/bin/python3")
    {
        var engine = Path.Combine(root, "engine");
        Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(engine, exeRel))!);
        File.WriteAllText(Path.Combine(engine, exeRel), "");
        File.WriteAllText(Path.Combine(engine, BundledEngineLocator.ManifestName), manifest, Encoding.UTF8);
        return engine;
    }

    private const string Manifest =
        """{"launch":{"executable":"python/bin/python3","arguments":["-E","-s","-m","app.main"]}}""";

    [Fact]
    public void Resolves_from_manifest_in_first_matching_root_with_ml_pack()
    {
        var a = Path.Combine(_root, "a");
        var b = Path.Combine(_root, "b");
        Directory.CreateDirectory(a);
        var engine = MakeEngine(b, Manifest);
        Directory.CreateDirectory(Path.Combine(b, "engine-ml", "site-packages"));

        var opt = BundledEngineLocator.Resolve("/data/engine", [a, b], null, "warning");

        Assert.NotNull(opt);
        Assert.Equal(Path.Combine(engine, "python", "bin", "python3"), opt.FileName);
        Assert.Equal(engine, opt.WorkingDirectory);
        Assert.Equal("/data/engine", opt.DataDirectory);
        Assert.Equal(["-E", "-s", "-m", "app.main", "--log-level", "warning", "--ml-site",
            Path.GetFullPath(Path.Combine(b, "engine-ml", "site-packages"))], opt.Arguments);
    }

    [Fact]
    public void Uses_user_runtime_ml_pack_when_not_bundled_and_omits_when_absent()
    {
        MakeEngine(_root, Manifest);
        var noMl = BundledEngineLocator.Resolve("/d", [_root]);
        Assert.DoesNotContain("--ml-site", noMl!.Arguments);

        var runtime = Path.Combine(_root, "rt");
        Directory.CreateDirectory(Path.Combine(runtime, "engine-ml", "site-packages"));
        var withMl = BundledEngineLocator.Resolve("/d", [_root], runtime);
        Assert.Contains("--ml-site", withMl!.Arguments);
    }

    [Theory]
    [InlineData("""{"launch":{"executable":"../../outside","arguments":["-m","app.main"]}}""")]
    [InlineData("""{"launch":{"executable":"python/bin/missing","arguments":["-m","app.main"]}}""")]
    [InlineData("""{"launch":{"executable":"python/bin/python3","arguments":[]}}""")]
    [InlineData("""{"other":1}""")]
    [InlineData("not json")]
    public void Rejects_broken_or_escaping_manifests(string manifest)
    {
        MakeEngine(_root, manifest);
        File.WriteAllText(Path.Combine(_root, "outside"), "");
        Assert.Null(BundledEngineLocator.Resolve("/d", [_root]));
    }

    /// <summary>Runtime terbundel nyata (dibangun scripts/engine/build_engine.py) dijalankan lewat jalur Desktop.</summary>
    [SkippableFact]
    public async Task Real_bundle_starts_and_answers_health()
    {
        var bundleRoot = Environment.GetEnvironmentVariable("CITENALAR_BUNDLE_ROOT");
        Skip.If(string.IsNullOrWhiteSpace(bundleRoot), "CITENALAR_BUNDLE_ROOT not set (packaging CI only)");
        var data = Path.Combine(_root, "data");
        var opt = BundledEngineLocator.Resolve(data, [bundleRoot!], null, "warning");
        Assert.NotNull(opt);
        await using var host = new EngineProcessManager(() => opt);
        using var client = new EngineHttpClient(host);
        await host.StartAsync();
        var health = await client.GetHealthAsync();
        Assert.Equal("ok", health.Status);
        var expectMl = Environment.GetEnvironmentVariable("CITENALAR_BUNDLE_EXPECT_ML") == "1";
        Assert.Equal(expectMl, opt.Arguments.Contains("--ml-site"));
        await host.StopAsync();
    }

    private const string ManifestWithFingerprint =
        """{"ml_fingerprint":"fp-1","launch":{"executable":"python/bin/python3","arguments":["-E","-s","-m","app.main"]}}""";

    private string MakeRuntimeMl(string runtime, string? fingerprint)
    {
        var ml = Path.Combine(runtime, "engine-ml");
        Directory.CreateDirectory(Path.Combine(ml, "site-packages"));
        if (fingerprint is not null)
        {
            File.WriteAllText(Path.Combine(ml, BundledEngineLocator.MlManifestName), $$"""{"ml_fingerprint":"{{fingerprint}}"}""");
        }
        return Path.Combine(ml, "site-packages");
    }

    [Fact]
    public void Downloaded_ai_component_is_used_only_when_its_fingerprint_matches_the_engine()
    {
        var app = Path.Combine(_root, "app");
        var engine = MakeEngine(app, ManifestWithFingerprint);
        var runtime = Path.Combine(_root, "runtime");

        var site = MakeRuntimeMl(runtime, "fp-1");
        Assert.Equal(Path.GetFullPath(site), BundledEngineLocator.FindMlSite(engine, runtime));

        MakeRuntimeMl(runtime, "fp-OLD");
        Assert.Null(BundledEngineLocator.FindMlSite(engine, runtime));

        File.Delete(Path.Combine(runtime, "engine-ml", BundledEngineLocator.MlManifestName));
        Assert.Null(BundledEngineLocator.FindMlSite(engine, runtime));
    }

    [Fact]
    public void Bundled_ai_component_wins_and_old_engines_accept_any_downloaded_component()
    {
        var app = Path.Combine(_root, "app2");
        var engine = MakeEngine(app, Manifest); // tanpa ml_fingerprint (sebelum 0.1.7)
        var runtime = Path.Combine(_root, "runtime2");
        var site = MakeRuntimeMl(runtime, "apa saja");
        Assert.Equal(Path.GetFullPath(site), BundledEngineLocator.FindMlSite(engine, runtime));

        var bundled = Path.Combine(app, "engine-ml", "site-packages");
        Directory.CreateDirectory(bundled);
        Assert.Equal(Path.GetFullPath(bundled), BundledEngineLocator.FindMlSite(engine, runtime));
    }
}
