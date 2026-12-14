"""Point this computer at a shared records folder (for example in Google Drive).

Copies the existing models, checkpoints and run summaries there (not the large
per-run replays), then writes config.json. On the Mac that watches results, use
--compute remote so Start training hands the job to the compute machine.

    python3 scripts/use_shared_records.py "~/Library/CloudStorage/GoogleDrive-.../My Drive/SpireAI/records" --compute remote
"""
import argparse
import json
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "records"
SKIP_FILES = {"trace.jsonl", "engine.log", "trainer.lock"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("records", help="Shared records folder.")
    parser.add_argument("--compute", choices=("local", "remote"), default="remote")
    parser.add_argument("--no-copy", action="store_true", help="Only write config.json.")
    args = parser.parse_args()
    target = Path(os.path.expanduser(args.records))
    target.mkdir(parents=True, exist_ok=True)
    if not args.no_copy and LOCAL.is_dir() and LOCAL.resolve() != target.resolve():
        copied = 0
        for source in LOCAL.rglob("*"):
            if source.is_dir() or source.name in SKIP_FILES:
                continue
            destination = target / source.relative_to(LOCAL)
            if destination.exists():
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied += 1
        print(f"Copied {copied} files to {target}")
    config_path = ROOT / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    config.update(records=str(target), compute=args.compute)
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    print(f"Wrote {config_path}. Restart dashboard/serve.py to use it.")


if __name__ == "__main__":
    main()
