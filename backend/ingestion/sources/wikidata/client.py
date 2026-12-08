"""Polite Wikidata / WDQS / MediaWiki HTTP client.

* Batches entity fetches (50 ids per ``wbgetentities`` call) instead of one request per player.
* Sends a descriptive User-Agent (WIKIMEDIA_USER_AGENT) as required by Wikimedia policy.
* Read-only, so no ``maxlag`` (that is for editing bots); honours ``Retry-After`` and retries
  429/5xx with exponential backoff.
* Serialises requests with a configurable minimum delay between calls.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger("ingestion.wikidata")

ENTITY_BATCH_SIZE = 50
LANGUAGES = ("en", "mul", "es", "pt", "fr", "de", "it", "nl", "pl", "tr")


class WikidataError(RuntimeError):
    pass


class WikidataClient:
    def __init__(self, *, user_agent: str | None = None, delay_seconds: float | None = None,
                 transport: httpx.AsyncBaseTransport | None = None, max_retries: int = 6) -> None:
        settings = get_settings()
        self.api_url = settings.wikidata_api_url
        self.sparql_url = settings.wikidata_sparql_url
        self.discovery_sparql_url = settings.wikidata_discovery_sparql_url or settings.wikidata_sparql_url
        self.wikipedia_api_url = settings.wikipedia_api_url
        self.delay = settings.ingestion_request_delay_seconds if delay_seconds is None else delay_seconds
        self.max_retries = max_retries
        self._last_request = 0.0
        self._lock = asyncio.Lock()
        self._http = httpx.AsyncClient(
            headers={"User-Agent": user_agent or settings.wikimedia_user_agent, "Accept-Encoding": "gzip"},
            timeout=httpx.Timeout(90.0, connect=15.0),
            transport=transport,
            follow_redirects=True,
        )
        self.requests_made = 0

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> WikidataClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        backoff = 2.0
        for attempt in range(1, self.max_retries + 1):
            async with self._lock:
                wait = self.delay - (time.monotonic() - self._last_request)
                if wait > 0:
                    await asyncio.sleep(wait)
                self._last_request = time.monotonic()
            try:
                response = await self._http.request(method, url, **kwargs)
                self.requests_made += 1
            except httpx.TransportError as exc:
                log.warning("wikidata_transport_error", attempt=attempt, error_type=type(exc).__name__)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 120)
                continue

            if response.status_code in (429, 500, 502, 503, 504):
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else backoff
                log.warning("wikidata_retry", status=response.status_code, attempt=attempt, delay=delay)
                await asyncio.sleep(min(delay, 300))
                backoff = min(backoff * 2, 120)
                continue
            if response.status_code >= 400:
                raise WikidataError(f"HTTP {response.status_code} from {url}")

            # MediaWiki reports maxlag as HTTP 200 + error payload.
            if "json" in response.headers.get("content-type", ""):
                body = response.json()
                if isinstance(body, dict) and body.get("error", {}).get("code") == "maxlag":
                    delay = float(response.headers.get("Retry-After", "5"))
                    log.info("wikidata_maxlag", delay=delay)
                    await asyncio.sleep(delay)
                    continue
            return response
        raise WikidataError(f"giving up after {self.max_retries} attempts: {url}")

    async def sparql(self, query: str, *, discovery: bool = False) -> list[dict[str, Any]]:
        """Run a SPARQL query. ``discovery=True`` uses the (faster) discovery endpoint."""
        url = self.discovery_sparql_url if discovery else self.sparql_url
        response = await self._request(
            "POST", url, data={"query": query},
            headers={"Accept": "application/sparql-results+json"},
        )
        return response.json()["results"]["bindings"]

    async def get_entities(self, ids: Iterable[str]) -> dict[str, dict[str, Any]]:
        """Fetch full entity JSON for up to 50 ids. Returns {requested_id: entity}; missing ids are omitted."""
        id_list = list(dict.fromkeys(ids))
        if not id_list:
            return {}
        if len(id_list) > ENTITY_BATCH_SIZE:
            raise ValueError("at most 50 ids per call")
        params = {
            "action": "wbgetentities",
            "ids": "|".join(id_list),
            "props": "info|labels|aliases|descriptions|claims|sitelinks",
            "languages": "|".join(LANGUAGES),
            "format": "json",
            "formatversion": "2",
        }
        response = await self._request("POST", self.api_url, data=params)
        body = response.json()
        if "error" in body:
            raise WikidataError(f"wbgetentities error: {body['error'].get('code')}")
        entities = body.get("entities", {})
        return {qid: ent for qid, ent in entities.items() if "missing" not in ent}

    async def get_revisions(self, ids: Iterable[str]) -> dict[str, int]:
        """Cheap lastrevid lookup used by incremental updates."""
        id_list = list(dict.fromkeys(ids))
        params = {"action": "wbgetentities", "ids": "|".join(id_list), "props": "info", "format": "json",
                  "formatversion": "2"}
        response = await self._request("POST", self.api_url, data=params)
        entities = response.json().get("entities", {})
        return {qid: ent.get("lastrevid", 0) for qid, ent in entities.items() if "missing" not in ent}

    async def wikipedia_extracts(self, titles: list[str]) -> dict[str, str]:
        """Plain-text lead sections for up to 20 English Wikipedia titles."""
        if not titles:
            return {}
        params = {"action": "query", "prop": "extracts", "exintro": "1", "explaintext": "1",
                  "exlimit": "20", "titles": "|".join(titles), "format": "json", "formatversion": "2",
                  "redirects": "1"}
        response = await self._request("GET", self.wikipedia_api_url, params=params)
        query = response.json().get("query", {})
        redirects = {r["to"]: r["from"] for r in query.get("redirects", [])}
        normalized = {n["to"]: n["from"] for n in query.get("normalized", [])}
        out: dict[str, str] = {}
        for page in query.get("pages", []):
            title = page.get("title")
            extract = page.get("extract")
            if not title or not extract:
                continue
            original = redirects.get(title, title)
            original = normalized.get(original, original)
            out[original] = extract
        return out
