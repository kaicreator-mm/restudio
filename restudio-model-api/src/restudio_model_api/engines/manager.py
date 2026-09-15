from __future__ import annotations

import gc
import threading
import time
from typing import Any, Callable, Generic, TypeVar

T = TypeVar("T")


class EngineManager(Generic[T]):
    """Lazy-load a heavy engine, unload it after idle, and allow model swapping.

    Engines are referenced by an opaque set of init kwargs (most importantly
    ``model_id``). When a caller requests an engine with different kwargs the
    current instance is unloaded first.
    """

    def __init__(
        self,
        name: str,
        factory: Callable[..., T],
        default_kwargs: dict[str, Any],
        idle_timeout: float,
    ):
        self.name = name
        self._factory = factory
        self._default_kwargs = default_kwargs
        self._idle_timeout = float(idle_timeout)
        self._engine: T | None = None
        self._current_kwargs: dict[str, Any] | None = None
        self._last_used: float = 0.0
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._engine is not None

    @property
    def last_used(self) -> float:
        return self._last_used

    @property
    def current_model_id(self) -> str | None:
        if self._engine is None:
            return None
        return getattr(self._engine, "model_id", None)

    def _build(self, overrides: dict[str, Any]) -> T:
        merged = {**self._default_kwargs, **overrides}
        clean = {k: v for k, v in merged.items() if v is not None}
        for key, value in self._default_kwargs.items():
            clean.setdefault(key, value)
        return self._factory(**clean)

    def get(self, **overrides: Any) -> T:
        requested_model_id = overrides.get("model_id")
        with self._lock:
            if self._engine is None:
                self._engine = self._build(overrides)
                self._current_kwargs = dict(overrides)
            elif requested_model_id is not None and getattr(
                self._engine, "model_id", None
            ) != requested_model_id:
                self._unload(self._engine)
                self._engine = self._build(overrides)
                self._current_kwargs = dict(overrides)
            self._last_used = time.monotonic()
            return self._engine

    def unload(self) -> None:
        with self._lock:
            if self._engine is not None:
                self._unload(self._engine)
                self._engine = None
                self._current_kwargs = None

    def maybe_unload_idle(self) -> bool:
        if self._idle_timeout <= 0:
            return False
        with self._lock:
            if self._engine is None:
                return False
            if (time.monotonic() - self._last_used) > self._idle_timeout:
                self._unload(self._engine)
                self._engine = None
                self._current_kwargs = None
                return True
            return False

    @staticmethod
    def _unload(engine: T) -> None:
        if hasattr(engine, "unload"):
            try:
                engine.unload()
            except Exception:
                pass
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass
