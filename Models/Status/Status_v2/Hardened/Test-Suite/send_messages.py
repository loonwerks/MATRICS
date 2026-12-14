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

from generate_messages import AUTHORIZED_CLIENT_IPS, MESSAGE_FIELDS, REQUEST_FIELDS
from progress import show_progress


# This key protects client traffic in both directions. USB storage uses another key.
DEFAULT_KEY = "a8f0e578e826086d3042a05022a78b26"
MAX_MESSAGE_BYTES = 4064
REQUEST_TIMEOUT_SECONDS = 5
MAX_SOCKET_TIMEOUT_RETRIES = 5
TEST_CLIENT_IP = "192.168.34.5"


def parse_base_url() -> str:
    """Read the ground station URL passed by run_suite or a direct test run."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True, help="ground station URL")
    return parser.parse_args().base_url


class SendError(Exception):
    """A send failure, including how many messages were accepted first."""

    def __init__(self, message: str, accepted: int):
        super().__init__(message)
        self.accepted = accepted


def read_response(request: urllib.request.Request, context: ssl.SSLContext,
                  label: str, timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
                  max_retries: int = MAX_SOCKET_TIMEOUT_RETRIES) -> tuple[int, bytes]:
    """Retry the same HTTP operation on socket timeouts; return status and body."""
    if timeout_seconds <= 0 or max_retries < 0:
        raise ValueError("HTTP timeout must be positive and retries non-negative")
    for attempt in range(1, max_retries + 2):
        try:
            try:
                with urllib.request.urlopen(
                    request, timeout=timeout_seconds, context=context
                ) as response:
                    return response.status, response.read()
            except urllib.error.HTTPError as error:
                try:
                    return error.code, error.read()
                finally:
                    error.close()
        except (TimeoutError, urllib.error.URLError) as error:
            is_timeout = isinstance(error, TimeoutError) or isinstance(
                getattr(error, "reason", None), TimeoutError
            )
            if not is_timeout or attempt > max_retries:
                raise
            print(
                f"\n{label}: socket timed out after {timeout_seconds:g}s "
                f"(attempt {attempt}/{max_retries + 1}); retrying"
            )
    raise AssertionError("unreachable")


class LogSender:
    """Encrypt and send individual HMD logs using the test client's settings."""

    def __init__(self, base_url: str, key_hex: str):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as error:
            raise RuntimeError(
                "Install dependencies: python3 -m pip install -r Test-Suite/requirements.txt"
            ) from error
        key = bytes.fromhex(key_hex)
        if len(key) != 16:
            raise ValueError("key-hex must contain a 16-byte AES-128 key")
        self.url = base_url + "/hmd"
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
        status, body = read_response(request, self.context, "HMD upload")
        reply = json.loads(body)
        if status != 200 or reply.get("status") != "success":
            raise ValueError(f"server replied HTTP {status}: {reply}")


def send_logs(csv_path: Path, base_url: str, period_ms: int,
              key_hex: str) -> int:
    """Send each CSV row and return the number accepted by HTTP.

    Wait for each response before sending the next message. Starts are at least
    ``period_ms`` apart; socket timeouts retry the same upload.
    """
    if period_ms < 1:
        raise ValueError("period-ms must be positive")
    sender = LogSender(base_url, key_hex)
    accepted = 0

    with csv_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != MESSAGE_FIELDS:
            raise ValueError("CSV must have path and message columns")
        rows = list(reader)
        if any(row["path"] != "/hmd" for row in rows):
            raise ValueError("HMD upload CSV may contain only /hmd messages")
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

class RequestError(Exception):
    """A request failure, including the count of completed responses."""

    def __init__(self, message: str, completed: int):
        super().__init__(message)
        self.completed = completed


class SentMessages:
    """Replace the plan with the messages actually attempted so far."""

    def __init__(self, path: Path):
        self.path = path
        with path.open("w", newline="", encoding="utf-8") as file:
            csv.DictWriter(file, fieldnames=MESSAGE_FIELDS).writeheader()

    def record(self, path: str, payload: dict) -> None:
        with self.path.open("a", newline="", encoding="utf-8") as file:
            csv.DictWriter(file, fieldnames=MESSAGE_FIELDS).writerow({
                "path": path,
                "message": json.dumps(payload, separators=(",", ":")),
            })


def _read_messages(path: Path) -> tuple[list[dict], list[list[str]]]:
    """Split an ordered CSV into requests and the HMD logs following each one."""
    requests = []
    logs_by_gap = []
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != MESSAGE_FIELDS:
            raise ValueError("Message CSV must have path and message columns")
        for row in reader:
            payload = json.loads(row["message"])
            if row["path"] == "/request":
                if not isinstance(payload, dict) or any(
                    field not in payload for field in REQUEST_FIELDS
                ):
                    raise ValueError("Request is missing required fields")
                requests.append(payload)
                logs_by_gap.append([])
            elif row["path"] == "/hmd" and logs_by_gap:
                logs_by_gap[-1].append(row["message"])
            else:
                raise ValueError(f"Unexpected message path: {row['path']!r}")
    if not requests or logs_by_gap[-1]:
        raise ValueError("Message CSV must end with a request")
    return requests, logs_by_gap[:-1]


