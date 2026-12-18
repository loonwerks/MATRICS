"""Send HMD uploads and analysis requests from ordered test CSVs."""

import argparse
import base64
import binascii
import csv
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from generate_messages import AUTHORIZED_CLIENT_IPS
from progress import show_progress


KEY = "a8f0e578e826086d3042a05022a78b26"
SEND_INTERVAL_MS = 300
REQUEST_TIMEOUT_SECONDS = 5
SOCKET_TIMEOUT_RETRIES = 1
TEST_CLIENT_IP = "192.168.34.5"


def parse_base_url() -> str:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True, help="ground station URL")
    return parser.parse_args().base_url


class SendError(Exception):
    """A send failure, including how many messages were accepted first."""
    def __init__(self, message: str, accepted: int):
        super().__init__(message)
        self.accepted = accepted


def read_response(request: urllib.request.Request,
                  context: ssl.SSLContext) -> tuple[int, bytes]:
    """Retry socket timeouts and JSON failure responses up to three times."""
    for attempt in range(1, SOCKET_TIMEOUT_RETRIES + 2):
        try:
            try:
                with urllib.request.urlopen(
                    request, timeout=REQUEST_TIMEOUT_SECONDS, context=context
                ) as response:
                    status, body = response.status, response.read()
            except urllib.error.HTTPError as error:
                try:
                    status, body = error.code, error.read()
                finally:
                    error.close()
        except (TimeoutError, urllib.error.URLError) as error:
            is_timeout = isinstance(error, TimeoutError) or isinstance(
                getattr(error, "reason", None), TimeoutError
            )
            if not is_timeout or attempt > SOCKET_TIMEOUT_RETRIES:
                raise
            continue
        try:
            reply = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return status, body
        if (isinstance(reply, dict) and reply.get("status") == "failure"
                and attempt <= SOCKET_TIMEOUT_RETRIES):
            time.sleep(SEND_INTERVAL_MS / 1000)
            continue
        return status, body


class LogSender:
    """Encrypt and send individual HMD logs."""
    def __init__(self, base_url: str):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as error:
            raise RuntimeError(
                "Install dependencies: python3 -m pip install -r Test-Suite/requirements.txt"
            ) from error
        key = bytes.fromhex(KEY)
        self.url = base_url + "/hmd"
        self.cipher = AESGCM(key)
        self.context = ssl._create_unverified_context()

    def send(self, message: str) -> None:
        """Raise an error unless the Wi-Fi endpoint accepts this log."""
        plaintext = message.encode("utf-8")
        nonce = os.urandom(12)
        payload = base64.b64encode(
            nonce + self.cipher.encrypt(nonce, plaintext, None)
        )
        request = urllib.request.Request(
            self.url, data=payload, method="POST",
            headers={"Content-Type": "text/plain", "X-Forwarded-For": TEST_CLIENT_IP},
        )
        status, body = read_response(request, self.context)
        reply = json.loads(body)
        if status != 200 or reply.get("status") != "success":
            raise ValueError(f"server replied HTTP {status}: {reply}")


def send_logs(csv_path: Path, base_url: str) -> int:
    """Send each CSV row and return the number accepted by HTTP.

    Wait for each response before sending the next message. Starts are at least
    ``SEND_INTERVAL_MS`` apart; socket timeouts and JSON failure responses
    retry the same upload.
    """
    sender = LogSender(base_url)
    accepted = 0

    with csv_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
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
            time.sleep(max(0, sent_at + SEND_INTERVAL_MS / 1000 - time.monotonic()))
    return accepted


class RequestError(Exception):
    """A request failure, including the count of completed responses."""
    def __init__(self, message: str, completed: int):
        super().__init__(message)
        self.completed = completed


def read_messages(path: Path) -> list[tuple[dict, list[str]]]:
    """Pair each request with its HMD logs before the next request."""
    request_groups = []
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            if row["path"] == "/request":
                request_groups.append((json.loads(row["message"]), []))
            else:
                request_groups[-1][1].append(row["message"])
    return request_groups


