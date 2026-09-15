"""Shared singletons. Simple module-level instances are fine for a local single-user MVP."""

from __future__ import annotations

from restudio.glossary.store import GlossaryStore
from restudio.pipeline.orchestrator import Orchestrator
from restudio.pipeline.run_manager import RunManager
from restudio.pipeline_templates.store import PipelineTemplateStore
from restudio.projects.store import ProjectStore
from restudio.voices.store import VoiceAssetStore
from restudio.vnext.store import VNextStore

projects = ProjectStore()
glossaries = GlossaryStore()
pipeline_templates = PipelineTemplateStore()
voices = VoiceAssetStore()
vnext_store = VNextStore()
orchestrator = Orchestrator(projects, glossaries, voices, vnext_store)
run_manager = RunManager(orchestrator)
