"""Run one fixed, randomly generated HMD storage test.

Generate 100 logs, send them 300 ms apart, wait for USB writes, and check the
resulting files in usb.img without the storage decryption key.
"""

import secrets
from pathlib import Path

from generate_logs import DEFAULT_CSV, generate_logs
from progress import show_progress
from send_logs import DEFAULT_KEY, DEFAULT_URL, SendError, send_logs
from verify_usb import DEFAULT_USB_IMAGE, verify_usb_image


MESSAGE_COUNT = 100
GUARD_COUNT = 10
DEVICE_COUNT = 5
SEND_INTERVAL_MS = 300
USB_BUFFER_WAIT_SECONDS = 60
USB_VERIFY_TIMEOUT_SECONDS = 120


def main(log_csv: Path = DEFAULT_CSV, test_number: int = 1,
         verify_storage: bool = True) -> None:
    """Generate and send logs; Test 1 also verifies USB storage."""
    print(f"TEST {test_number}: Store encrypted HMD logs")
    print(f"Preparing {MESSAGE_COUNT} logs from {GUARD_COUNT} guards and {DEVICE_COUNT} devices...")
    seed = secrets.randbits(64)
    generated = generate_logs(
        log_csv, MESSAGE_COUNT, GUARD_COUNT, DEVICE_COUNT,
        SEND_INTERVAL_MS, seed,
    )
    show_progress("Generate", generated, generated, "HMD logs prepared")
    print("\nSending each encrypted log and checking upload acceptance...")
    try:
        accepted = send_logs(log_csv, DEFAULT_URL, SEND_INTERVAL_MS, DEFAULT_KEY)
    except SendError as error:
        print()
        raise SystemExit(
            f"FAIL Test {test_number}: upload {error}\nAccepted {error.accepted} of {generated} logs"
        ) from error
    print(f"\nWi-Fi endpoint accepted {accepted}/{generated} encrypted logs.")
    if not verify_storage:
        print(f"\nPASS Test {test_number} upload: {accepted}/{generated} logs accepted.")
        return
    print("Checking usb.img for every expected filename and encrypted file content...")
    try:
        verified = verify_usb_image(
            DEFAULT_USB_IMAGE, log_csv,
            USB_VERIFY_TIMEOUT_SECONDS, USB_BUFFER_WAIT_SECONDS,
        )
    except (OSError, ValueError) as error:
        print()
        raise SystemExit(f"FAIL Test {test_number}: USB verification failed: {error}") from error
    print(
        f"\nPASS Test {test_number} storage: {accepted}/{generated} uploads accepted; "
        f"{verified}/{generated} expected files found with encrypted content."
    )


if __name__ == "__main__":
    main()
