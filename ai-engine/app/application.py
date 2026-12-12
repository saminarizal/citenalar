"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.academic_retrieval.cache import SearchCache
from app.academic_retrieval.orchestrator import SearchOrchestrator
from app.academic_retrieval.registry import ProviderRegistry
from app.api.v1 import journal_rank, paraphrase, providers, recommend, search, system, verification, zotero
from app.config.settings import EngineSettings
from app.core.security import LocalAuthMiddleware
from app.metadata_verification import MetadataVerifier
from app.model_management import ModelManager
from app.pipeline.jobs import VerificationManager
from app.recommendation import RecommendationManager


def create_app(
    settings: EngineSettings,
    token: str,
    allowed_hosts: Iterable[str],
    on_ready: Callable[[], None] | None = None,
    request_shutdown: Callable[[], None] | None = None,
    registry: ProviderRegistry | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        if on_ready is not None:
            on_ready()
        yield
        await app.state.search.aclose()
        await app.state.verify.aclose()
        await app.state.recommend.aclose()
        await app.state.providers.aclose()
        if app.state.cache is not None:
            app.state.cache.close()

    app = FastAPI(
        title="CiteNalar AI Engine",
        version=__version__,
        lifespan=lifespan,
        # Dokumentasi interaktif dimatikan: API hanya untuk Desktop lokal.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
    app.state.request_shutdown = request_shutdown or (lambda: None)
    app.state.providers = registry or ProviderRegistry()
    app.state.cache = SearchCache(settings.data_dir / "engine.db", settings.cache_ttl_hours)
    app.state.search = SearchOrchestrator(app.state.providers, app.state.cache)
    app.state.models = ModelManager(settings.data_dir)
    app.state.verify = VerificationManager(lambda: MetadataVerifier(app.state.providers), app.state.models)
    app.state.recommend = RecommendationManager(app.state.models, lambda: app.state.providers)
    app.state.background = set()
    app.add_middleware(LocalAuthMiddleware, token=token, allowed_hosts=allowed_hosts)
    app.include_router(system.router)
    app.include_router(providers.router)
    app.include_router(search.router)
    app.include_router(verification.router)
    app.include_router(recommend.router)
    app.include_router(zotero.router)
    app.include_router(paraphrase.router)
    app.include_router(journal_rank.router)
    return app
