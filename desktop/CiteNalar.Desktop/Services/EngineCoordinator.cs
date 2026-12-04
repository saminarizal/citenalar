using CiteNalar.Application.Engine;
using CiteNalar.Application.Providers;

namespace CiteNalar.Desktop.Services;

/// <summary>Memastikan engine berjalan dan kredensial provider dari secure storage sudah diteruskan.</summary>
public sealed class EngineCoordinator(IEngineHost host, ProviderCredentialService credentials)
{
    private readonly SemaphoreSlim _gate = new(1, 1);
    private Shared.Engine.EngineHandshake? _syncedFor;

    public IEngineHost Host => host;

    public async Task EnsureReadyAsync(CancellationToken ct = default)
    {
        await _gate.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            var conn = await host.StartAsync(ct).ConfigureAwait(false);
            if (!ReferenceEquals(conn, _syncedFor))
            {
                await credentials.PushAllAsync(ct).ConfigureAwait(false);
                _syncedFor = conn;
            }
        }
        finally
        {
            _gate.Release();
        }
    }
}
