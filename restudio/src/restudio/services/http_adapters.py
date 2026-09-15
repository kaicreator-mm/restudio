from __future__ import annotations

import json
from dataclasses import dataclass
from urllib import error, request

from restudio.services.ports import ServiceResult


class ProfessionalServiceError(RuntimeError):
    def __init__(self, category: str, message: str):
        super().__init__(message)
        self.category = category


@dataclass
class JsonHttpAdapter:
    service_name: str
    endpoint: str
    timeout: float = 30.0

    def _post(self, payload: dict) -> ServiceResult:
        if not self.endpoint:
            raise ProfessionalServiceError("unavailable", f"{self.service_name} endpoint is not configured")
        req = request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as resp:  # nosec - endpoint is explicit config
                body = json.loads(resp.read().decode("utf-8") or "{}")
                return ServiceResult(data=body, provenance={"service": self.service_name, "endpoint": self.endpoint})
        except error.HTTPError as exc:
            category = "invalid_request" if 400 <= exc.code < 500 else "unavailable"
            raise ProfessionalServiceError(category, f"{self.service_name} HTTP {exc.code}") from exc
        except (error.URLError, TimeoutError) as exc:
            raise ProfessionalServiceError("unavailable", f"{self.service_name} unavailable: {exc}") from exc


class CairnKnowledgeAdapter(JsonHttpAdapter):
    def query(self, request: dict) -> ServiceResult:
        return self._post(request)


class DxReasoningAdapter(JsonHttpAdapter):
    def reason(self, request: dict) -> ServiceResult:
        return self._post(request)


class YishuTranslationAdapter(JsonHttpAdapter):
    def localize(self, request: dict) -> ServiceResult:
        return self._post(request)


class AudioPlatformAdapter(JsonHttpAdapter):
    def produce(self, request: dict) -> ServiceResult:
        return self._post(request)


class FormulaVisualAdapter(JsonHttpAdapter):
    def produce(self, request: dict) -> ServiceResult:
        return self._post(request)
