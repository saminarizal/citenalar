using CiteNalar.Application.Engine;
using CiteNalar.Application.Verification;
using CiteNalar.Domain.Documents;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Desktop.Services;

/// <summary>
/// Menjalankan dan memantau job verifikasi di latar belakang, terlepas dari halaman yang sedang dibuka.
/// Pengguna boleh pindah menu: progres tetap terlihat di status bar, hasil disimpan ke riwayat saat selesai,
/// dan notifikasi muncul saat job selesai, dibatalkan, atau gagal (termasuk bila engine berhenti).
/// Satu job aktif pada satu waktu.
/// </summary>
public sealed class VerificationJobTracker
{
    private const int MaxConsecutiveErrors = 5;

    private readonly IVerificationClient _client;
    private readonly VerificationService _verification;
    private readonly IEngineHost _host;
    private readonly NotificationCenter _notifications;
    private CancellationTokenSource? _loop;
    private int _orphanCheck;
    private readonly DateTimeOffset _sessionStart = DateTimeOffset.UtcNow;

    public VerificationJobTracker(IVerificationClient client, VerificationService verification, IEngineHost host, NotificationCenter notifications)
    {
        _client = client;
        _verification = verification;
        _host = host;
        _notifications = notifications;
    }

    /// <summary>Job terakhir (berjalan atau sudah selesai dan belum ditutup pengguna).</summary>
    public TrackedJob? Current { get; private set; }

    public bool IsRunning => Current is { Finished: false };

    public event Action? Changed;

    /// <summary>Sekali saat aplikasi dimulai: tutup job "berjalan" yang tertinggal dari sesi sebelumnya.</summary>
    public async Task MarkOrphansOnceAsync()
    {
        if (Interlocked.Exchange(ref _orphanCheck, 1) == 1) { return; }
        try
        {
            var n = await _verification.MarkOrphanedJobsAsync("Terputus: aplikasi ditutup sebelum job selesai.", _sessionStart).ConfigureAwait(false);
            if (n > 0)
            {
                _notifications.Add($"{n} job verifikasi dari sesi sebelumnya tidak selesai",
                    "Aplikasi ditutup saat job berjalan. Jalankan ulang verifikasi bila hasilnya dibutuhkan.", "verify/history", NotificationKind.Warning);
            }
        }
        catch (Exception)
        {
            // app.db belum siap — tidak kritis
        }
    }

    public async Task StartAsync(Guid projectId, Guid? documentId, string? documentName, VerifyRequestDto request,
        IReadOnlyDictionary<string, VerifyClaimDto> claims, string lang)
    {
        if (IsRunning) { throw new InvalidOperationException("Masih ada verifikasi yang berjalan. Tunggu atau batalkan dulu."); }
        var status = await _client.StartAsync(request).ConfigureAwait(false);
        var record = await _verification.RecordStartAsync(projectId, documentId, request, status).ConfigureAwait(false);
        Current = new TrackedJob(record, documentName, claims, lang) { Status = status };
        _loop?.Cancel();
        _loop = new CancellationTokenSource();
        _ = PollAsync(Current, _loop.Token);
        Notify();
    }

    public async Task CancelAsync()
    {
        if (Current is not { Finished: false } job || job.Status is null) { return; }
        await _client.CancelAsync(job.Status.JobId).ConfigureAwait(false); // engine menutup job; polling menyimpan hasil parsial
    }

    /// <summary>Tutup hasil job yang sudah selesai dari halaman Verifikasi (riwayat tetap tersimpan).</summary>
    public void Dismiss()
    {
        if (Current is { Finished: true }) { Current = null; Notify(); }
    }

