"""Restudio-owned service boundaries for external professional services."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class ServiceResult:
    data: dict[str, Any]
    provenance: dict[str, Any]


class KnowledgePort(Protocol):
    def query(self, request: dict[str, Any]) -> ServiceResult: ...


class ReasoningPort(Protocol):
    def reason(self, request: dict[str, Any]) -> ServiceResult: ...


class TranslationPort(Protocol):
    def localize(self, request: dict[str, Any]) -> ServiceResult: ...


class AudioProductionPort(Protocol):
    def produce(self, request: dict[str, Any]) -> ServiceResult: ...


class VisualProductionPort(Protocol):
    def produce(self, request: dict[str, Any]) -> ServiceResult: ...
