"""``wikidata --new-only``: a scheduled run fetches only footballers that are not known yet."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IngestionJob
from ingestion import pipeline
from ingestion.jobs import get_source
from ingestion.run_import import build_parser
from ingestion.staging.store import StagedRecord, StagingStore


class _NoNetworkClient:
    """Stands in for WikidataClient: any network call fails the test."""

    requests_made = 0

    async def __aenter__(self) -> _NoNetworkClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"unexpected Wikidata call: {name}")


async def test_new_only_skips_known_players_and_fetches_nothing(db: AsyncSession, monkeypatch) -> None:
    source = await get_source(db, "wikidata")
    store = StagingStore(db, source.id, None)
    payload = {"id": "Q615", "labels": {"en": {"language": "en", "value": "Known Player"}}, "claims": {}}
    await store.upsert([StagedRecord("player", "Q615", payload, datetime.now(UTC), "1")])
    await db.commit()
    assert await pipeline.known_player_qids(db, store, source.id) == {"Q615"}

    async def fake_discover(client: Any, profiles: list, target: int) -> list[tuple[str, int]]:
        assert profiles[0].name == "global" and profiles[0].min_sitelinks == 30  # threshold strategy
        return [("Q615", 228)]

    monkeypatch.setattr(pipeline, "WikidataClient", _NoNetworkClient)
    monkeypatch.setattr(pipeline, "discover", fake_discover)
    await pipeline.run_wikidata_api_import(
        db, limit=10000, qids=None, refresh_days=7, with_wikipedia=False, incremental=False, resume_job=None,
        report_dir=None, min_sitelinks=30, new_only=True)

    job = (await db.execute(select(IngestionJob).order_by(IngestionJob.started_at.desc()))).scalars().first()
    assert job.status == "succeeded"
    assert job.checkpoint["qids"] == []  # the known player was dropped before extraction
    assert job.parameters["new_only"] is True and job.parameters["min_sitelinks"] == 30


def test_cli_accepts_threshold_options() -> None:
    args = build_parser().parse_args(["wikidata", "--min-sitelinks", "30", "--limit", "10000", "--new-only"])
    assert (args.min_sitelinks, args.limit, args.new_only, args.incremental) == (30, 10000, True, False)
    defaults = build_parser().parse_args(["wikidata"])
    assert (defaults.min_sitelinks, defaults.new_only) == (None, False)  # quota discovery, as before
