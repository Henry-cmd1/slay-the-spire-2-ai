# DAgger card-reward labels (ROG + Mac)
Script: `simulator/dagger_labels.py` (main). Seeds `DG00000..DG00511`; ROG takes index%4 in {0,1,2} (`--mod 4 --rems 0,1,2`), Mac takes index%4==3 (`--mod 4 --rems 3`).
Mac: `python simulator/dagger_labels.py --start 0 --count 512 --mod 4 --rems 3 --workers N --out .data/dagger/labels_mac.jsonl` (resumable; keeps going where it stopped).
Row per champion card-reward screen (Acts 1-2, first 8): `seed, index, act, floor, row, options, default, results, stamp`. `row` = what the student sees (deck [[id,count,up]], relics, hp, max_hp, gold, act, global floor); `options` = card ids + `SKIP`; `default` = champion's pick (index into options);
`results[k]` = {score (compare.game_score of the whole game), acts, status, entry (Act 2 boss entry or null)} for option k with the champion continuing, same seed and same earlier picks; the default's result is the champion run itself. One sample per option (the game is deterministic for fixed actions); `stamp` = runner stamp + net id: only merge rows with the same stamp.
Merge = concatenate by (seed, index). Labels are for the student's lambda prior; grading is the whole game on MEV seeds, never DG seeds.
