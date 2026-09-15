"""WebSocket smoke test for /ws/run — runs the all-mock spine, no server needed.

Covers the B3/D1 run-lifecycle contract end-to-end through the real FastAPI app:

  0. REST sanity: /health, /api/providers, /api/runs, /api/queue,
     /api/pipeline-templates, /api/voices all respond.
  1. Start a full mock run via {"config": ...} and stream events until `done`.
  2. Start a run with pause_after_x2t, DISCONNECT at `paused`, then reconnect
     with {"attach": project_id} and verify the event log is replayed.
  3. Cancel the paused run via POST /api/projects/{id}/cancel and verify the
     run is reported cancelled (and no longer attachable).

Usage:
    python scripts/ws_mock_run.py

The script points RESTUDIO_DATA_DIR at a throwaway temp directory BEFORE
importing restudio, so it never touches your real project data.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile

_TMP = tempfile.mkdtemp(prefix="restudio_ws_smoke_")
os.environ["RESTUDIO_DATA_DIR"] = _TMP

from fastapi.testclient import TestClient  # noqa: E402

from restudio.main import app  # noqa: E402

_TERMINAL = {"done", "error", "cancelled", "paused", "review_required"}


def mock_config(project_id: str, *, pause: bool) -> dict:
    return {
        "project_id": project_id,
        "input": {"type": "video", "path": "/fake/video.mp4"},
        "x2t": {"provider": "mock", "params": {"diarization": True}},
        "t2t": [
            {"id": "translate", "provider": "mock", "params": {"target_lang": "zh-CN"}}
        ],
        "pause_after_x2t": pause,
        "t2x": [
            {"format": "mock_txt", "provider": "mock"},
            {"format": "bilingual_srt", "provider": "subtitle"},
        ],
    }


def stream(ws) -> list[dict]:
    """Receive events until the server ends the stream (terminal event/close)."""
    events: list[dict] = []
    while True:
        try:
            ev = ws.receive_json()
        except Exception:
            return events  # server closed the socket
        events.append(ev)
        print(f"    [{ev.get('type'):>15}] {ev.get('stage') or '-':>4} "
              f"{ev.get('message', '')}")
        if ev.get("type") in _TERMINAL or ev.get("type") == "error":
            return events


def step(n: str, title: str) -> None:
    print(f"\n== {n}. {title}")


def main() -> int:
    failures: list[str] = []

    def check(cond: bool, what: str) -> None:
        status = "ok " if cond else "FAIL"
        print(f"   [{status}] {what}")
        if not cond:
            failures.append(what)

    # TestClient as a context manager keeps ONE event loop alive for the whole
    # smoke — background run tasks must survive across websocket connections.
    with TestClient(app) as client:
        step("0", "REST endpoint sanity")
        for path in ("/health", "/api/providers", "/api/runs", "/api/queue",
                     "/api/pipeline-templates", "/api/voices"):
            r = client.get(path)
            check(r.status_code == 200, f"GET {path} -> 200 (got {r.status_code})")

        step("1", "Full mock run over /ws/run")
        client.post("/api/projects", json={"project_id": "smoke_full", "name": "Smoke full"})
        with client.websocket_connect("/ws/run") as ws:
            ws.send_json({"config": mock_config("smoke_full", pause=False)})
            events = stream(ws)
        types = [e["type"] for e in events]
        check(types[0] == "run_info" if types else False, "first event is run_info")
        check("stage_start" in types, "stage_start events streamed")
        check(types[-1:] == ["done"], "stream ends with done")

        step("2", "Pause, disconnect, attach (replay)")
        client.post("/api/projects", json={"project_id": "smoke_pause", "name": "Smoke pause"})
        with client.websocket_connect("/ws/run") as ws:
            ws.send_json({"config": mock_config("smoke_pause", pause=True)})
            events = stream(ws)
        check([e["type"] for e in events][-1:] == ["paused"], "first connection ends at paused")

        # Disconnect happened above; reconnect via attach and expect the replay.
        with client.websocket_connect("/ws/run") as ws:
            ws.send_json({"attach": "smoke_pause"})
            replay = stream(ws)
        rtypes = [e["type"] for e in replay]
        check(rtypes[0] == "run_info" if rtypes else False, "attach answers run_info")
        check("stage_start" in rtypes, "attach replays earlier events")
        check(rtypes[-1:] == ["paused"], "attach replay ends at paused")

        step("3", "Cancel the paused run")
        r = client.post("/api/projects/smoke_pause/cancel")
        check(r.status_code == 200, f"POST cancel -> 200 (got {r.status_code})")
        runs = {x["project_id"]: x["status"] for x in client.get("/api/runs").json()["runs"]}
        check(runs.get("smoke_pause") == "cancelled", "run status is cancelled")
        with client.websocket_connect("/ws/run") as ws:
            ws.send_json({"attach": "smoke_pause"})
            msg = ws.receive_json()
        check(msg.get("type") == "error", "cancelled run is no longer attachable")

        step("4", "Queue endpoints reflect history")
        q = client.get("/api/queue").json()
        check("active" in q and "queued" in q, "/api/queue shape ok")

    print()
    if failures:
        print(f"SMOKE FAILED: {len(failures)} check(s) failed")
        return 1
    print("SMOKE PASSED: all websocket run-lifecycle checks green")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
