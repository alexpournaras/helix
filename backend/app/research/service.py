"""The research worker inside the API server (PLAN B11, B13).

One `ResearchService` per process: the research database, the settings store, the probe store and the worker
(with the OS instance lock, so a second server process serves the API but runs no tasks). The worker's model
context is built from the saved settings; `refresh()` rebuilds it after a settings change. Each investigation
still runs on its own `settings_snapshot`.

Tests build a service on a temp folder with `providers=` (fake providers) and `start_worker=False`, then drive
the worker themselves.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable

from app.config import settings as app_settings

from . import llm, preflight
from .db import ResearchDB
from .lock import InstanceLock
from .prices import PriceTable
from .providers import default_providers
from .ratelimit import Limiters
from .runner import Worker
from .settings import ResearchSettings, SettingsStore

log = logging.getLogger("helix.research")


class ResearchService:
    def __init__(self, data_dir: Path | None = None, *, providers: dict[str, Any] | None = None,
                 pipeline_factory: Callable | None = None, use_lock: bool = True):
        self.data_dir = Path(data_dir or app_settings.data_dir)
        self.db = ResearchDB(self.data_dir / "research.sqlite3")
        self.db.init()
        self.store = SettingsStore(self.data_dir / "research.json")
        self.probes = preflight.ProbeStore(self.data_dir / "research_probes.json")
        self._fixed_providers = providers
        if pipeline_factory is None:
            from .steps import build_pipeline
            pipeline_factory = build_pipeline
        self.pipeline_factory = pipeline_factory
        self.settings = self.store.load()
        self.context = self._context(self.settings)
        self.pipeline, _ = pipeline_factory(self.context)
        self.worker = Worker(self.db, self.pipeline, services=self.context,
                             lock=InstanceLock(self.data_dir / "research.lock") if use_lock else None)

    # ---------- context ----------

    def providers_for(self, settings: ResearchSettings) -> dict[str, Any]:
        return self._fixed_providers if self._fixed_providers is not None else default_providers(settings)

    def _context(self, settings: ResearchSettings) -> llm.CallContext:
        return llm.CallContext(db=self.db, settings=settings, providers=self.providers_for(settings),
                               limiters=Limiters({}), prices=PriceTable())

    def refresh(self) -> ResearchSettings:
        """Reload the saved settings into the worker's context (after PUT /settings or a reset)."""
        self.settings = self.store.load()
        fresh = self._context(self.settings)
        self.context.settings = fresh.settings
        self.context.providers = fresh.providers
        return self.settings

    # ---------- lifecycle ----------

    async def start(self) -> bool:
        started = await self.worker.start()
        if not started:
            log.warning("Research worker not running in this process (another one holds the lock).")
        return started

    async def stop(self) -> None:
        if self.worker.enabled:
            await self.worker.stop()

    @property
    def machine(self):
        return self.worker.machine

    def preflight(self, *, synthetic: bool) -> preflight.Preflight:
        return preflight.run(self.settings, self.context.providers, self.probes, synthetic=synthetic,
                             require_probes=False)


_service: ResearchService | None = None


def get_service() -> ResearchService:
    """The process's service (created on first use; the app lifespan starts its worker)."""
    global _service
    if _service is None:
        _service = ResearchService()
    return _service


def set_service(service: ResearchService | None) -> None:
    """Tests: use this service instead of the default one."""
    global _service
    _service = service
