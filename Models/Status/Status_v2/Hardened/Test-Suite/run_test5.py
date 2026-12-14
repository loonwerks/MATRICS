"""Check that short unauthorized streaks never stop communication."""

import secrets
from pathlib import Path

from generate_messages import (
    AUTHORIZED_CLIENT_IPS, UNAUTHORIZED_CLIENT_IPS, generate_message_sequence,
)
from progress import show_progress
from send_messages import (
    RequestError, parse_base_url, send_mixed_requests,
)


REQUEST_INTERVAL_MS = 300
MESSAGES_CSV = Path(__file__).with_name("test5_hmds_logs_and_requests.csv")
RESPONSE_FILE = Path(__file__).with_name("test5_analysis_responses.json")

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


def main(base_url: str) -> None:
    """Send mixed requests and verify communication stays on."""
    print("TEST 5: Short unauthorized streaks do not stop communication")
    print("\nPreparing requests with no three unauthorized requests in a row...")
    count = generate_message_sequence(
        MESSAGES_CSV, secrets.randbits(64), CLIENT_SEQUENCE,
        shuffle_clients=False,
    )
    if count != len(CLIENT_SEQUENCE):
        raise SystemExit(
            f"FAIL Test 5: expected {len(CLIENT_SEQUENCE)} guards, got {count}"
        )
    show_progress("Generate", count, count, "mixed requests ready")
    print("\nChecking authorized responses and unauthorized timeouts...")
    try:
        checked = send_mixed_requests(
            MESSAGES_CSV, base_url, RESPONSE_FILE, REQUEST_INTERVAL_MS,
            expect_shutdown=False,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 5: {error}\nChecked {error.completed} of {count} requests; "
            f"see {RESPONSE_FILE}"
        ) from error
    print(
        f"\nPASS Test 5: {checked}/{count} requests matched the policy; "
        "authorized clients received decryptable responses and unauthorized clients timed out."
    )
    print(f"View the request and response data in {RESPONSE_FILE}")
    print(f"View send order in {MESSAGES_CSV}")


if __name__ == "__main__":
    main(parse_base_url())