def make_request(row: dict[str, str], base_url: str) -> tuple[urllib.request.Request, dict[str, str]]:
    """Build the HTTP request and the matching record for the results file."""
    query = {
        "analysisType": row["analysisType"],
        "guardID": row["guardID"],
        "startTime": row["startTime"],
        "endTime": row["endTime"],
    }
    if row["targetID"]:
        query["targetID"] = row["targetID"]
    request = urllib.request.Request(
        base_url + "/request?" + urllib.parse.urlencode(query),
        headers={"X-Forwarded-For": row["X-Forwarded-For"]},
        method="GET",
    )
    return request, {"X-Forwarded-For": row["X-Forwarded-For"], **query}


def decode_timeout(status: int, body: bytes) -> dict:
    """Require the exact timeout response used by the ground station."""
    if status != 504:
        raise ValueError(
            f"expected HTTP 504 timeout, received HTTP {status} "
            f"with {len(body)} response bytes"
        )
    try:
        result = json.loads(body)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"expected JSON timeout body, received HTTP 504 with "
            f"{len(body)} response bytes: {body[:120]!r}"
        ) from error
    if result != {"status": "timeout"}:
        raise ValueError(f"expected timeout body, received {result!r}")
    return result


def decrypt_response(status: int, body: bytes, cipher) -> dict:
    """Authenticate and decode an encrypted analysis response."""
    if status != 200:
        raise ValueError(f"HTTP {status}")
    encrypted = base64.b64decode(body, validate=True)
    if len(encrypted) < 28:
        raise ValueError("response is too short to be encrypted")
    plaintext = cipher.decrypt(encrypted[:12], encrypted[12:], None)
    result = json.loads(plaintext.decode("utf-8"))
    if not isinstance(result, dict):
        raise ValueError("decrypted response is not a JSON object")
    return result


def save_responses(path: Path, responses: list[dict]) -> None:
    """Keep completed results available even if a later request fails."""
    path.write_text(json.dumps(responses, indent=2) + "\n", encoding="utf-8")


def send_log_before_next_request(number: int, request_started: float,
                                  messages: list[str],
                                  sender: LogSender | None) -> None:
    """Space sends and upload this gap's HMD logs before the next request."""
    interval_seconds = SEND_INTERVAL_MS / 1000
    time.sleep(max(0, request_started + interval_seconds - time.monotonic()))
    if sender is None:
        return
    for log_number, message in enumerate(messages, start=1):
        log_started = time.monotonic()
        try:
            sender.send(message)
        except (ValueError, KeyError, TypeError, OSError,
                urllib.error.URLError, TimeoutError) as error:
            raise RequestError(
                f"HMD log {log_number}/{len(messages)} between requests "
                f"{number} and {number + 1}: {error}", number
            ) from error
        time.sleep(max(0, log_started + interval_seconds - time.monotonic()))


def send_requests(message_csv: Path, base_url: str, response_file: Path,
                  allow_timeout: bool = False,
                  stop_on_timeout: bool = False,
                  quiet_every: int | None = None,
                  quiet_seconds: float = 0) -> int:
    """Send authorized requests and check normal or shut-off responses."""
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as error:
        raise RuntimeError("Install dependencies: python3 -m pip install -r Test-Suite/requirements.txt") from error
    context = ssl._create_unverified_context()  # Prototype HTTPS certificate.
    cipher = AESGCM(bytes.fromhex(KEY))
    completed = 0
    saved_responses = []

    request_groups = read_messages(message_csv)
    request_count = len(request_groups)
    log_sender = LogSender(base_url) if any(logs for _, logs in request_groups) else None

    save_responses(response_file, saved_responses)
    detail = "responses checked" if allow_timeout else "responses decrypted"
    show_progress("Request", 0, request_count, detail)
    for number, (row, logs) in enumerate(request_groups, start=1):
        try:
            request, request_record = make_request(row, base_url)
            sent_at = time.monotonic()
            status, body = read_response(request, context)

            if allow_timeout and status == 504:
                result = decode_timeout(status, body)
            else:
                result = decrypt_response(status, body, cipher)
            saved_response = {
                "request_number": number,
                "request": request_record,
                "response": result,
            }
            if allow_timeout:
                saved_response["http_status"] = status
            saved_responses.append(saved_response)
            save_responses(response_file, saved_responses)
        except InvalidTag as error:
            raise RequestError(f"request {number}: response authentication failed", completed) from error
        except (ValueError, KeyError, TypeError, UnicodeError, OSError, binascii.Error,
                urllib.error.URLError, TimeoutError) as error:
            raise RequestError(f"request {number}: {error}", completed) from error

        completed += 1
        show_progress("Request", completed, request_count, detail)
        if stop_on_timeout and status == 504:
            break
        send_log_before_next_request(number, sent_at, logs, log_sender)
        if quiet_every is not None and number < request_count and number % quiet_every == 0:
            print(f"\nStorage idle window after request {number}: {quiet_seconds:g}s")
            time.sleep(quiet_seconds)
    return completed


