using CiteNalar.Application.Llm;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

public sealed class ParagraphBuilderTests
{
    private static UnifiedRecordDto Rec(string id, int? year, IReadOnlyList<EditorialNoticeDto>? notices = null, params string[] authors) =>
        new(id, $"Judul {id}", authors.Select(a => new AuthorDto(a, null, null, null)).ToList(), year, "Venue", null, [], "journal-article",
            null, null, false, new IdentifiersDto($"10.5555/{id}", null, null, null, null, null, null), [], null, null, null, ["openalex"], [],
            new Dictionary<string, string>(), null, "single_source", [], [], [], notices);

    private static RecommendCandidateDto Cand(UnifiedRecordDto r, bool assessed = true, params (string Text, double Entail)[] ev) =>
        new(r, 1, assessed ? "supported" : "not_assessed", assessed, 0.9, 0.01, 0.09, 0.5, null,
            ev.Select((e, i) => new EvidenceSentenceDto($"c{i}", e.Text, e.Entail, 0.01)).ToList(), []);

    [Fact]
    public void Short_citation_follows_author_count()
    {
        Assert.Equal("Santos, 2019", ParagraphBuilder.ShortCitation(Rec("a", 2019, null, "Jane Santos")));
        Assert.Equal("Dai & Wang, 2023", ParagraphBuilder.ShortCitation(Rec("b", 2023, null, "Xinran Dai", "Wang, Jing")));
        Assert.Equal("James et al., 2026", ParagraphBuilder.ShortCitation(Rec("c", 2026, null, "Timothy D. James", "A B", "C D")));
        Assert.Equal("Judul d, t.t.", ParagraphBuilder.ShortCitation(Rec("d", null)));
    }

    [Fact]
    public void Sources_use_best_evidence_skip_unusable_and_disambiguate_citations()
    {
        var retracted = Rec("r", 2019, [new EditorialNoticeDto("retraction", "Retraction", "10.5555/n", "2019-07-26", "retraction-watch")], "Lee");
        var picked = new[]
        {
            Cand(Rec("a", 2019, null, "Jane Santos"), true, ("lemah", 0.4), ("kuat", 0.95), ("sedang", 0.7), ("lemah", 0.4), ("paling lemah", 0.1)),
            Cand(Rec("b", 2019, null, "Rui Santos"), true, ("bukti b", 0.9)),
            Cand(retracted, true, ("ditarik", 0.99)),
            Cand(Rec("n", 2020, null, "Putri"), false, ("belum dinilai", 0.9)),
        };
        var src = ParagraphBuilder.Sources(picked);
        Assert.Equal(["a", "b"], src.Select(s => s.SourceId));
        Assert.Equal(["Santos, 2019a", "Santos, 2019b"], src.Select(s => s.Citation));
        Assert.Equal(["kuat", "sedang", "lemah"], src[0].Sentences);
    }

    [Fact]
    public void Paragraph_keeps_supported_and_only_chosen_synthesis()
    {
        static SentenceCheckDto S(int i, string status) =>
            new(i, $"t{i}", $"t{i} (X, 2020).", ["S1"], status, 0.9, 0.0, 0.1, "S1", 0.8, [], []);
        var r = new ParaphraseResultDto("m", "en", "", [S(0, "supported"), S(1, "synthesis"), S(2, "not_supported"), S(3, "too_close")],
            1, 3, new OllamaStatsDto(1, 0, 1, 1, 1, 1), 1, new Dictionary<string, string>(), new Dictionary<string, double>(),
            new Dictionary<string, int>(), []);
        Assert.Equal("t0 (X, 2020).", ParagraphBuilder.Compose(r, new HashSet<int>()));
        Assert.Equal("t0 (X, 2020). t1 (X, 2020).", ParagraphBuilder.Compose(r, new HashSet<int> { 1, 2 }));
    }

    private static SentenceCheckDto Sc(int i, string status, string? translation = null, bool repaired = false) =>
        new(i, $"t{i}", $"t{i} (X, 2020).", ["S1"], status, 0.9, 0.0, 0.1, "S1", 0.8, [], [], null,
            translation, translation is null ? null : $"{translation} (X, 2020).", repaired);

