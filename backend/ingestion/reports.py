"""Data-quality report for the football knowledge base."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

COVERAGE_SQL = """
SELECT
  count(*) FILTER (WHERE merged_into_id IS NULL)                                   AS players,
  count(*) FILTER (WHERE is_game_eligible)                                         AS eligible,
  count(*) FILTER (WHERE merged_into_id IS NOT NULL)                               AS merged,
  count(*) FILTER (WHERE gender = 'female')                                        AS women,
  count(*) FILTER (WHERE date_of_birth IS NOT NULL OR birth_year IS NOT NULL)      AS with_birth,
  count(*) FILTER (WHERE birth_country_id IS NOT NULL)                             AS with_birth_country,
  count(*) FILTER (WHERE height_cm IS NOT NULL)                                    AS with_height,
  count(*) FILTER (WHERE playing_status IS NOT NULL)                               AS with_status,
  count(*) FILTER (WHERE playing_status = 'active')                                AS active,
  count(*) FILTER (WHERE playing_status = 'retired')                               AS retired,
  count(*) FILTER (WHERE is_deceased)                                              AS deceased,
  count(*) FILTER (WHERE biography IS NOT NULL)                                    AS with_biography,
  round(avg(profile_completeness)::numeric, 3)                                     AS avg_completeness
FROM football.players
"""

FACT_SQL = """
SELECT
  (SELECT count(DISTINCT player_id) FROM football.player_nationalities)   AS with_nationality,
  (SELECT count(DISTINCT player_id) FROM football.player_positions)       AS with_position,
  (SELECT count(DISTINCT player_id) FROM football.player_club_history)    AS with_clubs,
  (SELECT count(DISTINCT player_id) FROM football.player_national_teams)  AS with_national_team,
  (SELECT count(DISTINCT player_id) FROM football.player_trophies)        AS with_awards,
  (SELECT count(*) FROM football.player_club_history)                     AS club_spells,
  (SELECT count(*) FROM football.player_aliases)                          AS aliases,
  (SELECT count(*) FROM football.countries)                               AS countries,
  (SELECT count(*) FROM football.clubs)                                   AS clubs,
  (SELECT count(*) FROM football.leagues)                                 AS leagues,
  (SELECT count(*) FROM football.national_teams)                          AS national_teams,
  (SELECT count(*) FROM football.trophies)                                AS trophies,
  (SELECT count(*) FROM football.player_merge_candidates WHERE status = 'pending') AS pending_merge_candidates
"""

CONTINENT_SQL = """
SELECT ct.name AS continent, count(DISTINCT pf.player_id) AS players
FROM football.player_features pf
JOIN football.continents ct ON ct.id = ANY(pf.continent_ids)
JOIN football.players p ON p.id = pf.player_id AND p.is_game_eligible
GROUP BY ct.name ORDER BY players DESC
"""

TIER_SQL = """
SELECT t AS tier, count(*) AS players FROM football.player_features, unnest(difficulty_tiers) AS t
GROUP BY t ORDER BY t
"""

ISSUES_SQL = """
SELECT stage, severity, code, count(*) AS n FROM football.ingestion_errors
WHERE job_id = :job GROUP BY stage, severity, code ORDER BY n DESC
"""


async def build_report(db: AsyncSession, job_id: uuid.UUID | None = None) -> dict[str, Any]:
    coverage = dict((await db.execute(text(COVERAGE_SQL))).mappings().one())
    facts = dict((await db.execute(text(FACT_SQL))).mappings().one())
    continents = [dict(r) for r in (await db.execute(text(CONTINENT_SQL))).mappings()]
    tiers = [dict(r) for r in (await db.execute(text(TIER_SQL))).mappings()]
    issues = [dict(r) for r in (await db.execute(text(ISSUES_SQL), {"job": job_id})).mappings()] if job_id else []
    return {"generated_at": datetime.now(UTC).isoformat(), "job_id": str(job_id) if job_id else None,
            "coverage": {k: (float(v) if hasattr(v, "is_finite") else v) for k, v in coverage.items()},
            "facts": facts, "continents": continents, "difficulty_tiers": tiers, "issues": issues}


def _pct(part: int, whole: int) -> str:
    return f"{(100 * part / whole):.1f}%" if whole else "n/a"


def render_markdown(report: dict[str, Any]) -> str:
    c, f = report["coverage"], report["facts"]
    total = c["players"] or 0
    lines = [
        "# Football data quality report", "",
        f"Generated: {report['generated_at']}" + (f" · job `{report['job_id']}`" if report["job_id"] else ""), "",
        "## Coverage", "", "| Metric | Count | Share |", "|---|---:|---:|",
        f"| Players (excluding merged duplicates) | {total} | 100% |",
        f"| Game-eligible players | {c['eligible']} | {_pct(c['eligible'], total)} |",
        f"| Women players | {c['women']} | {_pct(c['women'], total)} |",
        f"| With date/year of birth | {c['with_birth']} | {_pct(c['with_birth'], total)} |",
        f"| With nationality | {f['with_nationality']} | {_pct(f['with_nationality'], total)} |",
        f"| With position | {f['with_position']} | {_pct(f['with_position'], total)} |",
        f"| With club history | {f['with_clubs']} | {_pct(f['with_clubs'], total)} |",
        f"| With national-team history | {f['with_national_team']} | {_pct(f['with_national_team'], total)} |",
        f"| With individual awards | {f['with_awards']} | {_pct(f['with_awards'], total)} |",
        f"| With birth country | {c['with_birth_country']} | {_pct(c['with_birth_country'], total)} |",
        f"| With height | {c['with_height']} | {_pct(c['with_height'], total)} |",
        f"| Playing status known | {c['with_status']} | {_pct(c['with_status'], total)} |",
        f"| With Wikipedia biography | {c['with_biography']} | {_pct(c['with_biography'], total)} |",
        f"| Merged duplicates | {c['merged']} | |",
        f"| Average profile completeness | {c['avg_completeness']} | |", "",
        "Playing status: "
        f"{c['active']} active, {c['retired']} retired, {total - c['with_status']} unknown "
        "(unknown is never guessed from age).", "",
        "## Reference entities", "", "| Entity | Count |", "|---|---:|",
        *[f"| {k.replace('_', ' ')} | {f[k]} |" for k in ("countries", "clubs", "leagues", "national_teams",
                                                          "trophies", "club_spells", "aliases",
                                                          "pending_merge_candidates")],
        "", "## Eligible players by nationality continent", "", "| Continent | Players |", "|---|---:|",
        *[f"| {r['continent']} | {r['players']} |" for r in report["continents"]],
        "", "## Daily difficulty pools", "", "| Tier | Players |", "|---|---:|",
        *[f"| {r['tier']} | {r['players']} |" for r in report["difficulty_tiers"]],
    ]
    if report["issues"]:
        lines += ["", "## Issues recorded by this job", "", "| Stage | Severity | Code | Count |", "|---|---|---|---:|",
                  *[f"| {r['stage']} | {r['severity']} | {r['code']} | {r['n']} |" for r in report["issues"]]]
    return "\n".join(lines) + "\n"


def write_report(report: dict[str, Any], directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path = directory / f"data-quality-{stamp}.md"
    path.write_text(render_markdown(report), encoding="utf-8")
    (directory / "LATEST.md").write_text(render_markdown(report), encoding="utf-8")
    return path
