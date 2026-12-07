"""Send CSV messages to the HMD endpoint, one at a time.

The wire format is base64(nonce + AES-GCM ciphertext + tag). HTTP success only
means the Wi-Fi guest accepted the message. run_test1.py separately checks the
USB image for stored files. This prototype accepts self-signed HTTPS certificates.
"""

import argparse
import base64
import csv
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path

from generate_logs import DEFAULT_CSV
from progress import show_progress


# This key protects client traffic in both directions. USB storage uses another key.
DEFAULT_KEY = "a8f0e578e826086d3042a05022a78b26"
DEFAULT_URL = "https://localhost:8443/hmd"
MAX_MESSAGE_BYTES = 4064
REQUEST_TIMEOUT_SECONDS = 10
TEST_CLIENT_IP = "192.168.34.5"


class SendError(Exception):
    """A send failure, including how many messages were accepted first."""

    def __init__(self, message: str, accepted: int):
        super().__init__(message)
        self.accepted = accepted


class LogSender:
    """Encrypt and send individual HMD logs using the test client's settings."""

    def __init__(self, url: str = DEFAULT_URL, key_hex: str = DEFAULT_KEY):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as error:
            raise RuntimeError(
                "Install dependencies: python3 -m pip install -r Test-Suite/requirements.txt"
            ) from error
        key = bytes.fromhex(key_hex)
        if len(key) != 16:
            raise ValueError("key-hex must contain a 16-byte AES-128 key")
        self.url = url
        self.cipher = AESGCM(key)
        self.context = ssl._create_unverified_context()

    def send(self, message: str) -> None:
        """Raise an error unless the Wi-Fi endpoint accepts this log."""
        plaintext = message.encode("utf-8")
        json.loads(plaintext)  # Reject malformed CSV before sending.
        if len(plaintext) > MAX_MESSAGE_BYTES:
            raise ValueError(f"message exceeds the {MAX_MESSAGE_BYTES}-byte ciphertext buffer")
        nonce = os.urandom(12)
        payload = base64.b64encode(
            nonce + self.cipher.encrypt(nonce, plaintext, None)
        )
        request = urllib.request.Request(
            self.url, data=payload, method="POST",
            headers={"Content-Type": "text/plain", "X-Forwarded-For": TEST_CLIENT_IP},
        )
        with urllib.request.urlopen(
            request, timeout=REQUEST_TIMEOUT_SECONDS, context=self.context
        ) as response:
            reply = json.load(response)
            if response.status != 200 or reply.get("status") != "success":
                raise ValueError(f"server replied: {reply}")


def send_logs(csv_path: Path, url: str, period_ms: int, key_hex: str) -> int:
    """Send each CSV row and return the number accepted by HTTP.

    Wait for each response before sending the next message. Starts are at least
    ``period_ms`` apart; there is no retry on an HTTP failure.
    """
    if period_ms < 1:
        raise ValueError("period-ms must be positive")
    sender = LogSender(url, key_hex)
    accepted = 0

    with csv_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["message"]:
            raise ValueError("CSV must have one column named message")
        rows = list(reader)
        show_progress("Send", 0, len(rows), "accepted by endpoint")
        for row_number, row in enumerate(rows, start=1):
            try:
                sent_at = time.monotonic()
                sender.send(row["message"])
            except (ValueError, KeyError, TypeError, urllib.error.URLError, TimeoutError) as error:
                raise SendError(f"message {row_number}: {error}", accepted) from error

            accepted += 1
            show_progress("Send", accepted, len(rows), "accepted by endpoint")
            # A slow HTTP response already counts toward the send interval.
            time.sleep(max(0, sent_at + period_ms / 1000 - time.monotonic()))
    return accepted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--period-ms", type=int, default=300)
    parser.add_argument("--key-hex", default=DEFAULT_KEY)
    args = parser.parse_args()
    try:
        accepted = send_logs(args.input, args.url, args.period_ms,
                             args.key_hex)
    except SendError as error:
        parser.exit(1, f"\n{error}\nAccepted {error.accepted} messages before failure\n")
    print(f"\nAccepted {accepted} messages")


if __name__ == "__main__":
    main()
