"""Check shutdown and USB zeroization after an unsolicited storage response."""

import json
import secrets
from pathlib import Path

from generate_messages import generate_message_sequence
from progress import show_progress
from send_messages import (
    RequestError, parse_base_url, send_requests,
)
from verify_usb import DEFAULT_USB_IMAGE, verify_usb_zeroized


REQUEST_INTERVAL_MS = 300
REQUEST_TIMEOUT_SECONDS = 5
MAX_REQUESTS = 100
QUIET_EVERY_REQUESTS = 10
QUIET_SECONDS = 8
MESSAGES_CSV = Path(__file__).with_name("test6_hmds_logs_and_requests.csv")
RESPONSE_FILE = Path(__file__).with_name("test6_analysis_responses.json")


def main(base_url: str) -> None:
    """Send up to 100 authorized requests until shutdown is observed."""
    print("TEST 6: Unsolicited storage response")
    print("\nPreparing up to 100 authorized requests across ten guards...")
    count = generate_message_sequence(
        MESSAGES_CSV, secrets.randbits(64),
        request_count=MAX_REQUESTS, max_logs_per_gap=2,
    )
    show_progress("Generate", count, count, "authorized requests ready")

    print("\nSending requests while the malware response triggers shutdown...")
    try:
        completed = send_requests(
            MESSAGES_CSV, base_url, RESPONSE_FILE, REQUEST_INTERVAL_MS,
            allow_timeout=True,
            stop_on_timeout=True,
            request_timeout_seconds=REQUEST_TIMEOUT_SECONDS,
            quiet_every=QUIET_EVERY_REQUESTS,
            quiet_seconds=QUIET_SECONDS,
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

    print(f"\nWaiting for {DEFAULT_USB_IMAGE.name} to be zeroized...")
    try:
        bytes_zeroized = verify_usb_zeroized(DEFAULT_USB_IMAGE)
    except (OSError, ValueError) as error:
        print()
        raise SystemExit(f"FAIL Test 6: {error}") from error

    print(
        f"\nPASS Test 6: shutdown observed after {completed}/{count} requests; "
        f"all {bytes_zeroized} bytes of usb.img are zero."
    )
    print(f"View the request and response data in {RESPONSE_FILE}")
    print(f"View send order in {MESSAGES_CSV}")


if __name__ == "__main__":
    main(parse_base_url())
