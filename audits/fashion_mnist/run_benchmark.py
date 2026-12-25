"""LAB FILE. Starts the author's benchmark as its __main__ block does, stops it after
SECONDS, and reads its own log. The script never exits by itself: workers wait for jobs."""
import json
import re
import sys
import time

sys.path.insert(0, ".")
import benchmark.runner as r
from configs import LOG_PATH

if __name__ == "__main__":
    jm = r.JobManager()
    jm.start()
    time.sleep(float(sys.argv[1]))
    for w in jm.workers:
        w.terminate()
    log = open(LOG_PATH).read()
    fails = re.findall(r"failed! reason: (.*)", log)
    print("RIL " + json.dumps({"results": len(re.findall(r"done! acc", log)), "failures": len(fails), "accepted": len(jm.valid_jobs),
                               "first_reason": fails[0] if fails else ""}))
    for l in re.findall(r"done! acc.*", log):
        print(l)
