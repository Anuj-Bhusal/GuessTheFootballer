# Football data quality report

Generated: 2026-12-08T09:08:11.105516+00:00 · job `51433ab1-72ac-481f-9a55-4a48614ec761`

## Coverage

| Metric | Count | Share |
|---|---:|---:|
| Players (excluding merged duplicates) | 1150 | 100% |
| Game-eligible players | 1110 | 96.5% |
| Women players | 138 | 12.0% |
| With date/year of birth | 1145 | 99.6% |
| With nationality | 1150 | 100.0% |
| With position | 1121 | 97.5% |
| With club history | 1132 | 98.4% |
| With national-team history | 1107 | 96.3% |
| With individual awards | 199 | 17.3% |
| With birth country | 1150 | 100.0% |
| With height | 1099 | 95.6% |
| Playing status known | 548 | 47.7% |
| With Wikipedia biography | 1150 | 100.0% |
| Merged duplicates | 0 | |
| Average profile completeness | 0.903 | |

Playing status: 297 active, 251 retired, 602 unknown (unknown is never guessed from age).

## Reference entities

| Entity | Count |
|---|---:|
| countries | 216 |
| clubs | 1536 |
| leagues | 398 |
| national teams | 370 |
| trophies | 152 |
| club spells | 7243 |
| aliases | 4267 |
| pending merge candidates | 0 |

## Eligible players by nationality continent

| Continent | Players |
|---|---:|
| Europe | 626 |
| Asia | 224 |
| South America | 146 |
| Oceania | 56 |
| North America | 46 |
| Africa | 41 |

## Daily difficulty pools

| Tier | Players |
|---|---:|
| easy | 141 |
| hard | 792 |
| normal | 454 |

## Issues recorded by this job

| Stage | Severity | Code | Count |
|---|---|---|---:|
| transform | warning | spell_before_age_8 | 28 |
| transform | warning | career_start_too_early | 18 |
| transform | warning | unmapped_position | 5 |
| transform | warning | missing_team_entity | 3 |
| transform | warning | spell_end_before_start | 1 |
