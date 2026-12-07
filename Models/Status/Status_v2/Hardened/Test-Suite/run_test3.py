"""Confirm unauthorized clients receive no log data as HMD logs arrive."""

import secrets

from generate_logs import TEST3_INTERLEAVED_CSV, generate_between_request_logs
from generate_requests import (
    TEST3_REQUEST_CSV, UNAUTHORIZED_CLIENT_IPS, generate_requests,
)
from progress import show_progress
from send_requests import TEST3_RESPONSE_FILE, RequestError, send_denied_requests


REQUEST_INTERVAL_MS = 300


def main() -> None:
    """Generate unauthorized requests, then check every response."""
    print("TEST 3: Unauthorized log requests")
    gap_counts = generate_between_request_logs(TEST3_INTERLEAVED_CSV, 10)
    print("\nPreparing one request per guard with unauthorized client addresses...")
    count = generate_requests(
        TEST3_INTERLEAVED_CSV, TEST3_REQUEST_CSV, secrets.randbits(64),
        UNAUTHORIZED_CLIENT_IPS,
    )
    show_progress("Generate", count, count, "unauthorized requests ready")
    print("\nSending requests and checking that every response times out...")
    try:
        blocked = send_denied_requests(
            TEST3_REQUEST_CSV, REQUEST_INTERVAL_MS,
            interleaved_log_csv=TEST3_INTERLEAVED_CSV,
            interleaved_counts=gap_counts,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 3: {error}\nBlocked {error.completed} of {count} requests; "
            f"see {TEST3_RESPONSE_FILE}"
        ) from error
    print(
        f"\nPASS Test 3: {blocked}/{count} unauthorized requests "
        "timed out without log data."
    )
    print(f"View the HTTP responses in {TEST3_RESPONSE_FILE}")


if __name__ == "__main__":
    main()