def _make_request(row: dict[str, str], base_url: str) -> tuple[urllib.request.Request, dict[str, str]]:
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


def _decode_timeout(status: int, body: bytes) -> dict:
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


def _decrypt_response(status: int, body: bytes, cipher) -> dict:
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


def _save_responses(path: Path, responses: list[dict]) -> None:
    """Keep completed results available even if a later request fails."""
    path.write_text(json.dumps(responses, indent=2) + "\n", encoding="utf-8")


def _send_log_before_next_request(number: int, request_count: int,
                                  request_started: float, interval_ms: int,
                                  messages_by_gap: list[list[str]],
                                  sender: LogSender | None,
                                  sent_messages: SentMessages) -> None:
    """Space sends and upload this gap's HMD logs before the next request."""
    interval_seconds = interval_ms / 1000
    time.sleep(max(0, request_started + interval_seconds - time.monotonic()))
    if number == request_count or sender is None:
        return
    messages = messages_by_gap[number - 1]
    for log_number, message in enumerate(messages, start=1):
        log_started = time.monotonic()
        try:
            sent_messages.record("/hmd", json.loads(message))
            sender.send(message)
        except (ValueError, KeyError, TypeError, OSError,
                urllib.error.URLError, TimeoutError) as error:
            raise RequestError(
                f"HMD log {log_number}/{len(messages)} between requests "
                f"{number} and {number + 1}: {error}", number
            ) from error
        time.sleep(max(0, log_started + interval_seconds - time.monotonic()))


def send_requests(message_csv: Path, base_url: str, response_file: Path,
                  interval_ms: int = 300,
                  allow_timeout: bool = False,
                  stop_on_timeout: bool = False,
                  request_timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
                  quiet_every: int | None = None,
                  quiet_seconds: float = 0) -> int:
    """Send authorized requests and check normal or shut-off responses."""
    if interval_ms < 1:
        raise ValueError("interval_ms must be positive")
    if stop_on_timeout and not allow_timeout:
        raise ValueError("stop_on_timeout requires allow_timeout")
    if request_timeout_seconds <= 0:
        raise ValueError("request_timeout_seconds must be positive")
    if quiet_every is not None and quiet_every < 1:
        raise ValueError("quiet_every must be positive")
    if quiet_seconds < 0:
        raise ValueError("quiet_seconds must be non-negative")
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as error:
        raise RuntimeError("Install dependencies: python3 -m pip install -r Test-Suite/requirements.txt") from error
    context = ssl._create_unverified_context()  # Prototype HTTPS certificate.
    cipher = AESGCM(bytes.fromhex(DEFAULT_KEY))
    completed = 0
    saved_responses = []

    rows, logs_by_gap = _read_messages(message_csv)
    log_sender = LogSender(base_url, DEFAULT_KEY) if any(logs_by_gap) else None

    _save_responses(response_file, saved_responses)
    sent_messages = SentMessages(message_csv)
    detail = "responses or timeouts checked" if allow_timeout else "responses decrypted"
    show_progress("Request", 0, len(rows), detail)
    for number, row in enumerate(rows, start=1):
        try:
            client_ip = row["X-Forwarded-For"]
            if client_ip not in AUTHORIZED_CLIENT_IPS:
                raise ValueError(f"{client_ip} is not an authorized client")
            request, request_record = _make_request(row, base_url)
            sent_at = time.monotonic()
            sent_messages.record("/request", request_record)
            status, body = read_response(
                request, context, f"Request {number}", request_timeout_seconds
            )

            if allow_timeout and status == 504:
                result = _decode_timeout(status, body)
            else:
                result = _decrypt_response(status, body, cipher)
            saved_response = {
                "request_number": number,
                "request": request_record,
                "response": result,
            }
            if allow_timeout:
                saved_response["http_status"] = status
            saved_responses.append(saved_response)
            _save_responses(response_file, saved_responses)
        except InvalidTag as error:
            raise RequestError(f"request {number}: response authentication failed", completed) from error
        except (ValueError, KeyError, TypeError, UnicodeError, OSError, binascii.Error,
                urllib.error.URLError, TimeoutError) as error:
            raise RequestError(f"request {number}: {error}", completed) from error

        completed += 1
        show_progress("Request", completed, len(rows), detail)
        if stop_on_timeout and status == 504:
            break
        _send_log_before_next_request(
            number, len(rows), sent_at, interval_ms, logs_by_gap, log_sender,
            sent_messages,
        )
        if quiet_every is not None and number < len(rows) and number % quiet_every == 0:
            print(f"\nStorage idle window after request {number}: {quiet_seconds:g}s")
            time.sleep(quiet_seconds)
    return completed


