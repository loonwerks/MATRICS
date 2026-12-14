"""Test the timeout policy after three unauthorized requests in a row."""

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
MESSAGES_CSV = Path(__file__).with_name("test4_hmds_logs_and_requests.csv")
RESPONSE_FILE = Path(__file__).with_name("test4_analysis_responses.json")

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


def main(base_url: str) -> None:
    """Send mixed requests and check the timeout threshold."""
    print("TEST 4: Timeout after repeated unauthorized requests")
    print("\nPreparing authorized and unauthorized requests in a fixed order...")
    count = generate_message_sequence(
        MESSAGES_CSV, secrets.randbits(64), CLIENT_SEQUENCE,
        shuffle_clients=False,
    )
    if count != len(CLIENT_SEQUENCE):
        raise SystemExit(
            f"FAIL Test 4: expected {len(CLIENT_SEQUENCE)} guards, got {count}"
        )
    show_progress("Generate", count, count, "mixed requests ready")
    print("\nChecking the reset, then shutdown after three unauthorized requests in a row...")
    try:
        checked = send_mixed_requests(
            MESSAGES_CSV, base_url, RESPONSE_FILE, REQUEST_INTERVAL_MS,
        )
    except RequestError as error:
        print()
        raise SystemExit(
            f"FAIL Test 4: {error}\nChecked {error.completed} of {count} requests; "
            f"see {RESPONSE_FILE}"
        ) from error
    print(
        f"\nPASS Test 4: {checked}/{count} requests matched the policy; "
        "all responses timed out after three unauthorized requests in a row."
    )
    print(f"View the request and response data in {RESPONSE_FILE}")
    print(f"View send order in {MESSAGES_CSV}")


if __name__ == "__main__":
    main(parse_base_url())