def send_denied_requests(message_csv: Path, base_url: str,
                         response_file: Path) -> int:
    """Send unauthorized requests and confirm that none returns log data."""
    context = ssl._create_unverified_context()  # Prototype HTTPS certificate.
    completed = 0
    saved_responses = []

    request_groups = read_messages(message_csv)
    request_count = len(request_groups)
    log_sender = LogSender(base_url) if any(logs for _, logs in request_groups) else None

    save_responses(response_file, saved_responses)
    show_progress("Request", 0, request_count, "requests blocked")
    for number, (row, logs) in enumerate(request_groups, start=1):
        try:
            request, request_record = make_request(row, base_url)
            sent_at = time.monotonic()
            status, body = read_response(request, context)

            # The firewall drops these requests. The ground station returns
            # HTTP 504 with this JSON body after waiting for a reply.
            decode_timeout(status, body)

            saved_responses.append({
                "request_number": number,
                "request": request_record,
                "http_status": status,
                "response_body": body.decode("utf-8"),
            })
            save_responses(response_file, saved_responses)
        except (ValueError, KeyError, TypeError, UnicodeError, OSError,
                urllib.error.URLError, TimeoutError) as error:
            raise RequestError(f"request {number}: {error}", completed) from error

        completed += 1
        show_progress("Request", completed, request_count, "requests blocked")
        send_log_before_next_request(number, sent_at, logs, log_sender)
    return completed


def send_mixed_requests(message_csv: Path, base_url: str,
                        response_file: Path) -> int:
    """Check each mixed response against the three-request shutdown policy."""
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as error:
        raise RuntimeError("Install dependencies: python3 -m pip install -r Test-Suite/requirements.txt") from error
    cipher = AESGCM(bytes.fromhex(KEY))
    context = ssl._create_unverified_context()  # Prototype HTTPS certificate.

    request_groups = read_messages(message_csv)
    request_count = len(request_groups)
    log_sender = LogSender(base_url) if any(logs for _, logs in request_groups) else None
    completed = 0
    streak = 0
    communication_off = False
    saved_responses = []
    save_responses(response_file, saved_responses)
    show_progress("Request", 0, request_count, "policy checks passed")
    for number, (row, logs) in enumerate(request_groups, start=1):
        try:
            client_ip = row["X-Forwarded-For"]
            unauthorized = client_ip not in AUTHORIZED_CLIENT_IPS
            if unauthorized:
                streak += 1
            else:
                streak = 0
            if streak >= 3:
                communication_off = True
            expect_timeout = unauthorized or communication_off
            request, request_record = make_request(row, base_url)
            sent_at = time.monotonic()
            status, body = read_response(request, context)

            if status == 200 and not expect_timeout:
                result = decrypt_response(status, body, cipher)
            elif status == 504:
                result = json.loads(body)
            else:
                result = body.decode("utf-8", errors="replace")
            passed = (
                status == 504 and result == {"status": "timeout"}
                if expect_timeout else status == 200
            )

            saved_responses.append({
                "request_number": number,
                "consecutive_unauthorized_requests": streak,
                "communication_off": communication_off,
                "request": request_record,
                "expected": "timeout" if expect_timeout else "encrypted response",
                "http_status": status,
                "response": result,
                "passed": passed,
            })
            save_responses(response_file, saved_responses)
            if not passed:
                raise ValueError(
                    f"expected {'timeout' if expect_timeout else 'encrypted response'}, "
                    f"received HTTP {status}: {result!r}"
                )
        except (InvalidTag, ValueError, KeyError, TypeError, UnicodeError,
                OSError, binascii.Error, urllib.error.URLError, TimeoutError) as error:
            raise RequestError(f"request {number}: {error}", completed) from error

        completed += 1
        show_progress("Request", completed, request_count, "policy checks passed")
        send_log_before_next_request(number, sent_at, logs, log_sender)
    return completed
