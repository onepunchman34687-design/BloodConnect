"""The scheduler process. Run it beside Flask, in its own terminal:

    python scheduler.py

It polls PostgreSQL, sends notification waves and dispatches pending
notifications. It never serves HTTP and Flask never runs it inline.

Set ``SCHEDULER_ONCE=1`` to run a single poll and exit (useful in a demo).
"""

import logging
import os
import signal
import sys
import time

from app import create_app
from app.scheduler.jobs import run_once

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("bloodconnect.scheduler")

_stop = False


def _handle_signal(signum, _frame):
    global _stop
    log.info("Signal %s received. Finishing the current poll.", signum)
    _stop = True


def main() -> int:
    app = create_app()
    interval = int(app.config["SCHEDULER_POLL_SECONDS"])
    once = os.environ.get("SCHEDULER_ONCE") == "1"

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    log.info("Scheduler started. Poll interval: %s seconds.", interval)
    with app.app_context():
        while not _stop:
            started = time.monotonic()
            try:
                result = run_once()
                if result["processed"] or result["dispatch"]["claimed"]:
                    log.info(
                        "poll processed=%s dispatch=%s recovered=%s",
                        result["processed"],
                        result["dispatch"],
                        result["recovered"],
                    )
            except Exception:  # pragma: no cover - logged, then retried
                log.exception("Scheduler poll failed. The next poll retries.")
            if once:
                break
            elapsed = time.monotonic() - started
            time.sleep(max(interval - elapsed, 0.1))

    log.info("Scheduler stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
