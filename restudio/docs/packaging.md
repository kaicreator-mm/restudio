# Packaging as a desktop app (plan)

> **Status: plan / guidance.** This describes the intended shape of shipping restudio
> as a desktop application — a **Tauri v2** shell around a **PyInstaller**-built
> Python sidecar. It is not yet wired up, and the command sketches below are
> illustrative, not verified build steps.

## Overall shape

```
┌─────────────────────────────── Tauri v2 app ───────────────────────────────┐
│                                                                             │
│   WebView (system webview)                     Sidecar process              │
│   ─ built React frontend from                  ─ PyInstaller bundle of      │
│     restudio/frontend/ (vite build)              the Python backend         │
│   ─ points at http://localhost:<PORT>          ─ runs uvicorn on            │
│     (no file:// API calls)                       restudio.main:app          │
│                                                                             │
└──────────────────────────────────────────────────────────────────────────────┘
```

- The **frontend** (`restudio/frontend/`, React 19 + Vite + Tailwind) is built
  normally (`npm run build`) and shipped as the Tauri WebView's static assets.
- The **backend** is the same FastAPI app as in development (`restudio.main:app`),
  frozen into a single executable with PyInstaller and launched by Tauri as a
  *sidecar process*. It serves REST (`/api/...`), `/health`, and the WebSocket
  `/ws/run` on a local port.
- The WebView only ever talks to `http://localhost:<PORT>` — no code-path changes
  are needed in the backend for this; note `main.py` already allows the Tauri dev
  origin (`http://localhost:1420`) in CORS.
- Configuration stays env-driven (`RESTUDIO_*`, see `src/restudio/config.py`); the
  sidecar's environment is set by Tauri at spawn time.

## Python side: PyInstaller sketch

Entry point idea: a tiny `__main__`-style script that runs uvicorn on a **fixed
port**, then freeze that:

```bash
pyinstaller \
  --name restudio-server \
  --collect-submodules restudio \
  --collect-data restudio \
  entrypoint.py            # uvicorn.run("restudio.main:app", host="127.0.0.1", port=<PORT>)
```

Guidance:

- `--collect-submodules restudio` matters because several modules import lazily
  (heavy deps are imported inside provider methods, and the registry imports every
  provider at startup). If PyInstaller's static analysis misses a module, collect it
  explicitly (or via a hook) rather than restructuring the code.
- **Optional extras are excluded by default.** The mock spine needs none of them
  (`asr` / `sep` / `diar` / `align`, see `pyproject.toml`); a frozen build that
  only includes the base dependencies runs the full pipeline on mocks and any
  remote-API-backed provider. This keeps the installer small.
- Keep FastAPI/uvicorn/pydantic version pins identical to development to avoid
  "works in dev, freezes differently" surprises.

## Tauri v2 side: sidecar config sketch

In `tauri.conf.json` (guidance-level):

```jsonc
{
  "bundle": {
    "externalBin": ["binaries/restudio-server"]   // + target-triple suffixes
  }
}
```

- Build the PyInstaller bundle, then place it under Tauri's `binaries/` convention
  (`restudio-server-<target-triple>.exe` etc.) and list it in `externalBin`.
- Any non-code assets the backend needs at runtime (none today; the data directory
  is user-created) would go through Tauri's bundle resources instead.
- Frontend dist files are referenced by the normal Tauri `frontendDist` setting.

## Lifecycle

1. **App start**: Tauri spawns the sidecar (Rust side, e.g. via the `shell` plugin).
2. **Health check**: poll `GET /health` until it returns `{"ok": true}` before the
   WebView makes real API calls; show a short "starting engine…" state meanwhile.
   On timeout, surface the sidecar's stderr — do not fail silently.
3. **Exit**: kill the sidecar when the window/app closes (handle both the normal
   close path and last-window-closed). Also reap it on crashes and allow a restart
   (re-spawn + health check).
4. The backend itself is resilient to client disconnects (runs survive WS drops by
   design — see `pipeline/run_manager.py`), so a WebView reload is not fatal to an
   in-flight pipeline; only killing the sidecar is.

## Caveats

- **Port selection.** A fixed port is simplest but can collide with other local
  services; the robust option is to pick a free port at spawn time (bind port 0 or
  probe) and pass it to both the sidecar (uvicorn argument / env) and the WebView
  (runtime base URL — the frontend must not hardcode the port). Keep `ui_origin`
  (CORS) in sync with whatever origin the WebView actually uses.
- **Windows console hiding.** A frozen console app flashes a terminal window unless
  built with the equivalent of `--noconsole` (or a windowless subsystem). Make sure
  logging then goes to a file (e.g. under the data directory), not stdout, or it is
  lost.
- **`data_dir` must be absolute.** `settings.data_dir` resolves relative to the
  process CWD. In a packaged app the CWD is not under user control, so always set
  `RESTUDIO_DATA_DIR` explicitly to a stable absolute path (e.g. inside the user's
  app-data directory) when spawning the sidecar. Never let two data directories
  accumulate across versions.
- **Heavy optional deps do not go into the frozen bundle.** faster-whisper, demucs,
  pyannote, rubberband, and the TTS stacks are large, CUDA-sensitive, and often
  installed from source. Ship them as either (a) separate optional installs the user
  adds to the sidecar environment, or (b) — preferred — remote model-API services
  via **restudio-model-api** (monorepo sibling), which exposes ASR/alignment/TTS/
  separation/VAD/diarization over HTTP; restudio's `media/*` adapters already
  accept `RESTUDIO_*_API_URL` endpoints for exactly this. The desktop app then stays
  small and GPU-free, and the heavy models live on the user's GPU box.
- **Single instance.** Enforce one app instance (Tauri single-instance plugin) so
  two sidecars never fight over the same `RESTUDIO_DATA_DIR` (the SQLite db and the
  project lock both assume a single writer).