    private static ParaphraseResultDto Res(IReadOnlyList<SentenceCheckDto> s, int accepted, bool translated = false, int rejectedFirst = 0) =>
        new("m", translated ? "id" : "en", "", s, accepted, s.Count - accepted, new OllamaStatsDto(1, 0, 1, 1, 1, 1), 1,
            new Dictionary<string, string>(), new Dictionary<string, double>(), new Dictionary<string, int>(), [], 1, "en", rejectedFirst, 0, translated);

    [Fact]
    public void Translated_paragraph_uses_the_translation_but_untranslated_falls_back()
    {
        var r = Res([Sc(0, "supported", "id0"), Sc(1, "synthesis", "id1"), Sc(2, "not_supported")], 1, translated: true);
        Assert.Equal("id0 (X, 2020). id1 (X, 2020).", ParagraphBuilder.Compose(r, new HashSet<int> { 1 }));
        // terjemahan gagal: engine melaporkan translated=false, kalimat bahasa Inggris yang diperiksa dipakai
        var plain = Res([Sc(0, "supported", "id0")], 1, translated: false);
        Assert.Equal("t0 (X, 2020).", ParagraphBuilder.Compose(plain, new HashSet<int>()));
    }

    [Fact]
    public void Quote_paragraph_quotes_the_best_evidence_of_each_source()
    {
        var q = ParagraphBuilder.QuoteParagraph([
            new ParaSourceDto("a", "Santos, 2019", ["Emotion kept viewers watching longer.", "kedua"]),
            new ParaSourceDto("b", "Dai & Wang, 2023", []),
            new ParaSourceDto("c", "Lee et al., 2021", ["  Stories helped recall "]),
        ]);
        Assert.Equal("\u201CEmotion kept viewers watching longer\u201D (Santos, 2019). \u201CStories helped recall\u201D (Lee et al., 2021).", q);
    }

    [Fact]
    public void Weak_picks_count_candidates_that_are_not_supported()
    {
        var picked = new[]
        {
            Cand(Rec("a", 2019, null, "A")),
            Cand(Rec("b", 2019, null, "B")) with { Status = "insufficient_evidence" },
            Cand(Rec("c", 2019, null, "C")) with { Status = "partially_supported" },
        };
        Assert.Equal(2, ParagraphBuilder.WeakPicks(picked));
        Assert.StartsWith("Semua 2 kandidat yang Anda pilih belum berstatus Didukung. Paragraf tetap bisa dibuat", ParagraphBuilder.WeakPickText(2, 2), StringComparison.Ordinal);
        Assert.StartsWith("Kandidat yang Anda pilih belum berstatus Didukung.", ParagraphBuilder.WeakPickText(1, 1), StringComparison.Ordinal);
        Assert.StartsWith("2 dari 3 kandidat yang Anda pilih belum berstatus Didukung. Kalimat dari sumber itu", ParagraphBuilder.WeakPickText(2, 3), StringComparison.Ordinal);
    }

    [Fact]
    public void Diagnosis_explains_zero_results_and_is_empty_when_something_passed()
    {
        Assert.Empty(ParagraphBuilder.Diagnose(Res([Sc(0, "supported")], 1), ["supported"]));

        var none = ParagraphBuilder.Diagnose(Res([], 0), null);
        Assert.Single(none);
        Assert.Contains("tidak menulis kalimat", none[0], StringComparison.Ordinal);

        var hints = ParagraphBuilder.Diagnose(
            Res([Sc(0, "not_supported", repaired: true), Sc(1, "synthesis"), Sc(2, "too_close")], 0, rejectedFirst: 2),
            ["supported", "insufficient_evidence", "unverifiable"]);
        Assert.Equal(4, hints.Count);
        Assert.StartsWith("2 dari 3 sumber yang dipilih belum berstatus Didukung", hints[0], StringComparison.Ordinal);
        Assert.Contains("Sintesis", hints[1], StringComparison.Ordinal);
        Assert.Contains("kutipan langsung", hints[2], StringComparison.Ordinal);
        Assert.Contains("setelah ditulis ulang satu kali", hints[3], StringComparison.Ordinal);
    }
}
