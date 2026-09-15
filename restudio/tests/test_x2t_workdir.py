"""Tests for faster-whisper X2T temporary directory cleanup."""

from __future__ import annotations

import os

import pytest

from restudio.providers.x2t.faster_whisper import _x2t_workdir


def test_x2t_workdir_cleans_up():
    with _x2t_workdir() as d:
        assert os.path.exists(d)
        open(os.path.join(d, "test.txt"), "w").close()
    assert not os.path.exists(d)


def test_x2t_workdir_cleans_up_on_exception():
    with pytest.raises(RuntimeError, match="boom"):
        with _x2t_workdir() as d:
            assert os.path.exists(d)
            raise RuntimeError("boom")
    assert not os.path.exists(d)
