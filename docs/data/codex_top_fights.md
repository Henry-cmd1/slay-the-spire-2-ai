# Top-player fight length and damage (658 runs of the A10 Ironclad top cohort)

Fight length is `turns_taken`; damage is HP lost in that room. `dmg%` is HP lost as % of max HP.

## By act and room type
| act / type | fights | turns mean (p50, p90) | HP lost mean | HP lost per turn | dmg% |
|---|---|---|---|---|---|
| act1_boss | 645 | 8.64 (8, 12) | 29.4 | 3.41 | 36.3% |
| act1_elite | 1719 | 5.32 (5, 8) | 17.1 | 3.22 | 21.3% |
| act1_monster | 3374 | 4.23 (4.0, 6) | 7.2 | 1.7 | 9.0% |
| act2_boss | 597 | 7.31 (7, 10) | 31.3 | 4.29 | 37.0% |
| act2_elite | 1516 | 4.8 (5.0, 7) | 19.3 | 4.03 | 23.0% |
| act2_monster | 2668 | 4.21 (4.0, 6) | 8.8 | 2.09 | 10.7% |
| act3_boss | 1142 | 7.64 (7.0, 11) | 29.0 | 3.79 | 32.9% |
| act3_elite | 1151 | 4.96 (5, 7) | 16.1 | 3.24 | 18.5% |
| act3_monster | 2310 | 4.02 (4.0, 6) | 8.4 | 2.09 | 9.9% |

