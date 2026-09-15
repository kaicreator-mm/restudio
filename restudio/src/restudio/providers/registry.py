"""Provider registry.

DESIGN DECISION (intentional, do not "improve" into a plugin framework):

    This is a SIMPLE EXPLICIT LOOKUP. Registering a provider = adding one line to
    the dict below. There is NO dynamic import scanning, NO entry-point discovery,
    NO plugin auto-loading. That machinery is a V1+ concern (provider registry +
    dynamic loading is explicitly deferred in the PRD). For MVP, a dict is correct.

To add a provider:
  1. Implement the interface in providers/<stage>/<name>.py
  2. Add one line to the matching map here.
That's it.
"""

from __future__ import annotations

from restudio.interfaces.t2t import T2TProvider
from restudio.interfaces.t2x import T2XProvider
from restudio.interfaces.x2t import X2TProvider

# --- X2T ---------------------------------------------------------------
from restudio.providers.x2t.faster_whisper import FasterWhisperX2T
from restudio.providers.x2t.image_ocr import ImageOcrX2T
from restudio.providers.x2t.mock import MockX2T
from restudio.providers.x2t.multimodal_llm import MultimodalLLMX2T
from restudio.providers.x2t.text_input import TextInputX2T

# --- T2T ---------------------------------------------------------------
from restudio.providers.t2t.llm import LLMT2T
from restudio.providers.t2t.mock import MockT2T
from restudio.providers.t2t.quality_judge import QualityJudgeT2T

# --- T2X ---------------------------------------------------------------
from restudio.providers.t2x.ass_karaoke import AssKaraokeT2X
from restudio.providers.t2x.blog import BlogT2X
from restudio.providers.t2x.chapters import ChaptersT2X
from restudio.providers.t2x.dubbed_video import DubbedVideoT2X
from restudio.providers.t2x.highlights import HighlightsT2X
from restudio.providers.t2x.mock import MockT2X
from restudio.providers.t2x.show_notes import ShowNotesT2X
from restudio.providers.t2x.subtitle import SubtitleT2X

_X2T: dict[str, type[X2TProvider]] = {
    MockX2T.provider_id: MockX2T,
    FasterWhisperX2T.provider_id: FasterWhisperX2T,
    MultimodalLLMX2T.provider_id: MultimodalLLMX2T,
    TextInputX2T.provider_id: TextInputX2T,
    ImageOcrX2T.provider_id: ImageOcrX2T,
}

_T2T: dict[str, type[T2TProvider]] = {
    MockT2T.provider_id: MockT2T,
    LLMT2T.provider_id: LLMT2T,
    QualityJudgeT2T.provider_id: QualityJudgeT2T,
}

_T2X: dict[str, type[T2XProvider]] = {
    MockT2X.provider_id: MockT2X,
    AssKaraokeT2X.provider_id: AssKaraokeT2X,
    DubbedVideoT2X.provider_id: DubbedVideoT2X,
    HighlightsT2X.provider_id: HighlightsT2X,
    ShowNotesT2X.provider_id: ShowNotesT2X,
    SubtitleT2X.provider_id: SubtitleT2X,
    BlogT2X.provider_id: BlogT2X,
    ChaptersT2X.provider_id: ChaptersT2X,
}


def get_x2t(provider_id: str) -> X2TProvider:
    return _require(_X2T, provider_id, "x2t")()


def get_t2t(provider_id: str) -> T2TProvider:
    return _require(_T2T, provider_id, "t2t")()


def get_t2x(provider_id: str) -> T2XProvider:
    return _require(_T2X, provider_id, "t2x")()


def _require(table: dict, key: str, stage: str):
    if key not in table:
        raise KeyError(
            f"Unknown {stage} provider '{key}'. Known: {sorted(table)}. "
            f"Register it in providers/registry.py."
        )
    return table[key]


def list_providers() -> dict[str, list[str]]:
    """For the UI to populate provider dropdowns."""
    return {"x2t": sorted(_X2T), "t2t": sorted(_T2T), "t2x": sorted(_T2X)}
