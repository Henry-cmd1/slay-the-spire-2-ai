# SpireNet build check (step 1 of docs/RESEARCH_SPIRENET.md), Mac laptop, 2026-12-15

**Result: the build does not match. Stopped after step 1 (nothing cloned, built or run).**

| | Game version | `sts2.dll` SHA-256 |
|---|---|---|
| Our Mac laptop install (Steam `release_info.json`: commit cc1f9462, 2026-11-13) | **v0.111.1** | `0dba5816282c6483d9305032acbe1a9be1e5e31b505421834ef7d1e786c19abf` (9,756,160 bytes; equals `GAME_SHA256` in `simulator/setup_headless.py`) |
| SpireNet v2.0, v2.1, v2.2 weights (README, "host refuses any other build") | v0.114.0 | `ddceb87905b6096deb7be975922e24a53992453675df26df545b1c46b1826c5d` |
| SpireNet v1.0 / v1.1 weights | v0.113.1 | not listed in the README text read |
| SpireAdvisor (per `docs/RESEARCH_SPIRENET.md`) | v0.115.0 / v0.114.0 | not read |

- Newest SpireNet release is **v2.2 (2026-12-04)**, still for **v0.114.0** (Ironclad file `IRONCLAD-s49r4-h18-v97070-ema.pt`, all six characters, "1207 control module" weights, needs SpireAdvisor v1.7.2+). No release for v0.115.0 exists.
- Our build is three versions older than the one the weights need, so their host would refuse it. The top-player Codex runs we study are v0.111.0 builds, consistent with our install.
- Not checked: the Windows host's dll hash. Its `setup.sha256` check against the same `GAME_SHA256` would show whether it matches the Mac; the Windows install may differ.
- Options (each needs the maintainer): update the Steam game to v0.114.0 or later on a spare copy (a depot download of the matching build is the README's own suggestion), or stay on v0.111.1 and treat their weights as a design reference only. A game update changes our runner's behaviour and invalidates the saved bench and gate results, so it should not be done casually on a machine that is training.
- Running their weights also means downloading and executing third-party binaries and code (SpireHost, PyTorch weights); I have not done that and will not without the maintainer's say-so.
