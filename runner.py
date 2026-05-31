import time
import json
import os
import yaml
from datetime import datetime, timezone

import database as db
import monitors
import alerts
from pipelines import OrdersPipeline, ProductsPipeline, ReviewsPipeline


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

FAILURE_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "failure_state.json")
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yaml")


def load_config():
    with open(CONFIG_FILE) as f:
        return yaml.safe_load(f)


def get_failure_modes():
    if os.path.exists(FAILURE_STATE_FILE):
        with open(FAILURE_STATE_FILE) as f:
            return json.load(f)
    return {}


def run_cycle(config):
    failure_modes = get_failure_modes()
    pipelines = [OrdersPipeline(), ProductsPipeline(), ReviewsPipeline()]

    for pipeline in pipelines:
        name = pipeline.name
        mode = failure_modes.get(name, "normal")
        ts = _now().strftime("%H:%M:%S")
        print(f"\n[{ts}] {name}  (mode: {mode})")

        pipeline_config = config["pipelines"][name]

        if mode == "stale":
            print("  → skipping run (stale mode)")
            # still check freshness so the alert fires
            result = monitors.check_freshness(name, pipeline_config)
            if result["status"] != "ok":
                print(f"  ✗ {result['check']}: {result['message']}")
                alerts.send_alert(name, result, config)
            else:
                print(f"  ✓ freshness (pipeline not yet stale)")
            continue

        df = pipeline.run(failure_mode=None if mode == "normal" else mode)
        results = monitors.run_all(name, df, pipeline_config)

        for result in results:
            if result["status"] != "ok":
                print(f"  ✗ {result['check']}: {result['message']}")
                alerts.send_alert(name, result, config)
            else:
                print(f"  ✓ {result['check']}")


def main():
    print("=" * 50)
    print("  Pipeline Monitor — starting up")
    print("=" * 50)
    db.create_tables()
    config = load_config()

    while True:
        run_cycle(config)
        print(f"\n  sleeping 20s ...")
        time.sleep(20)


if __name__ == "__main__":
    main()
