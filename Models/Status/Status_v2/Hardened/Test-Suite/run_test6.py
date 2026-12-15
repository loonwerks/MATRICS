"""Check shutdown after an unsolicited dataAnalysis report."""

import json
from pathlib import Path

from generate_messages import generate_messages
from progress import show_progress
from send_messages import (
    RequestError, parse_base_url, send_requests,
)


MAX_REQUESTS = 100
MESSAGES_CSV = Path(__file__).with_name("test6_hmds_logs_and_requests.csv")
RESPONSE_FILE = Path(__file__).with_name("test6_analysis_responses.json")


def main(base_url: str) -> None:
    """Send up to 100 authorized requests until shutdown is observed."""
    print("TEST 6: Unsolicited dataAnalysis report")
    print("\nPreparing up to 100 authorized requests...")
    count = generate_messages(
        MESSAGES_CSV,
        request_count=MAX_REQUESTS, max_logs_per_gap=2,
    )
    show_progress("Generate", count, count, "authorized requests ready")

    print("\nSending requests while the bug triggers shutdown...")
    try:
        completed = send_requests(
            MESSAGES_CSV, base_url, RESPONSE_FILE,
            allow_timeout=True,
            stop_on_timeout=True
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 6: {error}\nChecked {error.completed} of {count} requests; "
            f"see {RESPONSE_FILE}"
        ) from error

    responses = json.loads(RESPONSE_FILE.read_text(encoding="utf-8"))
    if not responses or responses[-1]["http_status"] != 504:
        raise SystemExit(
            f"FAIL Test 6: no HTTP 504 timeout after {completed} requests; "
            f"see {RESPONSE_FILE}"
        )

    print(
        f"\nPASS Test 6: shutdown observed after {completed}/{count} requests."
    )
    print(f"View the request and response data in {RESPONSE_FILE}")
    print(f"View the planned messages in {MESSAGES_CSV}")


if __name__ == "__main__":
    main(parse_base_url())
