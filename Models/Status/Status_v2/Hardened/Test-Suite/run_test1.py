"""Run one fixed, randomly generated HMD storage test.

Generate 100 logs, send them 300 ms apart, wait for USB writes, and check the
resulting files in usb.img without the storage decryption key.
"""

import secrets
from pathlib import Path

from generate_messages import generate_messages
from progress import show_progress
from send_messages import (
    DEFAULT_KEY, SendError, parse_base_url, send_logs,
)
from verify_usb import verify_usb_image


MESSAGE_COUNT = 100
SEND_INTERVAL_MS = 300
USB_BUFFER_WAIT_SECONDS = 60
USB_VERIFY_TIMEOUT_SECONDS = 120
MESSAGES_CSV = Path(__file__).with_name("test1_hmd_logs.csv")


def main(base_url: str) -> None:
    """Generate, upload, and verify encrypted HMD logs on USB."""
    print("TEST 1: Store encrypted HMD logs")
    print(f"Preparing {MESSAGE_COUNT} HMD logs...")
    seed = secrets.randbits(64)
    generated = generate_messages(
        MESSAGES_CSV, seed, request_count=0, hmd_log_count=MESSAGE_COUNT,
        period_ms=SEND_INTERVAL_MS,
    )
    show_progress("Generate", generated, generated, "HMD logs prepared")
    print("\nSending each encrypted log and checking upload acceptance...")
    try:
        accepted = send_logs(MESSAGES_CSV, base_url, SEND_INTERVAL_MS, DEFAULT_KEY)
    except SendError as error:
        print()
        raise SystemExit(
            f"FAIL Test 1: upload {error}\nAccepted {error.accepted} of {generated} logs"
        ) from error
    print(f"\nWi-Fi endpoint accepted {accepted}/{generated} encrypted logs.")
    print("Checking usb.img for every expected filename and encrypted file content...")
    try:
        verified = verify_usb_image(
            MESSAGES_CSV,
            USB_VERIFY_TIMEOUT_SECONDS, USB_BUFFER_WAIT_SECONDS,
        )
    except (OSError, ValueError) as error:
        print()
        raise SystemExit(f"FAIL Test 1: USB verification failed: {error}") from error
    print(
        f"\nPASS Test 1 storage: {accepted}/{generated} uploads accepted; "
        f"{verified}/{generated} expected files found with encrypted content."
    )


if __name__ == "__main__":
    main(parse_base_url())
