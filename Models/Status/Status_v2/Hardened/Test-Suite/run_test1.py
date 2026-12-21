"""Run one fixed, randomly generated HMD storage test.

Generate 100 logs and send them 300 ms apart. Check the QEMU USB image or,
optionally, the Raspberry Pi's mounted USB without the storage decryption key.
"""

import sys
import time
from pathlib import Path

from generate_messages import generate_messages
from progress import show_progress
from send_messages import (
    SendError, parse_base_url, send_logs,
)
from verify_usb import verify_usb_image, wait_for_usb_visibility


MESSAGE_COUNT = 100
USB_VISIBILITY_WAIT_SECONDS = 60
USB_VERIFY_TIMEOUT_SECONDS = 120
MESSAGES_CSV = Path(__file__).with_name("test1_hmd_logs.csv")


def main(base_url: str) -> None:
    """Generate and upload HMD logs, then optionally verify stored content."""
    print("TEST 1: Store encrypted HMD logs")
    print(f"Preparing {MESSAGE_COUNT} HMD logs...")
    generated = generate_messages(
        MESSAGES_CSV, request_count=0, hmd_log_count=MESSAGE_COUNT,
    )
    show_progress("Generate", generated, generated, "HMD logs prepared")
    print("\nSending each encrypted log and checking upload acceptance...")
    try:
        accepted = send_logs(MESSAGES_CSV, base_url)
    except SendError as error:
        print()
        raise SystemExit(
            f"FAIL Test 1: upload {error}\nAccepted {error.accepted} of {generated} logs"
        ) from error
    print(f"\nWi-Fi endpoint accepted {accepted}/{generated} encrypted logs.")
    if "localhost" not in base_url.lower():
        wait_for_usb_visibility(USB_VISIBILITY_WAIT_SECONDS)
        try:
            location = input(
                "\nPress Enter to continue OR\n"
                "Power down the Raspberry Pi, plug its USB into this computer, and "
                "enter the mounted USB directory to check its contents: "
            ).strip()
        except EOFError:
            print("\nStopped: Test 1 USB prompt requires interactive input.", file=sys.stderr)
            raise SystemExit(2) from None
        if not location:
            print(f"\nPASS Test 1: {accepted}/{generated} uploads accepted; USB check skipped.")
            return

        print("Checking the mounted USB for every expected encrypted HMD log...")
        usb_error = None
        try:
            verified = verify_usb_image(
                MESSAGES_CSV, timeout_seconds=0,
                usb_mount=Path(location).expanduser(),
            )
            print(f"USB: PASS ({verified} encrypted Test 1 files verified)")
        except (OSError, ValueError) as error:
            usb_error = str(error)
            print(f"USB: FAIL ({usb_error})")

        try:
            input(
                "\nEject the USB from this computer, reconnect it to the "
                "Raspberry Pi, power back on, "
                "then press Enter: "
            )
        except EOFError:
            print("\nStopped: USB return confirmation requires interactive input.", file=sys.stderr)
            raise SystemExit(2) from None
        if usb_error is not None:
            raise SystemExit(f"FAIL Test 1: USB verification failed: {usb_error}")
        print(
            f"\nPASS Test 1 storage: {accepted}/{generated} uploads accepted; "
            f"{verified}/{generated} expected files found with encrypted content."
        )
        return
    print("Checking usb.img for every expected filename and encrypted file content...")
    try:
        verified = verify_usb_image(
            MESSAGES_CSV,
            USB_VERIFY_TIMEOUT_SECONDS, USB_VISIBILITY_WAIT_SECONDS,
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
