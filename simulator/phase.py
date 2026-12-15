"""Set the phase the monitor shows: python simulator/phase.py "v10 parity" """
import sys
import worker

worker.heartbeat("training", model="v10-combat-net", step=" ".join(sys.argv[1:]) or "working")
import publish_live
print(publish_live.publish(min_interval=0))