def send_denied_requests(message_csv: Path, base_url: str, response_file: Path,
                         interval_ms: int = 300) -> int:
    """Send unauthorized requests and confirm that none returns log data."""
    if interval_ms < 1:
        raise ValueError("interval_ms must be positive")
    context = ssl._create_unverified_context()  # Prototype HTTPS certificate.
    completed = 0
    saved_responses = []

    rows, logs_by_gap = _read_messages(message_csv)
    log_sender = LogSender(base_url, DEFAULT_KEY) if any(logs_by_gap) else None

    _save_responses(response_file, saved_responses)
    sent_messages = SentMessages(message_csv)
    show_progress("Request", 0, len(rows), "requests blocked")
    for number, row in enumerate(rows, start=1):
        try:
            client_ip = row["X-Forwarded-For"]
            if client_ip in AUTHORIZED_CLIENT_IPS:
                raise ValueError(f"{client_ip} is an authorized client")
            request, request_record = _make_request(row, base_url)
            sent_at = time.monotonic()
            sent_messages.record("/request", request_record)
            status, body = read_response(request, context, f"Request {number}")

            # The firewall drops these requests. The ground station returns
            # HTTP 504 with this JSON body after waiting for a reply.
            _decode_timeout(status, body)

            saved_responses.append({
                "request_number": number,
                "request": request_record,
                "http_status": status,
                "response_body": body.decode("utf-8"),
            })
            _save_responses(response_file, saved_responses)
        except (ValueError, KeyError, TypeError, UnicodeError, OSError,
                urllib.error.URLError, TimeoutError) as error:
            raise RequestError(f"request {number}: {error}", completed) from error

        completed += 1
        show_progress("Request", completed, len(rows), "requests blocked")
        _send_log_before_next_request(
            number, len(rows), sent_at, interval_ms, logs_by_gap, log_sender,
            sent_messages,
        )
    return completed


def send_mixed_requests(message_csv: Path, base_url: str, response_file: Path,
                        interval_ms: int = 300,
                        expect_shutdown: bool = True) -> int:
    """Check each mixed response against the three-request shutdown policy."""
    if interval_ms < 1:
        raise ValueError("interval_ms must be positive")
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as error:
        raise RuntimeError("Install dependencies: python3 -m pip install -r Test-Suite/requirements.txt") from error
    cipher = AESGCM(bytes.fromhex(DEFAULT_KEY))
    context = ssl._create_unverified_context()  # Prototype HTTPS certificate.

    rows, logs_by_gap = _read_messages(message_csv)
    log_sender = LogSender(base_url, DEFAULT_KEY) if any(logs_by_gap) else None
    streak = 0
    had_reset = False
    had_reset_after_two = False
    trigger_index = None
    for index, row in enumerate(rows):
        if row["X-Forwarded-For"] not in AUTHORIZED_CLIENT_IPS:
            streak += 1
        else:
            had_reset = had_reset or streak > 0
            had_reset_after_two = had_reset_after_two or streak == 2
            streak = 0
        if streak == 3:
            trigger_index = index
            break
    if expect_shutdown:
        if trigger_index is None or not had_reset or not any(
            row["X-Forwarded-For"] in AUTHORIZED_CLIENT_IPS
            for row in rows[trigger_index + 1:]
        ):
            raise ValueError("Test 4 needs a reset, then three unauthorized requests in a row followed by an authorized request")
    elif trigger_index is not None or not had_reset_after_two:
        raise ValueError("Test 5 needs two unauthorized requests followed by an authorized request, with no three-request streak")

    completed = 0
    streak = 0
    communication_off = False
    saved_responses = []
    _save_responses(response_file, saved_responses)
    sent_messages = SentMessages(message_csv)
    show_progress("Request", 0, len(rows), "policy checks passed")
    for number, row in enumerate(rows, start=1):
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
            request, request_record = _make_request(row, base_url)
            sent_at = time.monotonic()
            sent_messages.record("/request", request_record)
            status, body = read_response(request, context, f"Request {number}")

            if status == 200:
                result = _decrypt_response(status, body, cipher)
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
            _save_responses(response_file, saved_responses)
            if not passed:
                raise ValueError(
                    f"expected {'timeout' if expect_timeout else 'encrypted response'}, "
                    f"received HTTP {status}"
                )
        except (InvalidTag, ValueError, KeyError, TypeError, UnicodeError,
                OSError, binascii.Error, urllib.error.URLError, TimeoutError) as error:
            raise RequestError(f"request {number}: {error}", completed) from error

        completed += 1
        show_progress("Request", completed, len(rows), "policy checks passed")
        _send_log_before_next_request(
            number, len(rows), sent_at, interval_ms, logs_by_gap, log_sender,
            sent_messages,
        )
    return completed
