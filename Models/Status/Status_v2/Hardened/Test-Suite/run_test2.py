"""Check authorized requests while HMD logs arrive between requests."""

import secrets
from pathlib import Path

from generate_messages import generate_message_sequence
from progress import show_progress
from send_messages import (
    RequestError, parse_base_url, send_requests,
)


REQUEST_INTERVAL_MS = 300
MESSAGES_CSV = Path(__file__).with_name("test2_hmds_logs_and_requests.csv")
RESPONSE_FILE = Path(__file__).with_name("test2_analysis_responses.json")


def main(base_url: str) -> None:
    """Generate requests, then send and count the responses."""
    print("TEST 2: Authorized log requests")
    print("\nPreparing one request per guard with authorized client addresses...")
    count = generate_message_sequence(MESSAGES_CSV, secrets.randbits(64))
    show_progress("Generate", count, count, "authorized requests ready")
    print("\nSending requests and checking their responses...")
    try:
        completed = send_requests(
            MESSAGES_CSV, base_url, RESPONSE_FILE, REQUEST_INTERVAL_MS,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 2: {error}\nSaved {error.completed} of {count} responses in {RESPONSE_FILE}"
        ) from error
    print(
        f"\nPASS Test 2: {completed}/{count} authorized requests "
        "returned decryptable responses."
    )
    print(f"View the request and response data in {RESPONSE_FILE}")
    print(f"View send order in {MESSAGES_CSV}")


if __name__ == "__main__":
    main(parse_base_url())
