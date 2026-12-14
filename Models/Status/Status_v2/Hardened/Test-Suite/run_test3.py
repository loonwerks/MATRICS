"""Confirm unauthorized clients receive no log data as HMD logs arrive."""

import secrets
from pathlib import Path

from generate_messages import (
    UNAUTHORIZED_CLIENT_IPS, generate_message_sequence,
)
from progress import show_progress
from send_messages import (
    RequestError, parse_base_url, send_denied_requests,
)


REQUEST_INTERVAL_MS = 300
MESSAGES_CSV = Path(__file__).with_name("test3_hmds_logs_and_requests.csv")
RESPONSE_FILE = Path(__file__).with_name("test3_analysis_responses.json")


def main(base_url: str) -> None:
    """Generate unauthorized requests, then check every response."""
    print("TEST 3: Unauthorized log requests")
    print("\nPreparing one request per guard with unauthorized client addresses...")
    count = generate_message_sequence(
        MESSAGES_CSV, secrets.randbits(64), UNAUTHORIZED_CLIENT_IPS,
    )
    show_progress("Generate", count, count, "unauthorized requests ready")
    print("\nSending requests and checking that every response times out...")
    try:
        blocked = send_denied_requests(
            MESSAGES_CSV, base_url, RESPONSE_FILE, REQUEST_INTERVAL_MS,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 3: {error}\nBlocked {error.completed} of {count} requests; "
            f"see {RESPONSE_FILE}"
        ) from error
    print(
        f"\nPASS Test 3: {blocked}/{count} unauthorized requests "
        "timed out without log data."
    )
    print(f"View the HTTP responses in {RESPONSE_FILE}")
    print(f"View send order in {MESSAGES_CSV}")


if __name__ == "__main__":
    main(parse_base_url())
