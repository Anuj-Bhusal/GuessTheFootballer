# Football data ingestion

The `football` schema is filled by a separate command-line pipeline (`backend/ingestion`), never inside an HTTP request. It turns open data from **Wikidata** (facts, CC0) and, optionally, **Wikipedia** (lead sections, CC BY-SA) into normalised, provenance-tracked tables. A features step then builds the compact per-player view the games use.

## Sources and fair use

- Only official APIs and dumps are used. There is no HTML scraping and no crawling of third-party sites:
  - **Wikidata API** (`wbgetentities`) for player entities and the clubs, leagues, countries and trophies they reference.
  - **SPARQL** only to *discover* candidate player ids. `WIKIDATA_DISCOVERY_SPARQL_URL` can point at a faster Wikidata mirror such as QLever, or be left empty to use the official endpoint.
  - **Wikipedia API** for lead sections, when you pass `--with-wikipedia`.
  - **Wikidata JSON dumps**, for very large imports without API traffic.
- **Identify yourself.** Set `WIKIMEDIA_USER_AGENT` to a descriptive value that includes your contact details, as Wikimedia's [User-Agent policy](https://meta.wikimedia.org/wiki/User-Agent_policy) requires. The default contains a placeholder.
- **Be gentle.** Requests are paced by `INGESTION_REQUEST_DELAY_SECONDS` (1 s by default), batched, retried with backoff, and responses are cached during a run.
- **Licensing.** Wikidata is CC0. Wikipedia text is CC BY-SA: if you ever display Wikipedia text, show attribution. The site footer credits Wikidata and Wikipedia.
- **Images.** Commons file names and licence fields are stored, but no images are downloaded or shown.

## Pipeline

```
discover ─► extract players ─► extract references ─► transform + validate + load (batched)
        ─► resolve duplicates ─► (optional) Wikipedia enrichment ─► features ─► report
```

| Stage | What happens | Code |
|---|---|---|
| Discover | SPARQL finds association-football players (men and women) with enough sitelinks, the most-linked first, up to `--limit`. Sitelink counts also feed popularity and difficulty | `extractors/wikidata_api.py` |
| Extract | Raw entities are stored as-is in `football.source_records`: the staging layer | `extractors/`, `staging/store.py` |
| Transform | Wikidata claims are mapped to the model: names, birth (with precision), nationalities (citizenship P27 kept apart from sporting nationality P1532), positions, club spells with years and loans, national-team spells with caps and goals, trophies, status | `transformers/wikidata.py`, `transformers/mappings.py` |
| Validate | Impossible or inconsistent values (e.g. careers before birth, end before start) are dropped *per field*, and errors recorded in `ingestion_errors`; the rest of the record still loads | `validators/player.py` |
| Load | Idempotent upserts keyed by `external_ids` (QID → entity). Every scalar field records its provenance | `loaders/postgres.py` |
| Resolve | Exact duplicates (same normalised name, full birth date and a shared club) are auto-merged. Near-duplicates are only *flagged* in `player_merge_candidates` | `resolution.py` |
| Enrich | Wikipedia lead sections and titles | `enrichment/wikipedia.py` |
| Features | Rebuilds `player_features`, eligibility, popularity percentiles and difficulty tiers | `app/services/football/features_builder.py` |
| Report | Writes the data-quality report | `reports.py` |

**Jobs.** Every run is an `ingestion_jobs` row with a checkpoint per stage and per load batch, plus a heartbeat. A failed or interrupted run continues with `--resume <job-id>`, which skips finished stages and batches.

## Data rules

- **Unknown is not No.** A missing value stays `NULL`. Nothing is inferred from absence: "retired" is never guessed from age, and an empty trophy list does not mean "won nothing". The games answer `unknown` in these cases.
- **Partial dates** keep their precision (year-only, month or day). Questions like "born before 1990" use whatever precision exists.
- **History is time-bound.** Club names, league membership and competition names carry validity years, so a club that changed name or league is matched correctly.
- **Provenance.** `source_records`, `external_ids` and `player_field_provenance` record where every fact came from, so imports can be audited and re-processed.

## Commands

Run these inside the backend container (`make shell`), or through the Make targets:

