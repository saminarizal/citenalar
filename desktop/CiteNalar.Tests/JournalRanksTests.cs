using CiteNalar.Application.Verification;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

public sealed class JournalRanksTests
{
    private static UnifiedRecordDto Rec(string? venue, params string[] issn) => new(
        "c1", "t", [], 2024, venue, null, issn, null, null, null, false,
        new IdentifiersDto(null, null, null, null, null, null, null), [], null, null, null, [], [],
        new Dictionary<string, string>(), null, "single_source", [], [], []);

    private static JournalRankDto Rank(string? q, int? sinta, bool? active = true) => new(
        "k",
        q is null ? null : new ScopusRankDto("found", "J", "1", null, q, 80, "Software", 2.1, 2024, 0.2, 2024, [],
            "https://www.scopus.com/sourceid/1", "CITESCORE", "2026-12-12T00:00:00+00:00", null, 2011, 2025, active),
        sinta is null ? null : new SintaRankDto("found", sinta, "J", null, "https://sinta", null, "2026-12-12T00:00:00+00:00", null),
        "ID", null);

    [Fact]
    public void Key_prefers_smallest_valid_issn_then_venue()
    {
        Assert.Equal("issn:25483382", JournalRanks.KeyOf(Rec("X", "2548-3382", "2548-3374x")));
        Assert.Equal("issn:1234567X", JournalRanks.KeyOf(Rec("X", "1234-567x")));
        Assert.Equal("venue:jurnal a", JournalRanks.KeyOf(Rec(" Jurnal A ")));
    }

    [Fact]
    public void Filter_matches_quartile_or_sinta_or_none()
    {
        Assert.True(JournalRanks.Matches(null, []));
        Assert.True(JournalRanks.Matches(Rank("Q1", null), ["Q1", "Q2"]));
        Assert.False(JournalRanks.Matches(Rank("Q3", null), ["Q1", "Q2"]));
        Assert.True(JournalRanks.Matches(Rank("Q4", 2), ["S2"]));
        Assert.True(JournalRanks.Matches(null, ["none"]));
        Assert.False(JournalRanks.Matches(Rank(null, 3), ["none"]));
    }

    [Fact]
    public void Inactive_scopus_journal_has_no_current_quartile()
    {
        // Mis. TELKOMNIKA/IJECE: masih ada di Scopus API dengan kuartil lama, tetapi sudah dihentikan.
        var old = Rank("Q2", null, active: false);
        Assert.Null(old.Scopus!.CurrentQuartile);
        Assert.False(JournalRanks.Matches(old, ["Q2"]));
        Assert.True(JournalRanks.Matches(old, ["none"]));
        Assert.True(JournalRanks.Matches(Rank("Q2", null, active: null), ["Q2"]));
    }
}
