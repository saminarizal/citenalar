using System.Text.Json;
using CiteNalar.Application.Recommendation;
using CiteNalar.Application.Verification;
using CiteNalar.Domain.Documents;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

public sealed class RecommendationTests
{
    private static readonly DateTimeOffset T0 = new(2026, 12, 6, 0, 0, 0, TimeSpan.Zero);

    [Fact]
    public void Claims_are_merged_per_document_and_keep_the_most_severe_status()
    {
        var doc = Guid.NewGuid();
        var job = new VerificationJobRecord(Guid.NewGuid(), doc, "e1", "0.1", "M7", "{}", 3, T0);
        var results = new List<VerificationResultRecord>
        {
            new(job.Id, "c1", "[1]", "Model surrogate mempercepat simulasi.", "ref1", "supported", null, false, "e", "{}", T0),
            new(job.Id, "c2", "[2]", "model  surrogate mempercepat simulasi.", "ref2", "contradictory", null, false, "e", "{}", T0),
            new(job.Id, "c3", "[3]", "pendek", "ref3", "unsupported", null, false, "e", "{}", T0),
            new(job.Id, "c4", "[4]", "Active learning mengurangi jumlah sampel berlabel.", "ref4", "unsupported", null, false, "e", "{}", T0),
        };
        var items = ClaimSource.Build([new LatestJobResults(job, results)], new Dictionary<Guid, string> { [doc] = "bab2.docx" });

        Assert.Equal(2, items.Count);
        Assert.Equal("contradictory", items[0].Status);
        Assert.Equal("[2]", items[0].Marker);
        Assert.Equal("bab2.docx", items[0].DocumentName);
        Assert.Equal("unsupported", items[1].Status);
    }

    [Fact]
    public void Recommend_result_deserializes_from_engine_json()
    {
        const string json = """
        {"claim":"c","query":"surrogate models","query_generated":true,"providers_searched":["openalex"],
         "total_found":2,"assessed":1,"without_abstract":1,"model_status":"ready","model_message":null,
         "models":{"nli":"x@1"},"errors":[{"provider":"s2","code":"RATE_LIMITED","message":"m"}],"notes":["n"],
         "thresholds":{"profile":"default-v0","provisional":true},"timings_ms":{"total":12},
         "candidates":[{"record":{"cluster_id":"k","title":"T","authors":[{"name":"A"}],"year":2022,"issn":[],
           "abstract":"x","abstract_available":true,"identifiers":{"doi":"10.5555/a"},"citation_counts":[],
           "sources":["openalex"],"members":[],"field_provenance":{},"metadata_status":"single_source",
           "conflicts":[],"possible_duplicates":[],"access_notes":[]},
           "search_rank":1,"status":"supported","assessed":true,"entail":0.9,"contradict":0.02,"neutral":0.08,
           "relevance":0.7,"lexical_similarity":0.3,"evidence":[{"chunk_id":"abs1","text":"e","entail":0.9,"contradict":0.02}],
           "rules_fired":["R6b:entailment"]}]}
        """;
        var r = JsonSerializer.Deserialize(json, SearchJsonContext.Default.RecommendResultDto)!;
        Assert.Equal("supported", r.Candidates[0].Status);
        Assert.Equal("10.5555/a", r.Candidates[0].Record.Identifiers.Doi);
        Assert.Equal(0.9, r.Candidates[0].Evidence[0].Entail);
        Assert.Equal("RATE_LIMITED", r.Errors[0].Code);

        var req = JsonSerializer.Serialize(new RecommendRequestDto("klaim panjang sekali", null, ["openalex"], 2015, null),
            SearchJsonContext.Default.RecommendRequestDto);
        Assert.Contains("\"year_from\":2015", req);
        Assert.Contains("\"max_candidates\":15", req);
        Assert.DoesNotContain("year_to", req);
        Assert.DoesNotContain("\"query\"", req);
    }

    [Theory]
    [InlineData(0, 15, 42, "Menilai kandidat 1–5 dari 15, berjalan 0:42.")]
    [InlineData(5, 15, 7, "Menilai kandidat 6–10 dari 15, berjalan 0:07. 5 sudah dinilai dan tampil di bawah.")]
    [InlineData(10, 12, 65, "Menilai kandidat 11–12 dari 12, berjalan 1:05. 10 sudah dinilai dan tampil di bawah.")]
    [InlineData(12, 13, 3, "Menilai kandidat 13 dari 13, berjalan 0:03. 12 sudah dinilai dan tampil di bawah.")]
    [InlineData(15, 15, 0, "15 dari 15 kandidat dinilai. Menyusun hasil…")]
    [InlineData(0, 0, 0, "Menyiapkan penilaian…")]
    public void Assessing_text_names_the_batch_in_progress(int assessed, int toAssess, int seconds, string expected) =>
        Assert.Equal(expected, RecommendProgress.AssessingText(assessed, toAssess, 5, TimeSpan.FromSeconds(seconds)));

    [Fact]
    public void Clock_formats_minutes_and_hours()
    {
        Assert.Equal("0:00", RecommendProgress.Clock(TimeSpan.Zero));
        Assert.Equal("2:05", RecommendProgress.Clock(TimeSpan.FromSeconds(125)));
        Assert.Equal("1:00:09", RecommendProgress.Clock(TimeSpan.FromSeconds(3609)));
        Assert.Equal("0:00", RecommendProgress.Clock(TimeSpan.FromSeconds(-3)));
    }
}
