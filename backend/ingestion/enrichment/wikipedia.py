"""Optional enrichment: English Wikipedia lead section as a player biography.

The text is shown only to a player who *selected* that footballer in multiplayer, to help
them answer free-text questions. Attribution: Wikipedia, CC BY-SA 4.0 (recorded as the
field's provenance source).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models import Player, PlayerFieldProvenance
from ingestion.jobs import get_source
from ingestion.sources.wikidata.client import WikidataClient

log = get_logger("ingestion.wikipedia")
BATCH = 20
MAX_BIOGRAPHY_CHARS = 3000


async def enrich_biographies(db: AsyncSession, client: WikidataClient, *, refresh: bool = False,
                             limit: int | None = None) -> int:
    source = await get_source(db, "wikipedia")
    stmt = select(Player.id, Player.wikipedia_title).where(Player.wikipedia_title.isnot(None),
                                                           Player.merged_into_id.is_(None))
    if not refresh:
        stmt = stmt.where(Player.biography.is_(None))
    if limit:
        stmt = stmt.limit(limit)
    rows = (await db.execute(stmt)).all()
    updated = 0
    for i in range(0, len(rows), BATCH):
        batch = rows[i:i + BATCH]
        extracts = await client.wikipedia_extracts([r.wikipedia_title for r in batch])
        now = datetime.now(UTC)
        for row in batch:
            extract = (extracts.get(row.wikipedia_title) or "").strip()
            if not extract:
                continue
            biography = extract[:MAX_BIOGRAPHY_CHARS]
            await db.execute(update(Player).where(Player.id == row.id).values(biography=biography))
            stmt = pg_insert(PlayerFieldProvenance).values(
                player_id=row.id, field_name="biography", source_id=source.id, value_repr=row.wikipedia_title,
                retrieved_at=now, confidence=1.0)
            stmt = stmt.on_conflict_do_update(
                index_elements=["player_id", "field_name", "source_id"],
                set_={"retrieved_at": now, "value_repr": row.wikipedia_title})
            await db.execute(stmt)
            updated += 1
        await db.commit()
        log.info("wikipedia_progress", done=min(i + BATCH, len(rows)), total=len(rows))
    return updated
