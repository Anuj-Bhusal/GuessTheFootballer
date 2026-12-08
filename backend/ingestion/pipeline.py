"""Orchestration of ingestion stages with checkpoint/resume.

Stages: discover -> extract players -> extract references -> transform/validate/load (batched)
-> resolve duplicates -> (optional) Wikipedia enrichment -> features -> report.
Each completed stage is recorded in the job checkpoint; ``--resume`` skips finished stages
and finished load batches.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.bulk import chunks
from app.db.redis import get_redis_client
from app.models import ExternalId
from app.services.football.features_builder import rebuild_features
from ingestion.enrichment.wikipedia import enrich_biographies
from ingestion.extractors.wikidata_api import WikidataApiExtractor, load_closure
from ingestion.jobs import JobTracker, get_source
from ingestion.loaders.postgres import LoadStats, WikidataLoader
from ingestion.reports import build_report, write_report
from ingestion.resolution import resolve_duplicates
from ingestion.sources.wikidata.client import WikidataClient
from ingestion.sources.wikidata.discovery import default_profiles, discover, threshold_profiles
from ingestion.staging.store import StagingStore
from ingestion.transformers.wikidata import WikidataTransformer
from ingestion.validators.player import validate_player

log = get_logger("ingestion.pipeline")
FEATURES_VERSION_KEY = "football:features_version"
LOAD_BATCH = 400


async def bump_features_version() -> None:
    """Tell running API/worker processes to reload their in-memory feature cache."""
    try:
        await get_redis_client().incr(FEATURES_VERSION_KEY)
    except Exception as exc:  # noqa: BLE001 - Redis is optional for offline imports
        log.warning("features_version_bump_failed", error_type=type(exc).__name__)


async def transform_and_load(db: AsyncSession, store: StagingStore, job: JobTracker, source_id: uuid.UUID,
                             player_qids: list[str]) -> LoadStats:
    loader = WikidataLoader(db, source_id)
    total = LoadStats()
    current_year = datetime.now(UTC).year
    ordered = sorted(set(player_qids))
    done_batches = int((job.job.checkpoint or {}).get("load_batches_done", 0))
    for index, batch in enumerate(chunks(ordered, LOAD_BATCH)):
        if index < done_batches:
            continue
        staged = await store.load("player", batch)
        payloads = {qid: value[1] for qid, value in staged.items()}
        items = await load_closure(store, payloads)
        result = WikidataTransformer(payloads, items, current_year=current_year).run()
        issues = [(i.record_ref, i.severity, i.code, i.message) for i in result.issues]
        for player in result.players.values():
            issues += [(i.record_ref, i.severity, i.code, i.message) for i in validate_player(player, current_year)]
        stats = await loader.load(result, {q: v[0] for q, v in staged.items()}, {q: v[2] for q, v in staged.items()})
        await store.mark("player", list(result.players), "loaded")
        rejected = set(payloads) - set(result.players)
        if rejected:
            await store.mark("player", list(rejected), "rejected")
        await job.record_issues("transform", issues)
        await db.commit()
        total.merge(stats)
        await job.checkpoint(load_batches_done=index + 1)
        log.info("load_batch", batch=index + 1, players=len(result.players), rejected=len(rejected))
    return total


async def prune_orphan_clubs(db: AsyncSession) -> int:
    """Delete clubs no player has a spell at.

    Clubs are only ever created from players' team memberships, so a club without spells is
    left over from an earlier import (e.g. an American football team that older rules stored
    as a club). Keeping it would offer it in the multiplayer club picker.
    """
    result = await db.execute(text(
        "DELETE FROM football.clubs c WHERE NOT EXISTS "
        "(SELECT 1 FROM football.player_club_history h WHERE h.club_id = c.id)"))
    await db.commit()
    return result.rowcount or 0


async def finalize(db: AsyncSession, job: JobTracker, *, with_wikipedia: bool, client: WikidataClient | None,
                   report_dir: Path | None) -> dict:
    if not job.done("prune"):
        await job.add_stats(orphan_clubs_removed=await prune_orphan_clubs(db))
        await job.complete_stage("prune")
    if not job.done("resolve"):
        resolution = await resolve_duplicates(db)
        await job.add_stats(duplicates_merged=resolution.merged, duplicates_flagged=resolution.flagged)
        await job.complete_stage("resolve")
    if with_wikipedia and client and not job.done("wikipedia"):
        enriched = await enrich_biographies(db, client)
        await job.add_stats(biographies=enriched)
        await job.complete_stage("wikipedia")
    if not job.done("features"):
        features = await rebuild_features(db)
        await job.add_stats(features={"players": features.players, "eligible": features.eligible,
                                      "answerable": features.answerable, "tiers": features.tiers,
                                      "rank_bands": features.rank_bands})
        await job.complete_stage("features")
        await bump_features_version()
    report = await build_report(db, job.id)
    if report_dir:
        path = write_report(report, report_dir)
        log.info("report_written", path=str(path))
    return report


async def known_player_qids(db: AsyncSession, store: StagingStore, source_id: uuid.UUID) -> set[str]:
    """QIDs already staged or loaded as players (``--new-only`` skips these)."""
    loaded = await db.execute(select(ExternalId.external_id).where(
        ExternalId.source_id == source_id, ExternalId.entity_type == "player"))
    return set(await store.all_ids("player")) | set(loaded.scalars())


async def run_wikidata_api_import(db: AsyncSession, *, limit: int, qids: list[str] | None, refresh_days: float,
                                  with_wikipedia: bool, incremental: bool, resume_job: uuid.UUID | None,
                                  report_dir: Path | None, min_sitelinks: int | None = None,
                                  new_only: bool = False) -> dict:
    """Discover, stage, transform and load footballers from the Wikidata API.

    ``min_sitelinks`` switches discovery to the threshold strategy (everyone at or above the
    bar, ``limit`` being a safety cap); ``new_only`` drops players that are already staged or
    loaded, so a scheduled run only fetches newcomers.
    """
    source = await get_source(db, "wikidata")
    if resume_job:
        job = await JobTracker.resume(db, resume_job)
    else:
        job = await JobTracker.start(db, "wikidata", "wikidata_api", {
            "limit": limit, "qids": qids, "refresh_days": refresh_days, "with_wikipedia": with_wikipedia,
            "incremental": incremental, "min_sitelinks": min_sitelinks, "new_only": new_only})
    store = StagingStore(db, source.id, job.id)
    refresh_after = timedelta(days=refresh_days) if refresh_days > 0 else None
    try:
        async with WikidataClient() as client:
            extractor = WikidataApiExtractor(client, store, job, refresh_after)
            if not job.done("discover"):
                if qids:
                    discovered = qids
                elif incremental:
                    discovered = await store.all_ids("player")
                else:
                    profiles = threshold_profiles(min_sitelinks, limit) if min_sitelinks else default_profiles(limit)
                    ranked = await discover(client, profiles, limit)
                    discovered = [qid for qid, _ in ranked]
                if new_only and not incremental:
                    known = await known_player_qids(db, store, source.id)
                    log.info("new_only", discovered=len(discovered), already_known=len(known & set(discovered)))
                    discovered = [q for q in discovered if q not in known]
                await job.complete_stage("discover", qids=discovered)
            discovered = list(job.job.checkpoint["qids"])
            log.info("discovered", players=len(discovered))

            if not job.done("extract_players"):
                if incremental:
                    await extractor.extract_changed_players(discovered)
                else:
                    await extractor.extract_players(discovered)
                await job.complete_stage("extract_players")
            # Canonical ids (redirects resolved) of the players that were actually staged.
            staged_ids = await store.all_ids("player")
            wanted = set(discovered)
            # With nothing discovered (e.g. --new-only found nobody new) there is nothing to transform.
            player_ids = ([q for q in staged_ids if q in wanted] or staged_ids) if discovered else []

            if not job.done("extract_items"):
                if player_ids:
                    await extractor.extract_closure(player_ids)
                await job.complete_stage("extract_items")
            if not job.done("load") and not player_ids:
                await job.complete_stage("load")
            if not job.done("load"):
                stats = await transform_and_load(db, store, job, source.id, player_ids)
                await job.add_stats(load={"players_inserted": stats.players_inserted,
                                          "players_updated": stats.players_updated, "clubs": stats.clubs,
                                          "countries": stats.countries, "leagues": stats.leagues,
                                          "national_teams": stats.national_teams, "trophies": stats.trophies,
                                          "facts": stats.facts})
                await job.complete_stage("load")
            report = await finalize(db, job, with_wikipedia=with_wikipedia, client=client, report_dir=report_dir)
            await job.add_stats(http_requests=client.requests_made)
        await job.finish("succeeded")
        return report
    except BaseException as exc:
        await db.rollback()
        await job.finish("failed", error=f"{type(exc).__name__}: {exc}"[:2000])
        raise
