"""Generate ordered HMD uploads and analysis requests for the test suite."""

import csv
import json
import math
import random
import secrets
import time
from pathlib import Path


MESSAGE_FIELDS = ("path", "message")
GUARD_COUNT = 10
DEVICE_COUNT = 5

# Fixed target positions in millimeters, relative to the room origin.
ROOM_TARGETS = (
    (101, 2000, 1000, 1200),
    (102, -1500, 2500, 800),
    (103, 3000, -1000, 1500),
)
# Matches the ground station firewall allow list.
AUTHORIZED_CLIENT_IPS = (
    "192.168.1.101", "192.168.1.102", "192.168.1.103", "192.168.1.104",
)
UNAUTHORIZED_CLIENT_IPS = (
    "192.168.1.201", "192.168.1.202", "192.168.1.203", "192.168.1.204",
)
ANALYSIS_TYPES = (
    "All_Records", "Threat_Only", "Safe_Only", "Unreviewed_Only",
    "Target_History",
)


def write_messages(output: Path, messages: list[tuple[str, dict]]) -> None:
    """Write each endpoint path beside its JSON message, preserving order."""
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=MESSAGE_FIELDS)
        writer.writeheader()
        for path, message in messages:
            writer.writerow({
                "path": path,
                "message": json.dumps(message, separators=(",", ":")),
            })


def make_hmd_logs(count: int, period_ms: int, seed: int) -> list[dict]:
    """Create plausible HMD messages with independent device positions."""
    rng = random.Random(seed)
    start_ms = time.time_ns() // 1_000_000
    positions = {}
    assessments = {}
    logs = []
    for index in range(count):
        # Visit each guard and device pair before repeating one.
        guard_id = index % GUARD_COUNT + 1
        device_id = (index // GUARD_COUNT) % DEVICE_COUNT + 1
        hmd_id = (guard_id, device_id)
        if hmd_id not in positions:
            positions[hmd_id] = (
                rng.randint(-500, 500), rng.randint(-500, 500),
                rng.uniform(-math.pi, math.pi),
            )
        x, y, yaw = positions[hmd_id]
        x = max(-3000, min(3000, x + rng.randint(-50, 50)))
        y = max(-3000, min(3000, y + rng.randint(-50, 50)))
        z = 1600 + rng.randint(-20, 20)
        yaw += rng.uniform(-0.02, 0.02)
        positions[hmd_id] = (x, y, yaw)

        targets = []
        for target_id, tx, ty, tz in ROOM_TARGETS:
            key = (guard_id, device_id, target_id)
            previous = assessments.get(key)
            if previous is None:
                assessment = "Unreviewed"
            elif previous == "Unreviewed":
                assessment = rng.choice(("Safe", "Threat"))
            elif rng.random() < 0.05:
                assessment = "Unreviewed"  # Reopen an occasional review.
            else:
                assessment = previous
            assessments[key] = assessment
            targets.append({
                "targetID": target_id,
                "locationX": tx - x, "locationY": ty - y, "locationZ": tz - z,
                "assessment": assessment,
            })

        logs.append({
            "timestamp": start_ms + index * period_ms,
            "guardID": guard_id,
            "deviceID": device_id,
            "hmdPosition": {
                "positionX": x, "positionY": y, "positionZ": z,
                "orientationX": 0, "orientationY": 0,
                # Yaw-only quaternion scaled for the AADL type.
                "orientationZ": round(math.sin(yaw / 2) * 1_000_000),
                "orientationW": round(math.cos(yaw / 2) * 1_000_000),
            },
            "targetCount": len(targets),
            "targets": targets,
        })
    return logs


def make_requests(logs: list[dict], seed: int, client_ips: tuple[str, ...],
                   shuffle_clients: bool, request_count: int) -> list[dict]:
    """Build requests over the planned HMD log timestamps and targets."""
    logs_by_guard = {}
    for log in logs:
        guard = logs_by_guard.setdefault(
            log["guardID"], {"times": [], "target_ids": set()}
        )
        guard["times"].append(log["timestamp"])
        guard["target_ids"].update(target["targetID"] for target in log["targets"])

    times = [timestamp for guard in logs_by_guard.values()
             for timestamp in guard["times"]]
    default_time = time.time_ns() // 1_000_000
    first_time = min(times, default=default_time)
    last_time = max(times, default=default_time)
    rng = random.Random(seed)
    analysis_types = list(ANALYSIS_TYPES)
    client_ips = list(client_ips)
    rng.shuffle(analysis_types)
    if shuffle_clients:
        rng.shuffle(client_ips)

    requests = []
    for index in range(request_count):
        guard_id = index % GUARD_COUNT + 1
        guard_logs = logs_by_guard.get(guard_id)
        guard_times = sorted(guard_logs["times"]) if guard_logs else []
        analysis_type = analysis_types[index % len(analysis_types)]
        target_id = ""
        if analysis_type == "Target_History":
            target_ids = (
                sorted(guard_logs["target_ids"]) if guard_logs
                else [target[0] for target in ROOM_TARGETS]
            )
            target_id = rng.choice(target_ids)
        requests.append({
            "X-Forwarded-For": client_ips[index % len(client_ips)],
            "analysisType": analysis_type,
            "guardID": str(guard_id),
            "startTime": str(guard_times[0] if guard_times else first_time),
            "endTime": str(guard_times[-1] if guard_times else last_time),
            "targetID": str(target_id) if target_id else "",
        })
    return requests


def generate_messages(output: Path, seed: int,
                      client_ips: tuple[str, ...] = AUTHORIZED_CLIENT_IPS,
                      shuffle_clients: bool = True,
                      request_count: int = 10,
                      max_logs_per_gap: int = 20,
                      hmd_log_count: int = 0,
                      period_ms: int = 300) -> int:
    """Write HMD uploads alone or requests interleaved with HMD uploads.

    A zero request count produces the HMD-only Test 1 input. Return the number
    of requests, or the number of HMD logs for that case.
    """
    if request_count == 0:
        logs = make_hmd_logs(hmd_log_count, period_ms, seed)
        messages = [("/hmd", log) for log in logs]
        count = len(logs)
    else:
        gap_counts = [secrets.randbelow(max_logs_per_gap + 1)
                      for _ in range(request_count - 1)]
        logs = make_hmd_logs(sum(gap_counts), period_ms, secrets.randbits(64))
        requests = make_requests(logs, seed, client_ips, shuffle_clients, request_count)
        messages = []
        log_index = 0
        for index, request in enumerate(requests):
            messages.append(("/request", request))
            if index < len(gap_counts):
                next_index = log_index + gap_counts[index]
                messages.extend(("/hmd", log) for log in logs[log_index:next_index])
                log_index = next_index
        count = len(requests)
    write_messages(output, messages)
    return count
