# Move-set and order check: bloxodes vs monster book (A0)

Method (scripts inline in the Mac laptop thread, data `docs/data/wiki_notes/bloxodes_enemies.json` on branch `mac-wiki3`): for each of the 99 monsters present in both, every move id of the book is looked for by name in the wiki's move-pattern text.
**80 of 99 match completely** (every book move named in the wiki prose). The 19 flagged below are prose omissions or naming differences, listed for hand review; no case found where the wiki names a move the book lacks.
Order was spot-checked on the multi-step cases (Entomancer Bees > Spear > Pheromone Spit, Cubex Construct Charge Up > Repeater Blast x2 > Expel, Gremlin Merc Gimme > Double Smash > Hehe, Fuzzy Wurm Crawler Acid Goop > Inhale > Acid Goop, Calcified/Damp Cultist Incantation then Dark Strike forever): all agree with the book's follow chains. Random branches (Flyconid, Fogmog, Fossil Stalker) are only described loosely by the wiki, so the book's weights stay the authority.

## Flagged (book move not named in wiki text)

| Monster | Wiki pattern | Book moves not in text | Reading |
|---|---|---|---|
| Cubex Construct | Cycles through Charge Up, Repeater Blast twice, and Expel. | REPEATER_BLAST_MOVE_2 | numbered repeat / spawn state: prose omission |
| Fat Gremlin | Appears stunned after Gremlin Merc falls, wakes on its first turn, then flees on its next turn unless defeated. | SPAWNED_MOVE | numbered repeat / spawn state: prose omission |
| Fogmog | Opens with Illusory Spores, then uses Thwack before choosing Swipe or Headbutt; Swipe can repeat before Headbutt. | ILLUSION_MOVE, SWIPE_RANDOM_MOVE | numbered repeat / spawn state: prose omission |
| Fuzzy Wurm Crawler | Opens with Acid Goop, then gains Strength with Inhale and uses Acid Goop between later Inhales. | FIRST_ACID_GOOP | numbered repeat / spawn state: prose omission |
| Sneaky Gremlin | Appears stunned after Gremlin Merc falls, then uses Tackle every turn. | SPAWNED_MOVE | numbered repeat / spawn state: prose omission |
| Bygone Effigy | Cycles through Sleep, Wake and Slashes. | SLEEP_MOVE_2 | numbered repeat / spawn state: prose omission |
| Skulking Colony | Uses Zoom twice, then Inertia and Piercing Stabs before repeating the cycle. | ZOOM_MOVE_2 | numbered repeat / spawn state: prose omission |
| Wriggler | Its opening turn varies by encounter and lineup slot, then it alternates Nasty Bite and Wriggle. | SPAWNED_MOVE | numbered repeat / spawn state: prose omission |
| Bowlbug (Nectar) | Opens with Thrash, uses Buff to gain Strength, then repeats Thrash. | THRASH2_MOVE | numbered repeat / spawn state: prose omission |
| Hunter Killer | Opens with Tender, then uses Bite and three-hit Puncture in a changing pattern. | TENDERIZING_GOOP_MOVE | numbered repeat / spawn state: prose omission |
| Tough Egg | Uses Hatch; after the timer ends, it becomes a Hatchling. | NIBBLE_MOVE | numbered repeat / spawn state: prose omission |
| Tunneler | Cycles through Bite, Burrow and Attack from Below. | DIZZY_MOVE | wiki says Attack from Below; book has DIZZY_MOVE: check naming (likely the stun state after Burrow) |
| Entomancer | Starts with Beeeees!, then uses Spear! and Pheromone Spit in sequence; the spit grows its hive and Strength. | BEES_MOVE | Bees is the 'Beeeees!' opener: spelling only |
| The Insatiable | Opens with Liquify Ground, then cycles through Thrash, Lunging Bite, Salivate, and another Thrash. | THRASH_MOVE_2 | numbered repeat / spawn state: prose omission |
| Globe Head | Cycles through Shocking Slap, Channel Lightning and Galvanic Burst. | THUNDER_STRIKE | book THUNDER_STRIKE vs wiki Galvanic Burst: probably the same move, names differ |
| Slimed Berserker | Opens by adding Slimed to your deck, then uses attacks and debuffs, including Smother and Furious Pummeling. | LEECHING_HUG_MOVE | wiki omits Leeching Hug (a debuff plus buff, not an attack) |
| Turret Operator | Uses Unload! twice, then Reload before repeating the cycle. | UNLOAD_MOVE_2 | numbered repeat / spawn state: prose omission |
| Test Subject #C14 | Opens with Bite and Skull Bash. It repeats Multi-Claw after its early respawns; after the second, it cycles Lacerate, Big Pounce, and Burnin | PHASE3_LACERATE_MOVE | numbered repeat / spawn state: prose omission |
| Torch Head Amalgam | Opens with Strong Tackle on turn 1 for 26 damage (32 at Ascension 9). | TACKLE_2_MOVE, BEAM_MOVE, TACKLE_3_MOVE, TACKLE_4_MOVE | wiki lists only the opening 26 hit; later moves not described |
