using CiteNalar.Application.Recommendation;

namespace CiteNalar.Tests;

public sealed class ClaimCheckTests
{
    private static ClaimHint H(IReadOnlyList<ClaimHint> hs, string key) => hs.Single(h => h.Key == key);

    [Fact]
    public void Empty_claim_has_no_hints() => Assert.Empty(ClaimCheck.Check("  ", null));

    [Fact]
    public void A_short_single_cautious_english_claim_passes_everything()
    {
        var hs = ClaimCheck.Check("Emotionally intense news videos may increase viewing time among young audiences.", null);
        Assert.All(hs, h => Assert.True(h.Ok));
        Assert.DoesNotContain(hs, h => h.Key == "lang");
    }

    [Fact]
    public void Compound_claim_from_the_t470_test_is_flagged_as_more_than_one_idea()
    {
        const string claim = "The process of knowledge discovery involves the results of the data mining process (the process of extracting the tendency of a data pattern), then converts the results into information that is easily understood.";
        var ideas = H(ClaimCheck.Check(claim, null), "ideas");
        Assert.False(ideas.Ok);
        Assert.Contains("“then”", ideas.Detail, StringComparison.Ordinal);
    }

    [Fact]
    public void Absolute_words_and_two_ands_are_flagged()
    {
        var hs = ClaimCheck.Check("Social media always improves learning and motivation and grades of all students in schools.", null);
        Assert.False(H(hs, "ideas").Ok);
        var abs = H(hs, "absolute");
        Assert.False(abs.Ok);
        Assert.Contains("always", abs.Title, StringComparison.Ordinal);
        Assert.Contains("all", abs.Title, StringComparison.Ordinal);
    }

    [Fact]
    public void Length_limits()
    {
        Assert.False(H(ClaimCheck.Check("AI helps writers.", null), "length").Ok);
        var longClaim = string.Join(' ', Enumerable.Repeat("word", ClaimCheck.MaxWords + 1));
        Assert.StartsWith($"Panjang ({ClaimCheck.MaxWords + 1} kata)", H(ClaimCheck.Check(longClaim, null), "length").Title, StringComparison.Ordinal);
    }

    [Fact]
    public void Indonesian_claim_asks_for_an_english_query_until_one_is_given()
    {
        const string claim = "Sistem pendukung keputusan dapat membantu manajer dalam memilih lokasi gudang yang tepat.";
        Assert.True(ClaimCheck.LooksIndonesian(claim));
        Assert.False(H(ClaimCheck.Check(claim, null), "lang").Ok);
        Assert.False(H(ClaimCheck.Check(claim, "sistem yang dapat membantu dalam gudang"), "lang").Ok);
        Assert.True(H(ClaimCheck.Check(claim, "decision support system warehouse location"), "lang").Ok);
    }
}
