"""Run one fixed, randomly generated HMD storage test.

Generate 100 logs, send them 100 ms apart, wait for USB writes, and check the
resulting files in usb.img without the storage decryption key.
"""

import secrets

from generate_logs import DEFAULT_CSV, generate_logs
from progress import show_progress
from send_logs import DEFAULT_KEY, DEFAULT_URL, SendError, send_logs
from verify_usb import DEFAULT_USB_IMAGE, verify_usb_image


MESSAGE_COUNT = 100
GUARD_COUNT = 10
DEVICE_COUNT = 5
SEND_INTERVAL_MS = 100
USB_BUFFER_WAIT_SECONDS = 60
USB_VERIFY_TIMEOUT_SECONDS = 120


def main() -> None:
    """Generate, send, and verify one batch of HMD logs."""
    seed = secrets.randbits(64)
    generated = generate_logs(
        DEFAULT_CSV, MESSAGE_COUNT, GUARD_COUNT, DEVICE_COUNT,
        SEND_INTERVAL_MS, seed,
    )
    show_progress("Generate", generated, generated, "CSV ready")
    try:
        accepted = send_logs(DEFAULT_CSV, DEFAULT_URL, SEND_INTERVAL_MS, DEFAULT_KEY)
    except SendError as error:
        print()
        raise SystemExit(
            f"{error}\nAccepted {error.accepted} of {generated} messages"
        ) from error
    try:
        verified = verify_usb_image(
            DEFAULT_USB_IMAGE, DEFAULT_CSV,
            USB_VERIFY_TIMEOUT_SECONDS, USB_BUFFER_WAIT_SECONDS,
        )
    except (OSError, ValueError) as error:
        print()
        raise SystemExit(f"USB verification failed: {error}") from error
    print(
        f"\nGenerated {generated}, sent and accepted {accepted}, "
        f"verified {verified} encrypted log files"
    )


if __name__ == "__main__":
    main()
