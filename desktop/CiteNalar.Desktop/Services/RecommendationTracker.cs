using CiteNalar.Application.Engine;
using CiteNalar.Application.Llm;
using CiteNalar.Application.Recommendation;
using CiteNalar.Application.Search;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Desktop.Services;

/// <summary>
/// Menjalankan Rekomendasi sitasi (pencarian + penilaian) dan pembuatan paragraf di latar belakang, terlepas dari
/// halaman: pengguna boleh pindah menu tanpa membatalkan proses. Saat kembali, halaman memulihkan isian, progres,
/// hasil, kandidat yang dipilih, dan paragraf dari sini. Notifikasi muncul saat selesai, dibatalkan, atau gagal.
/// Satu pencarian dan satu paragraf aktif pada satu waktu. Hanya di memori sesi ini (tidak disimpan ke app.db).
/// </summary>
public sealed class RecommendationTracker(
    ISearchClient search, ILlmClient llm, IEngineHost host, NotificationCenter notifications)
{
    private const int MaxConsecutiveErrors = 5;
    private CancellationTokenSource? _loop;

    public RecommendRun? Current { get; private set; }

    public bool IsRunning => Current is { Finished: false };

    public event Action? Changed;

    public async Task StartAsync(RecommendRequestDto request, RecommendForm form)
    {
        if (IsRunning) { throw new InvalidOperationException("Masih ada rekomendasi yang berjalan. Tunggu atau batalkan dulu."); }
        var run = new RecommendRun(request, form);
        Current = run;
        Notify();
        try
        {
            var st = await search.StartRecommendAsync(request).ConfigureAwait(false);
            run.JobId = st.JobId;
            run.Apply(st);
        }
        catch (Exception ex)
        {
            run.Finish(ex.Message);
            Notify();
            throw;
        }
        _loop?.Cancel();
        _loop = new CancellationTokenSource();
        _ = PollAsync(run, _loop.Token);
        Notify();
    }

    public async Task CancelAsync()
    {
        if (Current is not { Finished: false, JobId: { } id }) { return; }
        try { await search.CancelRecommendAsync(id).ConfigureAwait(false); }
        catch (Exception) { /* job mungkin sudah selesai atau kedaluwarsa; polling yang menutupnya */ }
    }

    /// <summary>Tutup hasil yang sudah selesai (mis. sebelum pencarian baru).</summary>
    public void Dismiss()
    {
        if (Current is { Finished: true, ParagraphBusy: false }) { Current = null; Notify(); }
    }

    private async Task PollAsync(RecommendRun run, CancellationToken ct)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromMilliseconds(700));
        var errors = 0;
        try
        {
            while (await timer.WaitForNextTickAsync(ct).ConfigureAwait(false))
            {
                if (host.State is not EngineState.Running and not EngineState.Starting)
                {
                    End(run, "AI Engine berhenti saat rekomendasi berjalan.");
                    return;
                }
                RecommendJobStatusDto st;
                try
                {
                    st = await search.GetRecommendJobAsync(run.JobId!, ct).ConfigureAwait(false);
                    errors = 0;
                }
                catch (Exception ex) when (ex is not OperationCanceledException)
                {
                    if (++errors >= MaxConsecutiveErrors)
                    {
                        End(run, $"Status rekomendasi tidak dapat diambil dari engine: {ex.Message}");
                        return;
                    }
                    continue;
                }
                run.Apply(st);
                if (st.State != "running")
                {
                    End(run, st.State switch
                    {
                        "failed" => st.Error ?? "Rekomendasi gagal.",
                        "cancelled" => "Pencarian dibatalkan.",
                        _ => null,
                    });
                    return;
                }
                Notify();
            }
        }
        catch (OperationCanceledException)
        {
            // aplikasi ditutup
        }
    }

    private void End(RecommendRun run, string? error)
    {
        run.Finish(error);
        var r = run.Result;
        if (error is null && r is not null)
        {
            var supported = r.Candidates.Count(c => c.Status == "supported");
            notifications.Add($"Rekomendasi selesai: {supported} didukung dari {r.Candidates.Count} kandidat",
                Short(run.Request.Claim), "recommend", supported > 0 ? NotificationKind.Success : NotificationKind.Info);
        }
        else if (error is not null)
        {
            var cancelled = error == "Pencarian dibatalkan.";
            notifications.Add(cancelled ? "Rekomendasi dibatalkan" : "Rekomendasi gagal", error, "recommend",
                cancelled ? NotificationKind.Warning : NotificationKind.Error);
        }
        Notify();
    }

    // ------------------------------------------------------------------ paragraf
    public async Task StartParagraphAsync(string lang)
    {
        if (Current is not { Result: { } result } run || run.ParagraphBusy || run.Picked.Count == 0) { return; }
        run.ParagraphBusy = true;
        run.ParagraphError = null;
        run.Paragraph = null;
        run.ParagraphLang = lang;
        run.ParagraphClock.Restart();
        run.ParagraphCts = new CancellationTokenSource();
        Notify();
        var ct = run.ParagraphCts.Token;
        try
        {
            var status = await llm.StatusAsync(ct).ConfigureAwait(false);
            if (!status.Available)
            {
                run.ParagraphError = (status.Message ?? "Ollama tidak berjalan.") + " Pasang atau buka Ollama, lalu uji di menu Model AI.";
                return;
            }
            var model = status.Models.FirstOrDefault(m => m.Name == status.DefaultModel)?.Name ?? status.Models.FirstOrDefault()?.Name;
            if (model is null)
            {
                run.ParagraphError = $"Belum ada model di Ollama. Jalankan `ollama pull {status.DefaultModel}`.";
                return;
            }
            var picked = result.Candidates.Where(c => run.Picked.Contains(c.Record.ClusterId)).ToList();
            var sources = ParagraphBuilder.Sources(picked);
            run.ParagraphSources = sources;
            run.ParagraphPickedStatuses = picked.Where(ParagraphBuilder.CanUse).Take(ParagraphBuilder.MaxSources).Select(c => c.Status).ToList();
            run.Paragraph = await llm.ParaphraseAsync(
                new ParaphraseRequestDto(sources, result.Claim, lang, model, Math.Clamp(sources.Count + 1, 2, 4)), ct).ConfigureAwait(false);
            notifications.Add(run.Paragraph.Accepted > 0
                    ? $"Paragraf selesai: {run.Paragraph.Accepted} kalimat lolos"
                    : "Paragraf selesai: tidak ada kalimat yang lolos, paragraf kutipan tersedia",
                Short(result.Claim), "recommend", run.Paragraph.Accepted > 0 ? NotificationKind.Success : NotificationKind.Warning);
        }
        catch (OperationCanceledException) { run.ParagraphError = "Dibatalkan."; }
        catch (Exception ex)
        {
            run.ParagraphError = ex.Message;
            notifications.Add("Paragraf gagal dibuat", ex.Message, "recommend", NotificationKind.Error);
        }
        finally
        {
            run.ParagraphClock.Stop();
            run.ParagraphBusy = false;
            run.ParagraphCts?.Dispose();
            run.ParagraphCts = null;
            Notify();
        }
    }

    public void CancelParagraph() => Current?.ParagraphCts?.Cancel();

    public void ClearParagraph()
    {
        if (Current is not { ParagraphBusy: false } run) { return; }
        run.Picked.Clear();
        run.Paragraph = null;
        run.ParagraphError = null;
        run.ParagraphSources = [];
        run.ParagraphPickedStatuses = [];
        Notify();
    }

    public void Pick(string clusterId, bool on)
    {
        if (Current is not { ParagraphBusy: false } run) { return; }
        if (on && run.Picked.Count < ParagraphBuilder.MaxSources) { run.Picked.Add(clusterId); }
        else if (!on) { run.Picked.Remove(clusterId); }
        Notify();
    }

    private static string Short(string s) => s.Length <= 90 ? s : s[..90].TrimEnd() + "…";

    private void Notify() => Changed?.Invoke();
}