    private async Task PollAsync(TrackedJob job, CancellationToken ct)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromMilliseconds(800));
        var errors = 0;
        try
        {
            while (await timer.WaitForNextTickAsync(ct).ConfigureAwait(false))
            {
                if (_host.State is not EngineState.Running and not EngineState.Starting)
                {
                    await FailAsync(job, "AI Engine berhenti saat verifikasi berjalan.").ConfigureAwait(false);
                    return;
                }
                try
                {
                    job.Status = await _client.GetStatusAsync(job.Record.EngineJobId, ct).ConfigureAwait(false);
                    errors = 0;
                }
                catch (Exception ex) when (ex is not OperationCanceledException)
                {
                    if (++errors >= MaxConsecutiveErrors)
                    {
                        await FailAsync(job, $"Status job tidak dapat diambil dari engine: {ex.Message}").ConfigureAwait(false);
                        return;
                    }
                    continue;
                }
                if (!job.Status.IsRunning)
                {
                    await FinishAsync(job, ct).ConfigureAwait(false);
                    return;
                }
                Notify();
            }
        }
        catch (OperationCanceledException)
        {
            // pelacak dihentikan (aplikasi ditutup)
        }
    }

    private async Task FinishAsync(TrackedJob job, CancellationToken ct)
    {
        var status = job.Status!;
        var all = new List<ItemResultDto>();
        try
        {
            while (true)
            {
                var page = await _client.GetResultsAsync(status.JobId, all.Count, 500, ct).ConfigureAwait(false);
                all.AddRange(page.Items);
                status = page.Status;
                if (page.Items.Count == 0 || all.Count >= page.Status.Done) { break; }
            }
            job.Status = status;
            job.Items = all;
            await _verification.RecordFinishAsync(job.Record, status, all, job.Claims, ct).ConfigureAwait(false);
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            job.SaveError = $"Hasil tidak tersimpan ke riwayat: {ex.Message}";
        }
        job.Finished = true;
        var (title, kind) = status.State switch
        {
            "completed" => ("Verifikasi selesai", NotificationKind.Success),
            "cancelled" => ("Verifikasi dibatalkan (hasil parsial disimpan)", NotificationKind.Warning),
            _ => ("Verifikasi gagal", NotificationKind.Error),
        };
        _notifications.Add($"{title}: {status.Done}/{status.Total} sitasi",
            job.SaveError ?? status.Error ?? job.DocumentName, $"verify/history?job={job.Record.Id}", kind);
        Notify();
    }

    private async Task FailAsync(TrackedJob job, string reason)
    {
        try { await _verification.RecordInterruptedAsync(job.Record, reason, job.Status?.Done).ConfigureAwait(false); }
        catch (Exception) { /* riwayat tetap bisa ditandai saat aplikasi dibuka ulang */ }
        job.Finished = true;
        job.FailReason = reason;
        _notifications.Add("Verifikasi gagal", reason + (job.DocumentName is null ? "" : $" ({job.DocumentName})"),
            "verify", NotificationKind.Error);
        Notify();
    }

    private void Notify() => Changed?.Invoke();
}

/// <summary>Keadaan job yang dipantau. Diubah hanya oleh <see cref="VerificationJobTracker"/>.</summary>
public sealed class TrackedJob(VerificationJobRecord record, string? documentName, IReadOnlyDictionary<string, VerifyClaimDto> claims, string lang)
{
    public VerificationJobRecord Record { get; } = record;
    public string? DocumentName { get; } = documentName;
    public IReadOnlyDictionary<string, VerifyClaimDto> Claims { get; } = claims;
    public string Lang { get; } = lang;
    public VerifyJobStatusDto? Status { get; set; }
    public IReadOnlyList<ItemResultDto> Items { get; set; } = [];
    public bool Finished { get; set; }
    public string? FailReason { get; set; }
    public string? SaveError { get; set; }

    /// <summary>0–100: 30% tahap metadata, 70% tahap dukungan klaim.</summary>
    public double Progress
    {
        get
        {
            if (Status is not { } s) { return 0; }
            var refPart = s.ReferencesTotal == 0 ? 1.0 : (double)s.ReferencesDone / s.ReferencesTotal;
            var supPart = s.Total == 0 ? 1.0 : (double)s.Done / s.Total;
            return Math.Round(100 * (0.3 * refPart + 0.7 * supPart));
        }
    }
}
