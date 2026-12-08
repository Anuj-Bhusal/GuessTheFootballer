# Football data quality report

Generated: 2026-12-08T21:43:42.901342+00:00 · job `d9bc83cd-38da-4736-be06-7b9f584cc905`

## Coverage

| Metric | Count | Share |
|---|---:|---:|
| Players (excluding merged duplicates) | 6392 | 100% |
| Game-eligible players | 6210 | 97.2% |
| Women players | 407 | 6.4% |
| With date/year of birth | 6345 | 99.3% |
| With nationality | 6392 | 100.0% |
| With position | 6319 | 98.9% |
| With club history | 6243 | 97.7% |
| With national-team history | 5944 | 93.0% |
| With individual awards | 367 | 5.7% |
| With birth country | 6389 | 100.0% |
| With height | 6053 | 94.7% |
| Playing status known | 2923 | 45.7% |
| With Wikipedia biography | 6376 | 99.7% |
| Merged duplicates | 0 | |
| Average profile completeness | 0.891 | |

Playing status: 1535 active, 1388 retired, 3469 unknown (unknown is never guessed from age).

## Reference entities

| Entity | Count |
|---|---:|
| countries | 317 |
| clubs | 4562 |
| leagues | 714 |
| national teams | 644 |
| trophies | 187 |
| club spells | 41979 |
| aliases | 20538 |
| pending merge candidates | 0 |

## Eligible players by nationality continent

| Continent | Players |
|---|---:|
| Europe | 3705 |
| Asia | 934 |
| South America | 855 |
| Africa | 477 |
| North America | 245 |
| Oceania | 195 |

## Daily difficulty pools

| Tier | Players |
|---|---:|
| easy | 186 |
| hard | 2888 |
| normal | 850 |

## Issues recorded by this job

| Stage | Severity | Code | Count |
|---|---|---|---:|
| transform | warning | career_start_too_early | 58 |
| transform | warning | spell_before_age_8 | 50 |
| transform | warning | non_football_team | 41 |
| transform | warning | unmapped_position | 11 |
| transform | warning | missing_team_entity | 8 |
| transform | warning | spell_end_before_start | 7 |
