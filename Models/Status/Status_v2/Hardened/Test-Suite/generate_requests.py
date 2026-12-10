"""Create analysis requests from HMD logs for a chosen set of client IPs."""

import csv
import json
import random
import time
from pathlib import Path

from generate_logs import ROOM_TARGETS

DEFAULT_REQUEST_CSV = Path(__file__).with_name("test2_analysis_requests.csv")
TEST3_REQUEST_CSV = Path(__file__).with_name("test3_analysis_requests.csv")
TEST4_REQUEST_CSV = Path(__file__).with_name("test4_analysis_requests.csv")
TEST5_REQUEST_CSV = Path(__file__).with_name("test5_analysis_requests.csv")
TEST6_REQUEST_CSV = Path(__file__).with_name("test6_analysis_requests.csv")

# Matches the firewall allow list in cpuSw_firewall_firewall_app.rs.
AUTHORIZED_CLIENT_IPS = (
    "192.168.1.101",
    "192.168.1.102",
    "192.168.1.103",
    "192.168.1.104",
)
UNAUTHORIZED_CLIENT_IPS = (
    "192.168.1.201",
    "192.168.1.202",
    "192.168.1.203",
    "192.168.1.204",
)
ANALYSIS_TYPES = (
    "All_Records",
    "Threat_Only",
    "Safe_Only",
    "Unreviewed_Only",
    "Target_History",
)
CSV_FIELDS = (
    "X-Forwarded-For", "analysisType", "guardID",
    "startTime", "endTime", "targetID",
)
def generate_requests(log_csv: Path, request_csv: Path, seed: int,
                      client_ips: tuple[str, ...] = AUTHORIZED_CLIENT_IPS,
                      shuffle_clients: bool = True,
                      request_count: int = 10) -> int:
    """Write requests cycling through ten guards and the planned logs."""
    if not client_ips:
        raise ValueError("At least one client IP is required")
    if request_count < 1:
        raise ValueError("request_count must be positive")
    logs_by_guard = {}
    with log_csv.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            log = json.loads(row["message"])
            guard_logs = logs_by_guard.setdefault(
                log["guardID"], {"times": [], "target_ids": set()}
            )
            guard_logs["times"].append(log["timestamp"])
            guard_logs["target_ids"].update(
                target["targetID"] for target in log["targets"]
            )

    all_times = [timestamp for guard in logs_by_guard.values()
                 for timestamp in guard["times"]]
    default_time = time.time_ns() // 1_000_000
    first_time = min(all_times, default=default_time)
    last_time = max(all_times, default=default_time)

    rng = random.Random(seed)
    analysis_types = list(ANALYSIS_TYPES)
    client_ips = list(client_ips)
    rng.shuffle(analysis_types)
    if shuffle_clients:
        rng.shuffle(client_ips)

    with request_csv.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for index in range(request_count):
            guard_id = index % 10 + 1
            guard_logs = logs_by_guard.get(guard_id)
            times = sorted(guard_logs["times"]) if guard_logs else []
            analysis_type = analysis_types[index % len(analysis_types)]
            target_id = ""
            if analysis_type == "Target_History":
                target_ids = (
                    sorted(guard_logs["target_ids"]) if guard_logs
                    else [target[0] for target in ROOM_TARGETS]
                )
                target_id = rng.choice(target_ids)
            writer.writerow({
                "X-Forwarded-For": client_ips[index % len(client_ips)],
                "analysisType": analysis_type,
                "guardID": guard_id,
                "startTime": times[0] if times else first_time,
                "endTime": times[-1] if times else last_time,
                "targetID": target_id,
            })
    return request_count
