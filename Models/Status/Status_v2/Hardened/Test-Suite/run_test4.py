"""Test the timeout policy after three unauthorized requests in a row."""

import secrets

from generate_logs import TEST4_INTERLEAVED_CSV, generate_between_request_logs
from generate_requests import (
    AUTHORIZED_CLIENT_IPS, TEST4_REQUEST_CSV, UNAUTHORIZED_CLIENT_IPS,
    generate_requests,
)
from progress import show_progress
from send_requests import TEST4_RESPONSE_FILE, RequestError, send_mixed_requests


REQUEST_INTERVAL_MS = 300

# Request 3 resets a two-request unauthorized streak. Requests 4 through 6
# form a new streak of three; all later requests must time out.
CLIENT_SEQUENCE = (
    UNAUTHORIZED_CLIENT_IPS[0],
    UNAUTHORIZED_CLIENT_IPS[1],
    AUTHORIZED_CLIENT_IPS[0],
    UNAUTHORIZED_CLIENT_IPS[2],
    UNAUTHORIZED_CLIENT_IPS[0],
    UNAUTHORIZED_CLIENT_IPS[1],
    AUTHORIZED_CLIENT_IPS[1],
    UNAUTHORIZED_CLIENT_IPS[3],
    AUTHORIZED_CLIENT_IPS[2],
    AUTHORIZED_CLIENT_IPS[3],
)


def main() -> None:
    """Send mixed requests and check the timeout threshold."""
    print("TEST 4: Timeout after repeated unauthorized requests")
    gap_counts = generate_between_request_logs(
        TEST4_INTERLEAVED_CSV, len(CLIENT_SEQUENCE)
    )
    print("\nPreparing authorized and unauthorized requests in a fixed order...")
    count = generate_requests(
        TEST4_INTERLEAVED_CSV, TEST4_REQUEST_CSV, secrets.randbits(64),
        CLIENT_SEQUENCE, shuffle_clients=False,
    )
    if count != len(CLIENT_SEQUENCE):
        raise SystemExit(
            f"FAIL Test 4: expected {len(CLIENT_SEQUENCE)} guards, got {count}"
        )
    show_progress("Generate", count, count, "mixed requests ready")
    print("\nChecking the reset, then shutdown after three unauthorized requests in a row...")
    try:
        checked = send_mixed_requests(
            TEST4_REQUEST_CSV, REQUEST_INTERVAL_MS,
            interleaved_log_csv=TEST4_INTERLEAVED_CSV,
            interleaved_counts=gap_counts,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 4: {error}\nChecked {error.completed} of {count} requests; "
            f"see {TEST4_RESPONSE_FILE}"
        ) from error
    print(
        f"\nPASS Test 4: {checked}/{count} requests matched the policy; "
        "all responses timed out after three unauthorized requests in a row."
    )
    print(f"View the request and response data in {TEST4_RESPONSE_FILE}")


if __name__ == "__main__":
    main()
