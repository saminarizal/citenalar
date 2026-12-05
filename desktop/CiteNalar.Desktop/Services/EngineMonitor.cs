using CiteNalar.Application.Engine;
using CiteNalar.Application.Verification;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Desktop.Services;

/// <summary>
/// Satu sumber status AI Engine untuk header, status bar, dan Dashboard (docs/27 §3).
/// Data hanya berasal dari engine yang sedang berjalan; bila gagal diambil, nilainya null dan UI menulis
/// "tidak tersedia" — tidak ada nilai perkiraan. Memperbaiki bug A1: status tidak lagi bergantung pada
/// halaman mana yang pertama memulai engine.
/// </summary>
public sealed class EngineMonitor : IDisposable
{
    private static readonly TimeSpan Interval = TimeSpan.FromSeconds(15);

    private readonly IEngineHost _host;
    private readonly IEngineClient _client;
    private readonly IVerificationClient _verification;
    private readonly EngineCoordinator _coordinator;
    private readonly NotificationCenter _notifications;
    private EngineState _lastState;
    private readonly SemaphoreSlim _gate = new(1, 1);
    private CancellationTokenSource? _loop;

    public EngineMonitor(IEngineHost host, IEngineClient client, IVerificationClient verification, EngineCoordinator coordinator,
        NotificationCenter notifications)
    {
        _notifications = notifications;
        _lastState = host.State;
        _host = host;
        _client = client;
        _verification = verification;
        _coordinator = coordinator;
        _host.StateChanged += OnStateChanged;
    }

    public EngineState State => _host.State;
    public string? HostError => _host.LastError;
    public string? Version => Health?.Version ?? _host.Connection?.Version;
    public EngineHealth? Health { get; private set; }
    public EngineHardware? Hardware { get; private set; }
    public EngineProcessStats? Process { get; private set; }
    public ModelsDto? Models { get; private set; }
    public DateTimeOffset? LastCheckedAt { get; private set; }
    public string? LastError { get; private set; }
    public bool Busy { get; private set; }

    public event Action? Changed;

    /// <summary>Dipanggil sekali oleh shell: memulai engine bila berhenti, lalu memantau berkala.</summary>
    public void StartMonitoring()
    {
        if (_loop is not null) { return; }
        _loop = new CancellationTokenSource();
        _ = LoopAsync(_loop.Token);
    }

    private async Task LoopAsync(CancellationToken ct)
    {
        if (_host.State is EngineState.Stopped)
        {
            await StartAsync().ConfigureAwait(false);
        }
        else
        {
            await RefreshAsync().ConfigureAwait(false);
        }
        using var timer = new PeriodicTimer(Interval);
        try
        {
            while (await timer.WaitForNextTickAsync(ct).ConfigureAwait(false))
            {
                if (_host.State is EngineState.Running) { await RefreshAsync(includeStatic: false).ConfigureAwait(false); }
            }
        }
        catch (OperationCanceledException)
        {
            // aplikasi ditutup
        }
    }

    public async Task StartAsync()
    {
        await RunBusy(async () =>
        {
            await _coordinator.EnsureReadyAsync().ConfigureAwait(false);
        }).ConfigureAwait(false);
        await RefreshAsync().ConfigureAwait(false);
    }

    public async Task RestartAsync()
    {
        await RunBusy(async () =>
        {
            await _host.StopAsync().ConfigureAwait(false);
            Clear();
            await _coordinator.EnsureReadyAsync().ConfigureAwait(false);
        }).ConfigureAwait(false);
        await RefreshAsync().ConfigureAwait(false);
    }

    public async Task StopAsync()
    {
        await RunBusy(async () =>
        {
            await _host.StopAsync().ConfigureAwait(false);
            Clear();
        }).ConfigureAwait(false);
    }

    /// <summary>Ambil ulang status. includeStatic=false melewati hardware & model (jarang berubah).</summary>
    public async Task RefreshAsync(bool includeStatic = true)
    {
        if (_host.State is not EngineState.Running) { Notify(); return; }
        if (!await _gate.WaitAsync(0).ConfigureAwait(false)) { return; }
        try
        {
            string? error = null;
            Health = await Try(() => _client.GetHealthAsync(), e => error ??= e).ConfigureAwait(false);
            Process = await Try(() => _client.GetProcessStatsAsync(), _ => { }).ConfigureAwait(false);
            if (includeStatic || Hardware is null)
            {
                Hardware = await Try(() => _client.GetHardwareAsync(), e => error ??= e).ConfigureAwait(false) ?? Hardware;
            }
            if (includeStatic || Models is null)
            {
                Models = await Try(() => _verification.GetModelsAsync(), _ => { }).ConfigureAwait(false) ?? Models;
            }
            LastError = error;
            LastCheckedAt = DateTimeOffset.Now;
        }
        finally
        {
            _gate.Release();
            Notify();
        }
    }

    private static async Task<T?> Try<T>(Func<Task<T>> call, Action<string> onError) where T : class
    {
        try
        {
            return await call().ConfigureAwait(false);
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            onError(ex.Message);
            return null;
        }
    }

    private async Task RunBusy(Func<Task> action)
    {
        Busy = true;
        LastError = null;
        Notify();
        try
        {
            await action().ConfigureAwait(false);
        }
        catch (Exception ex)
        {
            LastError = ex.Message;
        }
        finally
        {
            Busy = false;
            Notify();
        }
    }

    private void Clear()
    {
        Health = null;
        Process = null;
        LastCheckedAt = null;
    }

    private void OnStateChanged(object? sender, EventArgs e)
    {
        var previous = _lastState;
        _lastState = _host.State;
        if (_host.State is EngineState.Failed && previous is not EngineState.Failed)
        {
            _notifications.Add("AI Engine gagal", _host.LastError, "", NotificationKind.Error);
        }
        if (_host.State is EngineState.Running && Health is null && !Busy)
        {
            _ = RefreshAsync(); // engine dimulai dari halaman lain
            return;
        }
        if (_host.State is not EngineState.Running) { Clear(); }
        Notify();
    }

    private void Notify() => Changed?.Invoke();

    public void Dispose()
    {
        _host.StateChanged -= OnStateChanged;
        _loop?.Cancel();
        _loop?.Dispose();
        _gate.Dispose();
    }
}