## Bosses and elites, and common hallway encounters (n >= 15 / 40)
| encounter | fights | turns mean (p50, p90) | HP lost mean | HP lost per turn |
|---|---|---|---|---|
| act1_boss_ENCOUNTER.CEREMONIAL_BEAST_BOSS | 94 | 8.19 (8.0, 11) | 29.6 | 3.61 |
| act1_boss_ENCOUNTER.LAGAVULIN_MATRIARCH_BOSS | 113 | 8.38 (8, 11) | 24.3 | 2.9 |
| act1_boss_ENCOUNTER.SOUL_FYSH_BOSS | 106 | 9.47 (9.0, 12) | 29.6 | 3.13 |
| act1_boss_ENCOUNTER.THE_KIN_BOSS | 99 | 9.22 (9, 13) | 31.3 | 3.4 |
| act1_boss_ENCOUNTER.VANTOM_BOSS | 103 | 7.67 (7, 10) | 33.7 | 4.39 |
| act1_boss_ENCOUNTER.WATERFALL_GIANT_BOSS | 104 | 9.35 (10.0, 12) | 32.0 | 3.42 |
| act1_elite_ENCOUNTER.ACTSFROMTHEPAST-GREMLIN_NOB_ELITE | 26 | 3.46 (3.0, 4) | 14.7 | 4.26 |
| act1_elite_ENCOUNTER.ACTSFROMTHEPAST-LAGAVULIN_ELITE | 25 | 5.2 (5, 6) | 16 | 3.08 |
| act1_elite_ENCOUNTER.ACTSFROMTHEPAST-SENTRIES_ELITE | 26 | 6.5 (6.0, 9) | 14.7 | 2.26 |
| act1_elite_ENCOUNTER.BYGONE_EFFIGY_ELITE | 268 | 4.28 (4.0, 6) | 15.4 | 3.59 |
| act1_elite_ENCOUNTER.BYRDONIS_ELITE | 265 | 3.98 (4, 6) | 18.8 | 4.73 |
| act1_elite_ENCOUNTER.PHANTASMAL_GARDENERS_ELITE | 280 | 5.5 (5.5, 8) | 15.0 | 2.72 |
| act1_elite_ENCOUNTER.PHROG_PARASITE_ELITE | 275 | 6.38 (6, 9) | 14.5 | 2.28 |
| act1_elite_ENCOUNTER.SKULKING_COLONY_ELITE | 281 | 5.57 (5, 7) | 21.5 | 3.87 |
| act1_elite_ENCOUNTER.TERROR_EEL_ELITE | 273 | 6.19 (6, 8) | 18.2 | 2.93 |
| act1_monster_ENCOUNTER.CORPSE_SLUGS_NORMAL | 64 | 4.16 (4.0, 6) | 7.1 | 1.71 |
| act1_monster_ENCOUNTER.CORPSE_SLUGS_WEAK | 256 | 4.28 (4.0, 6) | 6.2 | 1.44 |
| act1_monster_ENCOUNTER.CUBEX_CONSTRUCT_NORMAL | 61 | 4.07 (4, 6) | 7.7 | 1.9 |
| act1_monster_ENCOUNTER.CULTISTS_NORMAL | 78 | 4.56 (4.0, 6) | 9.6 | 2.11 |
| act1_monster_ENCOUNTER.FLYCONID_NORMAL | 46 | 4.65 (4.0, 7) | 10.6 | 2.29 |
| act1_monster_ENCOUNTER.FOGMOG_NORMAL | 53 | 4.34 (4, 6) | 7.5 | 1.73 |
| act1_monster_ENCOUNTER.FOSSIL_STALKER_NORMAL | 62 | 3.5 (3.0, 5) | 9.8 | 2.8 |
| act1_monster_ENCOUNTER.FUZZY_WURM_CRAWLER_WEAK | 229 | 4.11 (4, 6) | 5 | 1.22 |
| act1_monster_ENCOUNTER.GREMLIN_MERC_NORMAL | 86 | 5.07 (5.0, 7) | 11.1 | 2.19 |
| act1_monster_ENCOUNTER.HAUNTED_SHIP_NORMAL | 57 | 4.4 (4, 6) | 8.2 | 1.87 |
| act1_monster_ENCOUNTER.INKLETS_NORMAL | 56 | 3.7 (4.0, 5) | 9.2 | 2.49 |
| act1_monster_ENCOUNTER.LIVING_FOG_NORMAL | 70 | 5.07 (5.0, 7) | 6.9 | 1.37 |
| act1_monster_ENCOUNTER.MAWLER_NORMAL | 64 | 4.02 (4.0, 5) | 7.2 | 1.79 |
| act1_monster_ENCOUNTER.NIBBITS_NORMAL | 60 | 4.92 (5.0, 6) | 11.2 | 2.29 |
| act1_monster_ENCOUNTER.NIBBITS_WEAK | 223 | 3.89 (4, 5) | 6.1 | 1.56 |
| act1_monster_ENCOUNTER.OVERGROWTH_CRAWLERS | 40 | 5.15 (5.0, 7) | 10.1 | 1.95 |
| act1_monster_ENCOUNTER.PUNCH_CONSTRUCT_NORMAL | 78 | 4.36 (4.0, 6) | 8.9 | 2.04 |
| act1_monster_ENCOUNTER.RUBY_RAIDERS_NORMAL | 57 | 3.95 (4, 5) | 11.2 | 2.84 |
| act1_monster_ENCOUNTER.SEAPUNK_NORMAL | 68 | 4.94 (5.0, 7) | 11.6 | 2.35 |
| act1_monster_ENCOUNTER.SEAPUNK_WEAK | 243 | 4.11 (4, 5) | 6.9 | 1.68 |
| act1_monster_ENCOUNTER.SEWER_CLAM_NORMAL | 76 | 4.63 (5.0, 7) | 6.0 | 1.3 |
| act1_monster_ENCOUNTER.SHRINKER_BEETLE_WEAK | 231 | 3.77 (4, 5) | 3.9 | 1.04 |
| act1_monster_ENCOUNTER.SLIMES_WEAK | 225 | 4.64 (5, 6) | 5.0 | 1.09 |
| act1_monster_ENCOUNTER.SLITHERING_STRANGLER_NORMAL | 47 | 4.43 (4, 6) | 7.6 | 1.71 |
| act1_monster_ENCOUNTER.SLUDGE_SPINNER_WEAK | 243 | 4.06 (4, 6) | 7.1 | 1.76 |
| act1_monster_ENCOUNTER.SNAPPING_JAXFRUIT_NORMAL | 55 | 4.29 (4, 6) | 12.1 | 2.82 |
| act1_monster_ENCOUNTER.TOADPOLES_WEAK | 241 | 4.47 (5, 6) | 6.8 | 1.51 |
| act1_monster_ENCOUNTER.TWO_TAILED_RATS_NORMAL | 67 | 3.96 (4, 6) | 8.0 | 2.02 |
| act1_monster_ENCOUNTER.VINE_SHAMBLER_NORMAL | 56 | 4.11 (4.0, 5) | 11.9 | 2.9 |
| act2_boss_ENCOUNTER.KAISER_CRAB_BOSS | 175 | 7.5 (8, 10) | 35.4 | 4.72 |
| act2_boss_ENCOUNTER.KNOWLEDGE_DEMON_BOSS | 208 | 7.24 (7.0, 10) | 29.4 | 4.07 |
| act2_boss_ENCOUNTER.THE_INSATIABLE_BOSS | 192 | 7.29 (7.0, 10) | 30.7 | 4.21 |
| act2_elite_ENCOUNTER.ACTSFROMTHEPAST-BOOK_OF_STABBING_ELITE | 22 | 4.23 (4.0, 5) | 15.4 | 3.63 |
| act2_elite_ENCOUNTER.ACTSFROMTHEPAST-GREMLIN_LEADER_ELITE | 23 | 5.13 (5, 7) | 16.2 | 3.16 |
| act2_elite_ENCOUNTER.ACTSFROMTHEPAST-SLAVERS_ELITE | 22 | 4.14 (4.0, 6) | 14.3 | 3.45 |
| act2_elite_ENCOUNTER.DECIMILLIPEDE_ELITE | 490 | 4.54 (4.0, 7) | 20.3 | 4.48 |
| act2_elite_ENCOUNTER.ENTOMANCER_ELITE | 484 | 5.07 (5.0, 7) | 17.3 | 3.41 |
| act2_elite_ENCOUNTER.INFESTED_PRISMS_ELITE | 475 | 4.83 (5, 7) | 20.9 | 4.34 |
| act2_monster_ENCOUNTER.BOWLBUGS_NORMAL | 124 | 4.09 (4.0, 6) | 8.8 | 2.15 |
| act2_monster_ENCOUNTER.BOWLBUGS_WEAK | 309 | 3.47 (3, 5) | 7.1 | 2.05 |
| act2_monster_ENCOUNTER.CHOMPERS_NORMAL | 158 | 4.94 (5.0, 7) | 11.7 | 2.36 |
| act2_monster_ENCOUNTER.EXOSKELETONS_NORMAL | 142 | 4.11 (4.0, 6) | 9.0 | 2.18 |
| act2_monster_ENCOUNTER.EXOSKELETONS_WEAK | 288 | 4.02 (4.0, 6) | 6.0 | 1.5 |
| act2_monster_ENCOUNTER.HUNTER_KILLER_NORMAL | 137 | 4.27 (4, 6) | 12.6 | 2.95 |
| act2_monster_ENCOUNTER.LOUSE_PROGENITOR_NORMAL | 143 | 4.76 (5, 6) | 9.8 | 2.06 |
| act2_monster_ENCOUNTER.MYTES_NORMAL | 143 | 4.35 (4, 6) | 8.7 | 2.0 |
| act2_monster_ENCOUNTER.OVICOPTER_NORMAL | 128 | 4.26 (4.0, 6) | 9.3 | 2.17 |
| act2_monster_ENCOUNTER.SLUMBERING_BEETLE_NORMAL | 101 | 5.56 (5, 7) | 11.6 | 2.08 |
| act2_monster_ENCOUNTER.SPINY_TOAD_NORMAL | 146 | 4.37 (4.0, 7) | 10.0 | 2.28 |
| act2_monster_ENCOUNTER.THE_OBSCURA_NORMAL | 144 | 4.53 (4.0, 7) | 8.7 | 1.92 |
| act2_monster_ENCOUNTER.THIEVING_HOPPER_WEAK | 304 | 3.88 (4.0, 5) | 9.7 | 2.5 |
| act2_monster_ENCOUNTER.TUNNELER_WEAK | 288 | 4.27 (4.0, 6) | 6.2 | 1.45 |
| act3_boss_ENCOUNTER.ACTSFROMTHEPAST-AWAKENED_ONE_BOSS | 23 | 6.39 (6, 8) | 23.3 | 3.65 |
| act3_boss_ENCOUNTER.ACTSFROMTHEPAST-DONU_AND_DECA_BOSS | 22 | 5.86 (6.0, 7) | 17.4 | 2.96 |
| act3_boss_ENCOUNTER.ACTSFROMTHEPAST-TIME_EATER_BOSS | 25 | 5.48 (5, 8) | 23.9 | 4.36 |
| act3_boss_ENCOUNTER.AEONGLASS_BOSS | 299 | 6.7 (7, 10) | 28.5 | 4.25 |
| act3_boss_ENCOUNTER.DOORMAKER_BOSS | 62 | 7.4 (7.0, 10) | 29.1 | 3.93 |
| act3_boss_ENCOUNTER.QUEEN_BOSS | 337 | 7.43 (7, 12) | 30.5 | 4.11 |
| act3_boss_ENCOUNTER.TEST_SUBJECT_BOSS | 374 | 8.94 (9.0, 13) | 29.3 | 3.28 |
| act3_elite_ENCOUNTER.ACTSFROMTHEPAST-GIANT_HEAD_ELITE | 34 | 4.47 (5.0, 6) | 9.2 | 2.05 |
| act3_elite_ENCOUNTER.ACTSFROMTHEPAST-NEMESIS_ELITE | 32 | 4.12 (4.0, 5) | 10.9 | 2.65 |
| act3_elite_ENCOUNTER.ACTSFROMTHEPAST-REPTOMANCER_ELITE | 32 | 3.91 (4.0, 6) | 12.4 | 3.18 |
| act3_elite_ENCOUNTER.KNIGHTS_ELITE | 350 | 4.53 (4.0, 7) | 15.8 | 3.5 |
| act3_elite_ENCOUNTER.MECHA_KNIGHT_ELITE | 362 | 6.02 (6.0, 9) | 17.8 | 2.96 |
| act3_elite_ENCOUNTER.SOUL_NEXUS_ELITE | 341 | 4.49 (4, 7) | 16 | 3.56 |
| act3_monster_ENCOUNTER.AXEBOTS_NORMAL | 125 | 5.95 (6, 8) | 13.0 | 2.18 |
| act3_monster_ENCOUNTER.CONSTRUCT_MENAGERIE_NORMAL | 125 | 4.11 (4, 6) | 10.2 | 2.48 |
| act3_monster_ENCOUNTER.DEVOTED_SCULPTOR_WEAK | 367 | 3.78 (4, 6) | 7.1 | 1.89 |
| act3_monster_ENCOUNTER.FABRICATOR_NORMAL | 122 | 4.02 (4.0, 6) | 8.1 | 2.01 |
| act3_monster_ENCOUNTER.FROG_KNIGHT_NORMAL | 130 | 5.14 (5.0, 8) | 10.0 | 1.94 |
| act3_monster_ENCOUNTER.GLOBE_HEAD_NORMAL | 135 | 3.91 (4, 6) | 9.1 | 2.33 |
| act3_monster_ENCOUNTER.OWL_MAGISTRATE_NORMAL | 121 | 5.2 (5, 7) | 11.9 | 2.3 |
| act3_monster_ENCOUNTER.SCROLLS_OF_BITING_NORMAL | 107 | 3.11 (3, 4) | 6.5 | 2.08 |
| act3_monster_ENCOUNTER.SCROLLS_OF_BITING_WEAK | 376 | 2.88 (3.0, 4) | 5.1 | 1.79 |
| act3_monster_ENCOUNTER.SLIMED_BERSERKER_NORMAL | 106 | 6.07 (6.0, 9) | 9.3 | 1.53 |
| act3_monster_ENCOUNTER.THE_LOST_AND_FORGOTTEN_NORMAL | 113 | 4.68 (5, 7) | 10.6 | 2.27 |
| act3_monster_ENCOUNTER.TURRET_OPERATOR_WEAK | 346 | 3.64 (4.0, 5) | 8.8 | 2.43 |

Note: act 3 boss count exceeds the run count because the boss floor can hold more than one room (multi-part boss); per-room numbers, not per-floor. No block-density number yet: it needs per-card block values from the game book (docs/specs/game_book.md), which is not extracted yet.
