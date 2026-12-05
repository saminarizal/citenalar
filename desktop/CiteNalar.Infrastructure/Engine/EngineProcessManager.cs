using System.Diagnostics;
using System.Net.Http.Headers;
using System.Text;
using CiteNalar.Application.Engine;
using CiteNalar.Shared.Engine;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Logging.Abstractions;

namespace CiteNalar.Infrastructure.Engine;

/// <summary>
/// Menjalankan AI Engine sebagai proses anak, membaca handshake stdout, dan menghentikannya.
/// Token sesi hanya disimpan di memori dan tidak pernah ditulis ke log.
/// </summary>
public sealed partial class EngineProcessManager : IEngineHost
{
    private readonly Func<EngineLaunchOptions?> _optionsProvider;
    private readonly ILogger<EngineProcessManager> _logger;
    private readonly SemaphoreSlim _gate = new(1, 1);
    private Process? _process;

    public EngineProcessManager(Func<EngineLaunchOptions?> optionsProvider, ILogger<EngineProcessManager>? logger = null)
    {
        _optionsProvider = optionsProvider;
        _logger = logger ?? NullLogger<EngineProcessManager>.Instance;
        State = optionsProvider() is null ? EngineState.NotConfigured : EngineState.Stopped;
    }

    public EngineState State { get; private set; }
    public string? LastError { get; private set; }
    public EngineHandshake? Connection { get; private set; }
    public event EventHandler? StateChanged;

    public async Task<EngineHandshake> StartAsync(CancellationToken cancellationToken = default)
    {
        await _gate.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            if (State == EngineState.Running && Connection is not null)
            {
                return Connection;
            }

            var options = _optionsProvider();
            if (options is null)
            {
                SetState(EngineState.NotConfigured, "AI Engine belum dikonfigurasi.");
                throw new InvalidOperationException(LastError);
            }

            SetState(EngineState.Starting);
            Directory.CreateDirectory(options.DataDirectory);

            var psi = new ProcessStartInfo
            {
                FileName = options.FileName,
                WorkingDirectory = options.WorkingDirectory,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                RedirectStandardInput = false,
                UseShellExecute = false,
                CreateNoWindow = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8,
            };
            foreach (var arg in options.Arguments)
            {
                psi.ArgumentList.Add(arg);
            }
            psi.ArgumentList.Add("--data-dir");
            psi.ArgumentList.Add(options.DataDirectory);
            psi.ArgumentList.Add("--parent-pid");
            psi.ArgumentList.Add(Environment.ProcessId.ToString(System.Globalization.CultureInfo.InvariantCulture));

            var process = new Process { StartInfo = psi, EnableRaisingEvents = true };
            try
            {
                if (!process.Start())
                {
                    throw new InvalidOperationException("Engine process did not start.");
                }
            }
            catch (Exception ex) when (ex is System.ComponentModel.Win32Exception or PlatformNotSupportedException or InvalidOperationException)
            {
                process.Dispose();
                SetState(EngineState.Failed, $"Gagal menjalankan engine: {ex.Message}");
                throw;
            }

            _process = process;
            process.ErrorDataReceived += (_, e) =>
            {
                if (!string.IsNullOrEmpty(e.Data))
                {
                    LogEngineLine(_logger, e.Data);
                }
            };
            process.BeginErrorReadLine();
            process.Exited += (_, _) =>
            {
                if (State == EngineState.Running)
                {
                    Connection = null;
                    SetState(EngineState.Failed, "AI Engine berhenti tanpa diminta.");
                }
            };

            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            timeout.CancelAfter(options.HandshakeTimeout);
            string? line;
            try
            {
                line = await process.StandardOutput.ReadLineAsync(timeout.Token).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                await KillAsync().ConfigureAwait(false);
                SetState(EngineState.Failed, $"Engine tidak mengirim handshake dalam {options.HandshakeTimeout.TotalSeconds:0} detik.");
                throw new TimeoutException(LastError);
            }

            EngineHandshake handshake;
            try
            {
                handshake = EngineHandshake.Parse(line);
            }
            catch (FormatException ex)
            {
                await KillAsync().ConfigureAwait(false);
                SetState(EngineState.Failed, $"Handshake engine tidak valid: {ex.Message}");
                throw;
            }

            Connection = handshake;
            SetState(EngineState.Running);
            LogEngineRunning(_logger, handshake.Version, handshake.BaseAddress);
            return handshake;
        }
        finally
        {
            _gate.Release();
        }
    }

    public async Task StopAsync(CancellationToken cancellationToken = default)
    {
        await _gate.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            if (_process is null)
            {
                return;
            }

            if (Connection is not null && !_process.HasExited)
            {
                try
                {
                    using var http = CreateHttpClient(Connection, TimeSpan.FromSeconds(3));
                    using var response = await http.PostAsync(new Uri("v1/system/shutdown", UriKind.Relative), content: null, cancellationToken).ConfigureAwait(false);
                    using var wait = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
                    wait.CancelAfter(TimeSpan.FromSeconds(5));
                    await _process.WaitForExitAsync(wait.Token).ConfigureAwait(false);
                }
                catch (Exception ex) when (ex is HttpRequestException or OperationCanceledException)
                {
                    LogShutdownFailed(_logger, ex.Message);
                }
            }

            await KillAsync().ConfigureAwait(false);
            Connection = null;
            SetState(EngineState.Stopped);
        }
        finally
        {
            _gate.Release();
        }
    }

    public async ValueTask DisposeAsync()
    {
        await StopAsync().ConfigureAwait(false);
        _gate.Dispose();
    }

    internal static HttpClient CreateHttpClient(EngineHandshake connection, TimeSpan timeout)
    {
        var http = new HttpClient { BaseAddress = connection.BaseAddress, Timeout = timeout };
        http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", connection.Token);
        return http;
    }

    private async Task KillAsync()
    {
        var process = _process;
        _process = null;
        if (process is null)
        {
            return;
        }
        try
        {
            if (!process.HasExited)
            {
                process.Kill(entireProcessTree: true);
                await process.WaitForExitAsync().ConfigureAwait(false);
            }
        }
        catch (InvalidOperationException)
        {
            // proses sudah selesai
        }
        finally
        {
            process.Dispose();
        }
    }

    private void SetState(EngineState state, string? error = null)
    {
        State = state;
        LastError = error;
        StateChanged?.Invoke(this, EventArgs.Empty);
    }

    // K5: LoggerMessage source generator (CA1848/CA1873) — tanpa alokasi saat level log nonaktif.
    [LoggerMessage(EventId = 1, Level = LogLevel.Information, Message = "[engine] {Line}")]
    private static partial void LogEngineLine(ILogger logger, string line);

    [LoggerMessage(EventId = 2, Level = LogLevel.Information, Message = "AI Engine running: version {Version} on {Address}")]
    private static partial void LogEngineRunning(ILogger logger, string version, Uri address);

    [LoggerMessage(EventId = 3, Level = LogLevel.Warning, Message = "Graceful engine shutdown failed: {Message}")]
    private static partial void LogShutdownFailed(ILogger logger, string message);
}
