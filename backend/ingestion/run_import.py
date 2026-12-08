"""Football data ingestion CLI.

Examples (inside the backend container, or via the `ingestion` compose profile)::

    python -m ingestion.run_import wikidata --min-sitelinks 30 --limit 10000   # everyone above the bar
    python -m ingestion.run_import wikidata --min-sitelinks 30 --limit 10000 --new-only   # newcomers only
    python -m ingestion.run_import wikidata --limit 1000 --with-wikipedia      # quota discovery (dev)
    python -m ingestion.run_import wikidata --incremental          # refresh changed players only
    python -m ingestion.run_import wikidata --resume <job-id>       # continue a failed job
    python -m ingestion.run_import wikidata --qids Q615,Q11571      # specific players
    python -m ingestion.run_import dump --path /data/latest-all.json.gz
    python -m ingestion.run_import export-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz
    python -m ingestion.run_import import-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz
    python -m ingestion.run_import features
    python -m ingestion.run_import report
    python -m ingestion.run_import status

Large imports never run inside an HTTP request: this is a separate process.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.redis import close_redis, init_redis
from app.db.session import dispose_engine, get_sessionmaker, init_engine
from app.models import IngestionJob
from app.services.football.features_builder import rebuild_features
from ingestion.extractors.wikidata_dump import extract_from_dump
from ingestion.jobs import JobTracker, get_source
from ingestion.pipeline import bump_features_version, finalize, run_wikidata_api_import, transform_and_load
from ingestion.reports import build_report, render_markdown, write_report
from ingestion.staging.snapshot import export_snapshot, import_snapshot
from ingestion.staging.store import StagingStore

log = get_logger("ingestion.cli")
DEFAULT_REPORT_DIR = Path("/database/documentation/reports")


def _report_dir(args: argparse.Namespace) -> Path | None:
    if args.no_report_file:
        return None
    path = Path(args.report_dir)
    return path if path.parent.exists() else None


async def _from_staging(source_code: str, job_type: str, params: dict, loader) -> dict:
    """Shared flow for dump/snapshot imports: stage via ``loader`` then transform/load/finalize."""
    async with get_sessionmaker()() as db:
        source = await get_source(db, source_code)
        job = await JobTracker.start(db, source_code, job_type, params)
        store = StagingStore(db, source.id, job.id)
        try:
            player_ids = await loader(store, job)
            await job.complete_stage("extract_players", qids=player_ids)
            stats = await transform_and_load(db, store, job, source.id, player_ids)
            await job.add_stats(load={"players_inserted": stats.players_inserted,
                                      "players_updated": stats.players_updated, "facts": stats.facts})
            await job.complete_stage("load")
            report = await finalize(db, job, with_wikipedia=False, client=None, report_dir=params.get("report_dir"))
            await job.finish("succeeded")
            return report
        except BaseException as exc:
            await db.rollback()
            await job.finish("failed", error=f"{type(exc).__name__}: {exc}"[:2000])
            raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="run_import", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report-dir", default=str(DEFAULT_REPORT_DIR))
    parser.add_argument("--no-report-file", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    wiki = sub.add_parser("wikidata", help="import players through the Wikidata API")
    wiki.add_argument("--limit", type=int, default=1000,
                      help="target number of players (with --min-sitelinks: an upper safety cap)")
    wiki.add_argument("--min-sitelinks", type=int,
                      help="import every footballer with at least this many Wikipedia sitelinks")
    wiki.add_argument("--new-only", action="store_true",
                      help="skip discovered players that are already staged or loaded")
    wiki.add_argument("--qids", help="comma-separated QIDs to import instead of discovery")
    wiki.add_argument("--refresh-days", type=float, default=7.0,
                      help="re-fetch staged records older than this (0 = always re-fetch)")
    wiki.add_argument("--with-wikipedia", action="store_true", help="also fetch Wikipedia lead sections")
    wiki.add_argument("--incremental", action="store_true",
                      help="re-check all known players and re-fetch only those whose revision changed")
    wiki.add_argument("--resume", type=uuid.UUID, help="resume a failed/interrupted job")

    dump = sub.add_parser("dump", help="import from a downloaded Wikidata JSON dump")
    dump.add_argument("--path", required=True, type=Path)
    dump.add_argument("--max-players", type=int)

    exp = sub.add_parser("export-snapshot", help="write staged Wikidata records to a .jsonl.gz snapshot")
    exp.add_argument("--path", required=True, type=Path)
    imp = sub.add_parser("import-snapshot", help="load a snapshot through the normal pipeline")
    imp.add_argument("--path", required=True, type=Path)

    sub.add_parser("features", help="recompute player features, eligibility and difficulty tiers")
    rep = sub.add_parser("report", help="print the data-quality report")
    rep.add_argument("--job", type=uuid.UUID)
    sub.add_parser("status", help="list recent ingestion jobs")
    return parser


async def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level, settings.json_logs)
    init_engine()
    init_redis()
    report_dir = _report_dir(args)
    try:
        if args.command == "wikidata":
            async with get_sessionmaker()() as db:
                report = await run_wikidata_api_import(
                    db, limit=args.limit, qids=[q.strip() for q in args.qids.split(",")] if args.qids else None,
                    refresh_days=args.refresh_days, with_wikipedia=args.with_wikipedia,
                    incremental=args.incremental, resume_job=args.resume, report_dir=report_dir,
                    min_sitelinks=args.min_sitelinks, new_only=args.new_only)
            print(render_markdown(report))
        elif args.command == "dump":
            async def stage_dump(store: StagingStore, job: JobTracker) -> list[str]:
                return await extract_from_dump(args.path, store, job, max_players=args.max_players)
            report = await _from_staging("wikidata", "wikidata_dump",
                                         {"path": str(args.path), "report_dir": report_dir}, stage_dump)
            print(render_markdown(report))
        elif args.command == "import-snapshot":
            async def stage_snapshot(store: StagingStore, _job: JobTracker) -> list[str]:
                return await import_snapshot(store, args.path)
            report = await _from_staging("wikidata", "snapshot",
                                         {"path": str(args.path), "report_dir": report_dir}, stage_snapshot)
            print(render_markdown(report))
        elif args.command == "export-snapshot":
            async with get_sessionmaker()() as db:
                source = await get_source(db, "wikidata")
                count = await export_snapshot(db, source.id, args.path)
            print(f"wrote {count} records to {args.path}")
        elif args.command == "features":
            async with get_sessionmaker()() as db:
                stats = await rebuild_features(db)
            await bump_features_version()
            print(f"players={stats.players} guessable={stats.eligible} daily_answers={stats.answerable} "
                  f"tiers={stats.tiers} bands={'rank' if stats.rank_bands else 'percentile'}")
        elif args.command == "report":
            async with get_sessionmaker()() as db:
                report = await build_report(db, args.job)
            if report_dir:
                write_report(report, report_dir)
            print(render_markdown(report))
        elif args.command == "status":
            async with get_sessionmaker()() as db:
                rows = (await db.execute(select(IngestionJob).order_by(IngestionJob.started_at.desc()).limit(15)))
                for job in rows.scalars():
                    print(f"{job.id}  {job.job_type:<14} {job.status:<10} started={job.started_at:%Y-%m-%d %H:%M}"
                          f"  stages={(job.checkpoint or {}).get('completed_stages', [])}"
                          + (f"  error={job.error_message[:80]}" if job.error_message else ""))
        return 0
    finally:
        await close_redis()
        await dispose_engine()


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
