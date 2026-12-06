using CiteNalar.Application.Reports;
using CiteNalar.Domain.Documents;

namespace CiteNalar.Tests;

public sealed class ManuscriptCommentsTests
{
    private static readonly DateTimeOffset T0 = new(2026, 12, 6, 10, 0, 0, TimeSpan.Zero);

    private static VerificationResultRecord R(string id, string marker, string claim, string status, string resultJson = "{}") =>
        new(Guid.Empty, id, marker, claim, "ref", status, null, false, $"Penjelasan {id}.", resultJson, T0);

    private const string Retracted = """
        {"citation_id":"c3","reference_id":"r3","marker":"[3]","state":"done","result":{"method":"M7","claim":"x",
         "metadata":{"existence":"found","coverage":"full","fields":[],"severity":"none","indicators":[],"attempts":[],"candidates":[]},
         "evidence":[],"decision":{"final_status":"supported","support_assessed":true,"calibrated":false,"rules_fired":[],
         "findings":[{"type":"notice_retraction","severity":"error","detail":"Karya ini telah DITARIK (retraction) (2019-07-26; Retraction Watch via Crossref)."}],
         "thresholds":{"profile":"default-v0","provisional":true}},
         "explanation":{"mode":"template","lang":"id","status_label":"Didukung","text":"t","points":[]},"models":{},"timings_ms":{}}}
        """;

    [Fact]
    public void Only_problems_and_retractions_get_comments_and_summary_comes_first()
    {
        var results = new[]
        {
            R("c1", "[1]", "Klaim satu didukung.", "supported"),
            R("c2", "[2]", "Klaim dua kurang bukti.", "insufficient_evidence"),
            R("c3", "[3]", "Klaim tiga mengutip karya yang ditarik.", "supported", Retracted),
            R("c4", "[2]", "Klaim dua kurang bukti.", "insufficient_evidence"), // klaim + penanda sama
        };
        var notes = ManuscriptComments.Build(results, onlyNeedsReview: true, "id", T0);

        Assert.Equal(3, notes.Count);
        Assert.Null(notes[0].Claim);
        Assert.Contains("CiteNalar memeriksa 4 sitasi", notes[0].Text);
        Assert.Contains("2 komentar menandai sitasi yang perlu ditinjau", notes[0].Text);
        Assert.Equal(("Klaim dua kurang bukti.", "[2]"), (notes[1].Claim, notes[1].Marker));
        Assert.StartsWith("CiteNalar: Bukti tidak cukup", notes[1].Text);
        Assert.Contains("Rekomendasi sitasi", notes[1].Text);
        Assert.StartsWith("CiteNalar: Didukung — karya yang dikutip telah DITARIK", notes[2].Text);
        Assert.Contains("Retraction Watch", notes[2].Text);
        Assert.Contains("Jangan dikutip sebagai pendukung", notes[2].Text);
    }

    [Fact]
    public void All_citations_when_asked_and_english_text()
    {
        var notes = ManuscriptComments.Build([R("c1", "[1]", "Claim one.", "supported")], onlyNeedsReview: false, "en", T0);
        Assert.Equal(2, notes.Count);
        Assert.StartsWith("CiteNalar: Supported", notes[1].Text);
        Assert.Contains("every checked citation", notes[0].Text);
    }

    [Fact]
    public void Long_explanations_are_shortened()
    {
        var r = new VerificationResultRecord(Guid.Empty, "c", "[1]", "k", null, "unverified", null, false, new string('a', 900), "{}", T0);
        var text = ManuscriptComments.Comment(r, [], "id");
        Assert.True(text.Split('\n')[1].Length <= 601);
    }

    [Theory]
    [InlineData("Bab 2: Tinjauan Pustaka.docx", "Bab 2 Tinjauan Pustaka (CiteNalar).docx")]
    [InlineData("tesis_final-v3.DOCX", "tesis_final-v3 (CiteNalar).docx")]
    [InlineData("???.docx", "naskah (CiteNalar).docx")]
    public void File_name_comes_from_the_original_manuscript(string original, string expected) =>
        Assert.Equal(expected, ManuscriptExportService.FileNameFor(original));
}
