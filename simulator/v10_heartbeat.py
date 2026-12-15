"""Keeps the monitor's heartbeat fresh while v10 work runs: every 5 minutes it writes jobs/worker.json with the
fields in .data/v10_status.json (step, round, pairs_labelled, heldout_hp_delta, ...) and publishes to live.
Update the fields with:  python simulator/v10_heartbeat.py --set step="round 2 labelling" round=2 pairs_labelled=1200
"""
import json
import pathlib
import sys
import time

STATUS = pathlib.Path(__file__).resolve().parent.parent / ".data" / "v10_status.json"


def read():
    try:
        return json.loads(STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main():
    if "--set" in sys.argv:
        data = read()
        for item in sys.argv[sys.argv.index("--set") + 1:]:
            k, _, v = item.partition("=")
            try:
                data[k] = json.loads(v)
            except ValueError:
                data[k] = v
        STATUS.write_text(json.dumps(data), encoding="utf-8")
        return
    import publish_live
    import worker
    while True:
        data = read()
        worker.heartbeat("training", model="v10-reranker", **data)
        try:
            publish_live.publish(min_interval=240)
        except Exception:
            pass
        time.sleep(300)


if __name__ == "__main__":
    main()
