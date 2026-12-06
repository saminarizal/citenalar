using CiteNalar.Application.Recommendation;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

/// <summary>Keadaan rekomendasi yang hidup di latar belakang dan dipulihkan saat halaman dibuka lagi.</summary>
public sealed class RecommendRunTests
{
    private static UnifiedRecordDto Rec(string id) =>
        new(id, $"Judul {id}", [], 2020, "Venue", null, [], "journal-article", null, null, false,
            new IdentifiersDto($"10.5555/{id}", null, null, null, null, null, null), [], null, null, null, ["openalex"], [],
            new Dictionary<string, string>(), null, "single_source", [], [], [], null);

    private static RecommendCandidateDto Cand(string id) =>
        new(Rec(id), 1, "supported", true, 0.9, 0.01, 0.09, 0.5, null, [], []);

    private static RecommendResultDto Result(params string[] ids) =>
        new("klaim", "kueri", true, ["openalex"], ids.Length, ids.Length, 0, "ready", null, new Dictionary<string, string>(),
            ids.Select(Cand).ToList(), [], [], new Dictionary<string, int>());

    private static RecommendJobStatusDto Status(string stage, int assessed, int toAssess, RecommendResultDto? r = null, string state = "running") =>
        new("job1", state, stage, assessed, toAssess, "2026-12-06T00:00:00Z", null, r);

    private static RecommendRun NewRun() =>
        new(new RecommendRequestDto("klaim", null, ["openalex"], null, null),
            new RecommendForm("type", "", null, "klaim", null, ["openalex"], null, null, true, false));

    [Fact]
    public void Apply_tracks_progress_and_keeps_the_selected_candidate_across_partial_results()
    {
        var run = NewRun();
        run.Apply(Status("searching", 0, 0));
        Assert.Equal("searching", run.Stage);
        Assert.Null(run.Result);

        run.Apply(Status("assessing", 5, 15, Result("a", "b")));
        Assert.Equal("a", run.SelectedId);
        run.SelectedId = "b";

        // hasil parsial berikutnya: urutan berubah, pilihan pengguna tetap
        run.Apply(Status("assessing", 10, 15, Result("c", "b", "a")));
        Assert.Equal("b", run.SelectedId);
        Assert.Equal(10, run.Assessed);
        Assert.Equal(15, run.ToAssess);

        // kandidat yang dipilih hilang: kembali ke kandidat pertama
        run.Apply(Status("done", 15, 15, Result("c", "a"), "completed"));
        Assert.Equal("c", run.SelectedId);
    }

    [Fact]
    public void Finish_stops_the_clocks_and_records_the_error()
    {
        var run = NewRun();
        Assert.True(run.RunClock.IsRunning);
        run.Finish("Pencarian dibatalkan.");
        Assert.True(run.Finished);
        Assert.Equal("Pencarian dibatalkan.", run.Error);
        Assert.False(run.RunClock.IsRunning);
        Assert.False(run.StageClock.IsRunning);
    }

    [Theory]
    [InlineData("searching", 0, 0, 12, "mencari · 0:12")]
    [InlineData("loading_models", 0, 0, 70, "memuat model · 1:10")]
    [InlineData("assessing", 5, 15, 80, "menilai 5/15 · 1:20")]
    [InlineData("assessing", 0, 0, 3, "0:03")]
    [InlineData("done", 15, 15, 95, "1:35")]
    public void Status_bar_text_is_short(string stage, int assessed, int toAssess, int seconds, string expected) =>
        Assert.Equal(expected, RecommendProgress.StatusBarText(stage, assessed, toAssess, TimeSpan.FromSeconds(seconds)));
}
