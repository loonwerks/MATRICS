"""Check authorized requests while HMD logs arrive between requests."""

import secrets

from generate_logs import TEST2_INTERLEAVED_CSV, generate_between_request_logs
from generate_requests import DEFAULT_REQUEST_CSV, generate_requests
from progress import show_progress
from send_requests import DEFAULT_RESPONSE_FILE, RequestError, send_requests


REQUEST_INTERVAL_MS = 300


def main() -> None:
    """Generate requests, then send and count the responses."""
    print("TEST 2: Authorized log requests")
    gap_counts = generate_between_request_logs(TEST2_INTERLEAVED_CSV, 10)
    print("\nPreparing one request per guard with authorized client addresses...")
    count = generate_requests(
        TEST2_INTERLEAVED_CSV, DEFAULT_REQUEST_CSV, secrets.randbits(64)
    )
    show_progress("Generate", count, count, "authorized requests ready")
    print("\nSending requests and checking their responses...")
    try:
        completed = send_requests(
            DEFAULT_REQUEST_CSV, REQUEST_INTERVAL_MS,
            interleaved_log_csv=TEST2_INTERLEAVED_CSV,
            interleaved_counts=gap_counts,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 2: {error}\nSaved {error.completed} of {count} responses in {DEFAULT_RESPONSE_FILE}"
        ) from error
    print(
        f"\nPASS Test 2: {completed}/{count} authorized requests "
        "returned decryptable responses."
    )
    print(f"View the request and response data in {DEFAULT_RESPONSE_FILE}")


if __name__ == "__main__":
    main()
