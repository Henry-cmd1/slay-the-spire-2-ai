# v11 prep: distillation work packages



## Work packages (owner; gate)
| # | Package | Owner | Gate |
|---|---|---|---|
| A | **Teacher wrapper**: runs SpireNet host on the pinned 0.114.0 copy, logs per decision: state (raw host encoding plus our re-encoding), action probabilities, value. Depends on D1 (PLAN.md): hash accepted, 100+100 games reproduce. | Windows host (via coordinator) | D1 passes |
| B | **Student architecture** (our entity transformer, size AD 6x256 first; sizing table in PLAN.md) with action-pointer scorer, separate combat/macro heads; pure PyTorch, config-driven, no machine paths. | planning writes spec; Windows host or cloud implements | forward/backward test, params and speed table |
| C | **Distillation data + trainer**: KL to teacher probabilities, value regression (HL-Gauss), top-player Codex macro decisions as extra targets, planner combat labels from our archive; held-out fights for D2. Sharded files, resumable. | cloud container (CPU smoke tests) then GPU | D2: within 5 points of teacher |

## Order


## Risks
Game licence on shared machines; actor CPU time dominates; different dll hash on Linux (Linux build of 0.115.0 or the same dll under Mono/dotnet: the speed thread's Linux runner decides); weights licence (private use only).


