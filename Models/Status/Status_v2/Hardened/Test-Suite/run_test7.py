"""Check shutdown and USB zeroization after an unsolicited storage response."""

import json
from pathlib import Path

from generate_messages import generate_messages
from progress import show_progress
from send_messages import (
    RequestError, parse_base_url, send_requests,
)
from verify_usb import verify_usb_zeroized


MAX_REQUESTS = 100
QUIET_EVERY_REQUESTS = 10
QUIET_SECONDS = 8
MESSAGES_CSV = Path(__file__).with_name("test7_hmds_logs_and_requests.csv")
RESPONSE_FILE = Path(__file__).with_name("test7_analysis_responses.json")


def main(base_url: str) -> None:
    """Send up to 100 authorized requests until shutdown is observed."""
    print("TEST 7: Unsolicited storage response")
    print("\nPreparing up to 100 authorized requests...")
    count = generate_messages(
        MESSAGES_CSV,
        request_count=MAX_REQUESTS, max_logs_per_gap=2,
    )
    show_progress("Generate", count, count, "authorized requests ready")

    print("\nSending requests while the malware response triggers shutdown...")
    try:
        completed = send_requests(
            MESSAGES_CSV, base_url, RESPONSE_FILE,
            allow_timeout=True,
            stop_on_timeout=True,
            quiet_every=QUIET_EVERY_REQUESTS,
            quiet_seconds=QUIET_SECONDS,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 7: {error}\nChecked {error.completed} of {count} requests; "
            f"see {RESPONSE_FILE}"
        ) from error

    responses = json.loads(RESPONSE_FILE.read_text(encoding="utf-8"))
    if not responses or responses[-1]["http_status"] != 504:
        raise SystemExit(
            f"FAIL Test 7: no HTTP 504 timeout after {completed} requests; "
            f"see {RESPONSE_FILE}"
        )

    if "localhost" in base_url.lower():
        print("\nWaiting for usb.img to be zeroized...")
        try:
            bytes_zeroized = verify_usb_zeroized()
        except (OSError, ValueError) as error:
            print()
            raise SystemExit(f"FAIL Test 7: {error}") from error
        print(
            f"\nPASS Test 7: shutdown observed after {completed}/{count} requests; "
            f"all {bytes_zeroized} bytes of usb.img are zero."
        )
    else:
        print(f"\nPASS Test 7: shutdown observed after {completed}/{count} requests; USB inspection is manual.")
    print(f"View the request and response data in {RESPONSE_FILE}")
    print(f"View the planned messages in {MESSAGES_CSV}")


if __name__ == "__main__":
    main(parse_base_url())
