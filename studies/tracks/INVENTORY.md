# Listing audit before prefix acquisition

The inventory comprises **116 fresh codes and 11 repeated-site station-days**, 127 prefixes total. These counts come from the exposure column in [screening.json](screening.json). The subject line of commit `21cb2b2` incorrectly assumed that all twelve requested temporal files were listed. SPAB was absent from the ERGNSS directory for day 320 of 2024. The list itself follows the locked selection logic. No replacements were made.

| Service | Fresh codes | Temporal files |
|---|---:|---:|
| RGAPA | 12 | 0 |
| ERGNSS | 31 | 11 |
| ITACyL | 35 | 0 |
| ISPRA | 24 | 0 |
| GRAFCAN | 14 | 0 |

An additional five GRAFCAN site directories returned HTTP 404 for day 271 of 2026. All five failures are in [inventory.json](inventory.json). Only directory metadata was consulted in this phase.
