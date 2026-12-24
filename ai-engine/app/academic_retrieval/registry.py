"""Registry provider dalam proses engine (satu instance per provider)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import httpx

from app.academic_retrieval.http_client import RequestLog
from app.academic_retrieval.providers.base_provider import BaseAcademicProvider, ProviderCredentials
from app.academic_retrieval.providers.crossref_provider import CrossrefProvider
from app.academic_retrieval.providers.google_scholar_provider import (
    GoogleScholarProfileProvider,
    GoogleScholarProvider,
)
from app.academic_retrieval.providers.openalex_provider import OpenAlexProvider
from app.academic_retrieval.providers.pubmed_provider import PubMedProvider
from app.academic_retrieval.providers.scopus_provider import ScopusProvider
from app.academic_retrieval.providers.semantic_scholar_provider import SemanticScholarProvider
from app.academic_retrieval.providers.serpapi_scholar_provider import SerpApiScholarProvider


class ProviderRegistry:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.log = RequestLog()
        http_kwargs: dict[str, Any] = {"transport": transport, "log": self.log}
        providers: Iterable[BaseAcademicProvider] = [
            CrossrefProvider(**http_kwargs),
            OpenAlexProvider(**http_kwargs),
            PubMedProvider(**http_kwargs),
            SemanticScholarProvider(**http_kwargs),
            ScopusProvider(**http_kwargs),
            SerpApiScholarProvider(**http_kwargs),
            GoogleScholarProvider(),
            GoogleScholarProfileProvider(),
        ]
        self._providers = {p.id: p for p in providers}
        self._contact_email: str | None = None

    def all(self) -> list[BaseAcademicProvider]:
        return list(self._providers.values())

    def get(self, provider_id: str) -> BaseAcademicProvider | None:
        return self._providers.get(provider_id)

    def set_credentials(self, provider_id: str, api_key: str | None, insttoken: str | None) -> None:
        p = self._providers[provider_id]
        p.set_credentials(
            ProviderCredentials(
                api_key=api_key or None, insttoken=insttoken or None, contact_email=self._contact_email
            )
        )

    def set_contact_email(self, email: str | None) -> None:
        self._contact_email = email or None
        for p in self._providers.values():
            c = p.credentials
            p.set_credentials(
                ProviderCredentials(
                    api_key=c.api_key, insttoken=c.insttoken, contact_email=self._contact_email
                )
            )

    async def aclose(self) -> None:
        for p in self._providers.values():
            await p.aclose()
