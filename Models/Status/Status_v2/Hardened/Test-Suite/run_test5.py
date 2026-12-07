"""Check that short unauthorized streaks never stop communication."""

import secrets

from generate_logs import TEST5_INTERLEAVED_CSV, generate_between_request_logs
from generate_requests import (
    AUTHORIZED_CLIENT_IPS, TEST5_REQUEST_CSV, UNAUTHORIZED_CLIENT_IPS,
    generate_requests,
)
from progress import show_progress
from send_requests import TEST5_RESPONSE_FILE, RequestError, send_mixed_requests


REQUEST_INTERVAL_MS = 300

# Two unauthorized requests in a row occur twice. Each streak is followed by
# an authorized request, which must still receive an encrypted response.
CLIENT_SEQUENCE = (
    AUTHORIZED_CLIENT_IPS[0],
    UNAUTHORIZED_CLIENT_IPS[0],
    UNAUTHORIZED_CLIENT_IPS[1],
    AUTHORIZED_CLIENT_IPS[1],
    UNAUTHORIZED_CLIENT_IPS[2],
    AUTHORIZED_CLIENT_IPS[2],
    UNAUTHORIZED_CLIENT_IPS[3],
    UNAUTHORIZED_CLIENT_IPS[0],
    AUTHORIZED_CLIENT_IPS[3],
    AUTHORIZED_CLIENT_IPS[0],
)


def main() -> None:
    """Send mixed requests and verify communication stays on."""
    print("TEST 5: Short unauthorized streaks do not stop communication")
    gap_counts = generate_between_request_logs(
        TEST5_INTERLEAVED_CSV, len(CLIENT_SEQUENCE)
    )
    print("\nPreparing requests with no three unauthorized requests in a row...")
    count = generate_requests(
        TEST5_INTERLEAVED_CSV, TEST5_REQUEST_CSV, secrets.randbits(64),
        CLIENT_SEQUENCE, shuffle_clients=False,
    )
    if count != len(CLIENT_SEQUENCE):
        raise SystemExit(
            f"FAIL Test 5: expected {len(CLIENT_SEQUENCE)} guards, got {count}"
        )
    show_progress("Generate", count, count, "mixed requests ready")
    print("\nChecking authorized responses and unauthorized timeouts...")
    try:
        checked = send_mixed_requests(
            TEST5_REQUEST_CSV, REQUEST_INTERVAL_MS, TEST5_RESPONSE_FILE,
            expect_shutdown=False, interleaved_log_csv=TEST5_INTERLEAVED_CSV,
            interleaved_counts=gap_counts,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 5: {error}\nChecked {error.completed} of {count} requests; "
            f"see {TEST5_RESPONSE_FILE}"
        ) from error
    print(
        f"\nPASS Test 5: {checked}/{count} requests matched the policy; "
        "authorized clients received decryptable responses and unauthorized clients timed out."
    )
    print(f"View the request and response data in {TEST5_RESPONSE_FILE}")


if __name__ == "__main__":
    main()
