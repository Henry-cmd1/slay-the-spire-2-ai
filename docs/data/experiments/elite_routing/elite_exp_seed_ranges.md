# Elite experiment seed ranges (Mac)
No Windows host assignment found on main at 12:22Z. The Mac claims seeds **MEX0000-MEX0511** (prefix MEX, disjoint from MEV/MEW) for arms, all arms on the same seeds (paired), runner 6bcc0acfe16b, override d86730ab24a2b73b, champion.json 3a26d93991e8a0a6, net 3c133258bb89:
- **E0** `{}` (champion = avoid_elites 1 from the override)
- **E1** `{"avoid_elites":1,"avoid_from_act":2}` (fight Act 1 elites, avoid Act 2+)
- **E3** `{"avoid_elites":0,"elite_hp_fraction":0.6}` (fight all elites at HP >= 60%)
- **E2** not run on the Mac: needs the matchup model's predicted death.
Results: `mac-results:elite_exp/`.
