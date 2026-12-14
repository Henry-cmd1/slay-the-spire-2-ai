# Training on a second computer

The MacBook stays the place where you watch and control training. A second computer (here, a Windows ROG laptop) only does the heavy computing. You never need to touch it after setup.

```
MacBook                                Google Drive                          ROG (on the shelf)
monitor page ── Start training ──► SpireAI/records/jobs/*.job.json ──► worker.py picks up the job
monitor page ◄── reads results ─── SpireAI/records/ (models, logs) ◄── train_v5.py writes results
code changes ── git push ──► GitHub ──────────────────────────────────► worker git-pulls before each generation
```

- **Code** travels through the GitHub repo. The worker pulls the latest code before every generation, so pushed changes take effect on their own.
- **Results** (models, checkpoints, run summaries, the training log, the worker's heartbeat) live in one Google Drive folder that both computers sync. Google Drive keeps a full copy on the Mac.
- **Control**: Start training on the Mac monitor leaves a small job file in that folder. The worker on the ROG runs it and writes its progress back. Stop after this generation leaves a stop file.

## One-time setup on the ROG

1. Install **Steam** and **Slay the Spire 2**. Start the game once, then close it.
2. Install **Git** (<https://git-scm.com/download/win>) and **Python 3.12** (<https://www.python.org/downloads/>; tick *Add python.exe to PATH*).
3. Install **Google Drive for desktop** and sign in. In its settings, choose *Mirror files* for My Drive. Create the folder `My Drive\SpireAI\records`. Drive usually shows My Drive as `G:\My Drive`.
4. Optional but recommended: install the **Claude desktop app** and turn on **Remote Control**, so Claude can fix problems on the ROG without you.
5. Open PowerShell and run:

   ```powershell
   cd $HOME
   git clone https://github.com/Henry-cmd1/slay-the-spire-2-ai.git
   cd slay-the-spire-2-ai
   powershell -ExecutionPolicy Bypass -File scripts\setup_rog.ps1 -Records "G:\My Drive\SpireAI\records"
   ```

   The script builds the game runner, runs a two-fight check, turns off sleep while plugged in, and registers a task that starts `simulator\worker.py` at every logon. If Steam is not in the default folder, add `-GameDir "D:\SteamLibrary\steamapps\common\Slay the Spire 2\data_sts2_windows_x86_64"`.
6. Leave the ROG plugged in and logged in. You can close the lid if Windows is set to do nothing on lid close (Settings, Power, Lid close action).

## One-time setup on the Mac

1. Install **Google Drive for desktop**, sign in with the same account, and choose *Mirror files*.
2. Tell Claude the Drive is installed. Claude will copy the current results into the shared folder and switch the monitor to remote mode, which amounts to:

   ```sh
   python3 scripts/use_shared_records.py "~/Library/CloudStorage/GoogleDrive-<you>/My Drive/SpireAI/records" --compute remote
   ```

   and then restarting `python3 dashboard/serve.py`.

After that, the monitor's training panel shows *Compute: <ROG name>*. Start training as usual.

## Notes

- The ROG has not been tested yet: the Windows build of the runner may need small fixes the first time. `setup_headless.py --allow-unverified` accepts a game assembly that differs from the verified Mac one.
- Per-run replays stay small: only 16 evaluation runs per checkpoint keep a turn-by-turn replay, and older replays are pruned.
- To go back to training on the Mac, set `"compute": "local"` in `config.json` (or delete it) and restart the monitor.
