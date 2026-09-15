"""Tests for the local Demucs separation adapter.

A2 regression: demucs must be invoked for WAV output (no ``--mp3``), and the
returned vocals/accompaniment paths must be exactly the files demucs produces.
The real ``demucs`` package is heavy; we inject a fake module via sys.modules.
"""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import pytest

from restudio.media.separation import (
    LocalDemucsSeparator,
    RemoteSeparatorClient,
    get_separator,
)


@pytest.fixture()
def fake_demucs(monkeypatch):
    """Install a fake ``demucs`` package that records argv and writes the wavs."""
    calls: list[list[str]] = []

    def fake_main(argv):
        calls.append(list(argv))
        # Real demucs writes <out_dir>/<model>/<stem>.wav (-o out_dir, -n model).
        out_dir = argv[argv.index("-o") + 1]
        model = argv[argv.index("-n") + 1]
        model_dir = os.path.join(out_dir, model)
        os.makedirs(model_dir, exist_ok=True)
        Path(os.path.join(model_dir, "vocals.wav")).write_bytes(b"RIFF")
        Path(os.path.join(model_dir, "no_vocals.wav")).write_bytes(b"RIFF")

    sep_mod = types.ModuleType("demucs.separate")
    sep_mod.main = fake_main
    demucs_mod = types.ModuleType("demucs")
    demucs_mod.separate = sep_mod
    monkeypatch.setitem(sys.modules, "demucs", demucs_mod)
    monkeypatch.setitem(sys.modules, "demucs.separate", sep_mod)
    return calls


def test_local_separation_wav_outputs(tmp_path, fake_demucs):
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"RIFF")
    out = tmp_path / "sep"

    vocals, accompaniment = LocalDemucsSeparator().separate(str(audio), str(out))

    argv = fake_demucs[0]
    # A2: wav output — no --mp3 flag, two-stems vocals.
    assert "--mp3" not in argv
    assert "--two-stems" in argv
    assert argv[argv.index("--two-stems") + 1] == "vocals"
    # The returned paths must exist and match the filenames we promise.
    assert os.path.exists(vocals) and vocals.endswith(os.path.join("htdemucs", "vocals.wav"))
    assert os.path.exists(accompaniment) and accompaniment.endswith(
        os.path.join("htdemucs", "no_vocals.wav")
    )


def test_local_separation_raises_when_outputs_missing(tmp_path, monkeypatch):
    sep_mod = types.ModuleType("demucs.separate")
    sep_mod.main = lambda argv: None  # produces nothing
    demucs_mod = types.ModuleType("demucs")
    demucs_mod.separate = sep_mod
    monkeypatch.setitem(sys.modules, "demucs", demucs_mod)
    monkeypatch.setitem(sys.modules, "demucs.separate", sep_mod)

    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"RIFF")
    with pytest.raises(RuntimeError, match="did not produce"):
        LocalDemucsSeparator().separate(str(audio), str(tmp_path / "sep"))


def test_get_separator_backends():
    assert isinstance(get_separator("auto"), LocalDemucsSeparator)
    assert isinstance(get_separator("local"), LocalDemucsSeparator)
    assert isinstance(get_separator("remote"), RemoteSeparatorClient)
    with pytest.raises(ValueError):
        get_separator("nope")