```bash
python -m ingestion.run_import wikidata --limit 1000 --with-wikipedia   # first import
python -m ingestion.run_import wikidata --incremental                   # refresh changed players
python -m ingestion.run_import wikidata --resume <job-id>               # continue a failed job
python -m ingestion.run_import wikidata --qids Q615,Q11571              # specific players
python -m ingestion.run_import dump --path /data/latest-all.json.gz     # from a Wikidata dump
python -m ingestion.run_import export-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz
python -m ingestion.run_import import-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz
python -m ingestion.run_import features                                 # recompute features/eligibility/tiers
python -m ingestion.run_import report                                   # data-quality report
python -m ingestion.run_import status                                   # recent jobs
```

| Make target | Equivalent |
|---|---|
| `make ingest ARGS="--limit 1000 --with-wikipedia"` | `wikidata …` |
| `make ingest-incremental` | `wikidata --incremental` |
| `make features` / `make data-report` / `make data-status` | `features` / `report` / `status` |
| `make snapshot-export` / `make snapshot-import` | Snapshot to/from `database/seeds/` |
| `make prod-ingest ARGS="…"` | Any subcommand against production (see `DEPLOYMENT.md`) |

**Snapshots** are compressed JSON-lines files of the staged raw records.
- They let you rebuild an identical database without calling Wikidata again, e.g. on a new server or in CI.
- `import-snapshot` runs the normal transform → load → features pipeline.

## Recommended schedule

| When | What |
|---|---|
| First setup | `wikidata --limit 1000 --with-wikipedia` (or `import-snapshot`) |
| Weekly | `wikidata --incremental` re-checks every imported player and re-extracts those whose Wikidata entries changed |
| After changing difficulty bands or similarity settings | `features` |
| After each import | Read `database/documentation/reports/LATEST.md` |

**Stability guarantees:**
- A feature rebuild never changes a day that has already been chosen: the daily answer is stored in `daily_challenges`.
- Guesses keep the rank they were shown.

## Data-quality report

Each run writes `database/documentation/reports/data-quality-<timestamp>.md` and updates `LATEST.md`. The report covers:
- coverage per field (birth, nationality, position, club history, national team, awards, height, playing status, Wikipedia);
- eligible players by nationality continent;
- the size of each daily difficulty pool;
- recorded errors;
- pending merge candidates.

Example from the current development database:
- 1,150 players, 1,110 game-eligible (96.5%), 138 women;
- 98.4% with club history;
- average profile completeness 0.90.

## Adding a new data source

The pipeline is source-agnostic from staging onwards. To add a source, for example a licensed statistics feed:

1. **Check the terms first.** Use only sources whose licence and terms allow this use, through an official API or dump, and record the licence.
2. **Register it.** Add a `football.data_sources` row (`code`, `name`, `url`, `license`, `attribution`) in a new Alembic migration, as `0002` does for Wikidata and Wikipedia.
3. **Client** (`ingestion/sources/<code>/`):
   - an HTTP client with a descriptive User-Agent, request pacing, retries with backoff and caching;
   - credentials, if any, from environment variables only.
4. **Extractor:** write raw payloads to staging with `StagingStore.upsert(...)`, one `StagedRecord` per entity with its external id and revision. Staging gives you resume, incremental refresh (`fresh_ids`, `revisions`) and snapshots for free.
5. **Transformer:** map the payload to the normalised intermediate types (`NClub`, `NLeague`, player records…), keeping precision and unknowns. **Never invent values.** Report problems as `Issue`s rather than raising.
6. **Validate and load:**
   - Reuse `validators/player.py` and `loaders/postgres.py`.
   - Map ids through `external_ids` so the same real-world entity from two sources resolves to one row.
   - Record per-field provenance with the new source id.
7. **Conflicts:** decide the precedence between sources per field. The provenance table makes the decision auditable.
8. **CLI:** add a subcommand in `run_import.py` that runs the stages through `JobTracker`, so the job gets checkpoints and `--resume`.
9. **Test and report:**
   - Add unit tests for the transformer with a recorded payload fixture.
   - Run an import into a development database.
   - Review the data-quality report before using the source in production.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `429` / `503` from Wikidata | Increase `INGESTION_REQUEST_DELAY_SECONDS`, wait, then `--resume <job-id>` |
| SPARQL discovery times out | Keep `WIKIDATA_DISCOVERY_SPARQL_URL` pointed at a fast mirror, use `--qids`, or import from a dump |
| Daily challenge says no footballers are available | No eligible players yet: run an import, then `features` |
| Permission denied writing reports in production | See *Ingestion in production* in `DEPLOYMENT.md` (the container runs as uid 10001) |
