# CiteNalar AI Engine

Proses Python lokal yang melayani Desktop lewat HTTP loopback + token sesi.

```bash
uv sync                          # core
uv run pytest                    # unit + integrasi handshake
uv run citenalar-engine --data-dir ./engine-data --parent-pid <PID>
uv sync --extra ml --extra docs  # ML pack + parser (spike VC-004)
uv run python -m app.spike
```

Baris pertama stdout = JSON handshake (`port`, `token`). Log ke stderr. Lihat `docs/08-api-contract.md`.
