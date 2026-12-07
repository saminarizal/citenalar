using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Recommendation;

/// <summary>Isian halaman saat pencarian dimulai, untuk dipulihkan ketika pengguna kembali.</summary>
public sealed record RecommendForm(
    string Mode, string Doc, string? ClaimKey, string Claim, string? Query, IReadOnlyCollection<string> Providers,
    int? YearFrom, int? YearTo, bool RequireAbstract, bool OnlyProblem);

/// <summary>Satu pencarian rekomendasi dan paragrafnya. Diubah hanya oleh pelacak latar belakang di Desktop dan
/// pilihan tampilan halaman (kandidat terpilih, filter).</summary>
public sealed class RecommendRun(RecommendRequestDto request, RecommendForm form)
{
    public RecommendRequestDto Request { get; } = request;
    public RecommendForm Form { get; } = form;
    public string? JobId { get; set; }
    public string Stage { get; private set; } = "searching";
    public int Assessed { get; private set; }
    public int ToAssess { get; private set; }
    public RecommendResultDto? Result { get; private set; }
    public bool Finished { get; private set; }
    public string? Error { get; private set; }
    public System.Diagnostics.Stopwatch RunClock { get; } = System.Diagnostics.Stopwatch.StartNew();
    public System.Diagnostics.Stopwatch StageClock { get; } = System.Diagnostics.Stopwatch.StartNew();

    // tampilan
    public string? SelectedId { get; set; }
    public string Filter { get; set; } = "all";

    // paragraf
    public HashSet<string> Picked { get; } = [];
    public ParaphraseResultDto? Paragraph { get; set; }
    /// <summary>Sumber yang dikirim untuk paragraf terakhir (untuk paragraf kutipan) dan status kandidatnya.</summary>
    public IReadOnlyList<ParaSourceDto> ParagraphSources { get; set; } = [];
    public IReadOnlyList<string> ParagraphPickedStatuses { get; set; } = [];
    public bool ParagraphBusy { get; set; }
    public string? ParagraphError { get; set; }
    public string ParagraphLang { get; set; } = "en";
    public System.Diagnostics.Stopwatch ParagraphClock { get; } = new();
    public CancellationTokenSource? ParagraphCts { get; set; }

    public void Apply(RecommendJobStatusDto st)
    {
        ArgumentNullException.ThrowIfNull(st);
        // jam tahap diulang setiap kali tahap berganti atau satu kelompok selesai dinilai
        if (st.Stage != Stage || st.Assessed != Assessed) { StageClock.Restart(); }
        Stage = st.Stage;
        Assessed = st.Assessed;
        ToAssess = st.ToAssess;
        if (st.Result is { } r)
        {
            Result = r;
            if (SelectedId is null || r.Candidates.All(c => c.Record.ClusterId != SelectedId))
            {
                SelectedId = r.Candidates.Count > 0 ? r.Candidates[0].Record.ClusterId : null;
            }
        }
    }

    public void Finish(string? error)
    {
        Finished = true;
        Error = error;
        RunClock.Stop();
        StageClock.Stop();
    }
}
