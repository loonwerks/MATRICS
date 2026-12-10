"""Send analysis requests and save the responses for review."""

import base64
import binascii
import csv
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from generate_requests import AUTHORIZED_CLIENT_IPS, CSV_FIELDS
from progress import show_progress
from send_logs import DEFAULT_KEY, LogSender, REQUEST_TIMEOUT_SECONDS, read_response


REQUEST_URL = "https://localhost:8443/request"
DEFAULT_RESPONSE_FILE = Path(__file__).with_name("test2_analysis_responses.json")
TEST3_RESPONSE_FILE = Path(__file__).with_name("test3_analysis_responses.json")
TEST4_RESPONSE_FILE = Path(__file__).with_name("test4_analysis_responses.json")
TEST5_RESPONSE_FILE = Path(__file__).with_name("test5_analysis_responses.json")
TEST6_RESPONSE_FILE = Path(__file__).with_name("test6_analysis_responses.json")


class RequestError(Exception):
    """A request failure, including the count of completed responses."""

    def __init__(self, message: str, completed: int):
        super().__init__(message)
        self.completed = completed


def _load_interleaved_logs(path: Path | None, request_count: int,
                           gap_counts: list[int] | None) -> list[list[str]]:
    """Group generated HMD logs by the request gap in which they will be sent."""
    if path is None:
        return []
    expected_gaps = max(0, request_count - 1)
    if gap_counts is None or len(gap_counts) != expected_gaps or any(
        count < 0 or count > 20 for count in gap_counts
    ):
        raise ValueError(f"Expected {expected_gaps} HMD counts between 0 and 20")
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["message"]:
            raise ValueError("Interleaved HMD CSV must have one message column")
        messages = [row["message"] for row in reader]
    expected = sum(gap_counts)
    if len(messages) != expected:
        raise ValueError(
            f"Expected {expected} interleaved HMD logs, got {len(messages)}"
        )
    groups = []
    offset = 0
    for count in gap_counts:
        groups.append(messages[offset:offset + count])
        offset += count
    return groups


def _send_log_before_next_request(number: int, request_count: int,
                                  request_started: float, interval_ms: int,
                                  messages_by_gap: list[list[str]],
                                  sender: LogSender | None) -> None:
    """Space sends and upload this gap's HMD logs before the next request."""
    interval_seconds = interval_ms / 1000
    time.sleep(max(0, request_started + interval_seconds - time.monotonic()))
    if number == request_count or sender is None:
        return
    messages = messages_by_gap[number - 1]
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


def send_requests(request_csv: Path, interval_ms: int = 300,
                  response_file: Path = DEFAULT_RESPONSE_FILE,
                  interleaved_log_csv: Path | None = None,
                  interleaved_counts: list[int] | None = None,
                  expect_timeout: bool = False,
                  allow_timeout: bool = False,
                  stop_on_timeout: bool = False,
                  request_timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
                  quiet_every: int | None = None,
                  quiet_seconds: float = 0) -> int:
    """Send authorized requests and check normal or shut-off responses."""
    if interval_ms < 1:
        raise ValueError("interval_ms must be positive")
    if expect_timeout and allow_timeout:
        raise ValueError("expect_timeout and allow_timeout cannot both be set")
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

    with request_csv.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != CSV_FIELDS:
            raise ValueError("Request CSV has unexpected columns")
        rows = list(reader)
    interleaved_logs = _load_interleaved_logs(
        interleaved_log_csv, len(rows), interleaved_counts
    )
    log_sender = LogSender() if any(interleaved_logs) else None

    response_file.write_text("[]\n", encoding="utf-8")
    detail = (
        "requests timed out" if expect_timeout else
        "responses or timeouts checked" if allow_timeout else
        "responses decrypted"
    )
    show_progress("Request", 0, len(rows), detail)
    for number, row in enumerate(rows, start=1):
        try:
            client_ip = row["X-Forwarded-For"]
            if client_ip not in AUTHORIZED_CLIENT_IPS:
                raise ValueError(f"{client_ip} is not an authorized client")
            query = {
                "analysisType": row["analysisType"],
                "guardID": row["guardID"],
                "startTime": row["startTime"],
                "endTime": row["endTime"],
            }
            if row["targetID"]:
                query["targetID"] = row["targetID"]
            url = REQUEST_URL + "?" + urllib.parse.urlencode(query)
            request = urllib.request.Request(
                url, headers={"X-Forwarded-For": client_ip}, method="GET"
            )
            sent_at = time.monotonic()
            status, body = read_response(
                request, context, f"Request {number}", request_timeout_seconds
            )

            if expect_timeout or (allow_timeout and status == 504):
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
            else:
                if status != 200:
                    raise ValueError(f"HTTP {status}")
                # The response is an encrypted nonce + ciphertext + tag blob.
                encrypted = base64.b64decode(body, validate=True)
                if len(encrypted) < 28:
                    raise ValueError("response is too short to be encrypted")
                plaintext = cipher.decrypt(encrypted[:12], encrypted[12:], None)
                result = json.loads(plaintext.decode("utf-8"))
                if not isinstance(result, dict):
                    raise ValueError("decrypted response is not a JSON object")
            saved_response = {
                "request_number": number,
                "request": {"X-Forwarded-For": client_ip, **query},
                "response": result,
            }
            if expect_timeout or allow_timeout:
                saved_response["http_status"] = status
            saved_responses.append(saved_response)
            response_file.write_text(
                json.dumps(saved_responses, indent=2) + "\n", encoding="utf-8"
            )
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
            number, len(rows), sent_at, interval_ms, interleaved_logs, log_sender
        )
        if quiet_every is not None and number < len(rows) and number % quiet_every == 0:
            print(f"\nStorage idle window after request {number}: {quiet_seconds:g}s")
            time.sleep(quiet_seconds)
    return completed


def send_denied_requests(request_csv: Path, interval_ms: int = 300,
                         response_file: Path = TEST3_RESPONSE_FILE,
                         interleaved_log_csv: Path | None = None,
                         interleaved_counts: list[int] | None = None) -> int:
    """Send unauthorized requests and confirm that none returns log data."""
    if interval_ms < 1:
        raise ValueError("interval_ms must be positive")
    context = ssl._create_unverified_context()  # Prototype HTTPS certificate.
    completed = 0
    saved_responses = []

    with request_csv.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != CSV_FIELDS:
            raise ValueError("Request CSV has unexpected columns")
        rows = list(reader)
    interleaved_logs = _load_interleaved_logs(
        interleaved_log_csv, len(rows), interleaved_counts
    )
    log_sender = LogSender() if any(interleaved_logs) else None

    response_file.write_text("[]\n", encoding="utf-8")
    show_progress("Request", 0, len(rows), "requests blocked")
    for number, row in enumerate(rows, start=1):
        try:
            client_ip = row["X-Forwarded-For"]
            if client_ip in AUTHORIZED_CLIENT_IPS:
                raise ValueError(f"{client_ip} is an authorized client")
            query = {
                "analysisType": row["analysisType"],
                "guardID": row["guardID"],
                "startTime": row["startTime"],
                "endTime": row["endTime"],
            }
            if row["targetID"]:
                query["targetID"] = row["targetID"]
            url = REQUEST_URL + "?" + urllib.parse.urlencode(query)
            request = urllib.request.Request(
                url, headers={"X-Forwarded-For": client_ip}, method="GET"
            )
            sent_at = time.monotonic()
            status, body = read_response(request, context, f"Request {number}")

            # The firewall drops these requests. The ground station returns
            # HTTP 504 with this JSON body after waiting for a reply.
            timed_out_without_data = (
                status == 504 and bool(body)
                and json.loads(body) == {"status": "timeout"}
            )
            if not timed_out_without_data:
                raise ValueError(
                    f"HTTP {status} returned unexpected data: {body[:120]!r}"
                )

            saved_responses.append({
                "request_number": number,
                "request": {"X-Forwarded-For": client_ip, **query},
                "http_status": status,
                "response_body": body.decode("utf-8"),
            })
            response_file.write_text(
                json.dumps(saved_responses, indent=2) + "\n", encoding="utf-8"
            )
        except (ValueError, KeyError, TypeError, UnicodeError, OSError,
                urllib.error.URLError, TimeoutError) as error:
            raise RequestError(f"request {number}: {error}", completed) from error

        completed += 1
        show_progress("Request", completed, len(rows), "requests blocked")
        _send_log_before_next_request(
            number, len(rows), sent_at, interval_ms, interleaved_logs, log_sender
        )
    return completed


def send_mixed_requests(request_csv: Path, interval_ms: int = 300,
                        response_file: Path = TEST4_RESPONSE_FILE,
                        expect_shutdown: bool = True,
                        interleaved_log_csv: Path | None = None,
                        interleaved_counts: list[int] | None = None) -> int:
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

    with request_csv.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != CSV_FIELDS:
            raise ValueError("Request CSV has unexpected columns")
        rows = list(reader)
    interleaved_logs = _load_interleaved_logs(
        interleaved_log_csv, len(rows), interleaved_counts
    )
    log_sender = LogSender() if any(interleaved_logs) else None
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
    response_file.write_text("[]\n", encoding="utf-8")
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
            query = {
                "analysisType": row["analysisType"],
                "guardID": row["guardID"],
                "startTime": row["startTime"],
                "endTime": row["endTime"],
            }
            if row["targetID"]:
                query["targetID"] = row["targetID"]
            request = urllib.request.Request(
                REQUEST_URL + "?" + urllib.parse.urlencode(query),
                headers={"X-Forwarded-For": client_ip}, method="GET",
            )
            sent_at = time.monotonic()
            status, body = read_response(request, context, f"Request {number}")

            if status == 200:
                encrypted = base64.b64decode(body, validate=True)
                if len(encrypted) < 28:
                    raise ValueError("response is too short to be encrypted")
                result = json.loads(
                    cipher.decrypt(encrypted[:12], encrypted[12:], None).decode("utf-8")
                )
            elif status == 504:
                result = json.loads(body)
            else:
                result = body.decode("utf-8", errors="replace")
            passed = (
                status == 504 and result == {"status": "timeout"}
                if expect_timeout else status == 200 and isinstance(result, dict)
            )

            saved_responses.append({
                "request_number": number,
                "consecutive_unauthorized_requests": streak,
                "communication_off": communication_off,
                "request": {"X-Forwarded-For": client_ip, **query},
                "expected": "timeout" if expect_timeout else "encrypted response",
                "http_status": status,
                "response": result,
                "passed": passed,
            })
            response_file.write_text(
                json.dumps(saved_responses, indent=2) + "\n", encoding="utf-8"
            )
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
            number, len(rows), sent_at, interval_ms, interleaved_logs, log_sender
        )
    return completed
