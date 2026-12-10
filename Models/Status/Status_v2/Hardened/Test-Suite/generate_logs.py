"""Create HMD logs and save them in a one-column CSV file.

Each CSV row contains one JSON message accepted by the HMD endpoint. Guards and
devices cycle through the requested ID ranges. Each guard/device pair has its
own position. Target assessments begin as Unreviewed and can change as that
HMD observes the target again.
"""

import argparse
import csv
import json
import math
import random
import secrets
import time
from pathlib import Path


DEFAULT_CSV = Path(__file__).with_name("test1_hmd_logs.csv")
TEST2_INTERLEAVED_CSV = Path(__file__).with_name("test2_interleaved_hmd_logs.csv")
TEST3_INTERLEAVED_CSV = Path(__file__).with_name("test3_interleaved_hmd_logs.csv")
TEST4_INTERLEAVED_CSV = Path(__file__).with_name("test4_interleaved_hmd_logs.csv")
TEST5_INTERLEAVED_CSV = Path(__file__).with_name("test5_interleaved_hmd_logs.csv")
TEST6_INTERLEAVED_CSV = Path(__file__).with_name("test6_interleaved_hmd_logs.csv")
# Target positions are fixed points in a room, measured in millimeters.
ROOM_TARGETS = (
    (101, 2000, 1000, 1200),
    (102, -1500, 2500, 800),
    (103, 3000, -1000, 1500),
)


def generate_logs(output: Path, count: int, guard_count: int, device_count: int,
                  period_ms: int, seed: int) -> int:
    """Write plausible HMD messages; a count of zero creates an empty CSV."""
    if count < 0 or period_ms < 1:
        raise ValueError("count must be nonnegative and period-ms positive")
    if not (1 <= guard_count <= 10 and 1 <= device_count <= 5):
        raise ValueError("guard-count must be 1–10 and device-count must be 1–5")

    rng = random.Random(seed)
    start_ms = time.time_ns() // 1_000_000
    hmd_positions = {}
    target_assessments = {}

    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["message"])
        writer.writeheader()
        for index in range(count):
            # Visit every guard/device pair before starting the sequence again.
            guard_id = index % guard_count + 1
            device_id = (index // guard_count) % device_count + 1
            hmd_id = (guard_id, device_id)
            if hmd_id not in hmd_positions:
                hmd_positions[hmd_id] = (
                    rng.randint(-500, 500),
                    rng.randint(-500, 500),
                    rng.uniform(-math.pi, math.pi),
                )
            x, y, yaw = hmd_positions[hmd_id]
            # Change each horizontal coordinate by at most 50 mm.
            x = max(-3000, min(3000, x + rng.randint(-50, 50)))
            y = max(-3000, min(3000, y + rng.randint(-50, 50)))
            z = 1600 + rng.randint(-20, 20)
            yaw += rng.uniform(-0.02, 0.02)
            hmd_positions[hmd_id] = (x, y, yaw)
            targets = []
            for target_id, tx, ty, tz in ROOM_TARGETS:
                assessment_key = (guard_id, device_id, target_id)
                previous = target_assessments.get(assessment_key)
                if previous is None:
                    assessment = "Unreviewed"
                elif previous == "Unreviewed":
                    assessment = rng.choice(("Safe", "Threat"))
                elif rng.random() < 0.05:
                    assessment = "Unreviewed"  # Occasionally reopen a review.
                else:
                    assessment = previous
                target_assessments[assessment_key] = assessment
                targets.append({
                    "targetID": target_id,
                    # Target location is relative to the current HMD position.
                    "locationX": tx - x,
                    "locationY": ty - y,
                    "locationZ": tz - z,
                    "assessment": assessment,
                })
            message = {
                "timestamp": start_ms + index * period_ms,
                "guardID": guard_id,
                "deviceID": device_id,
                "hmdPosition": {
                    "positionX": x, "positionY": y, "positionZ": z,
                    "orientationX": 0, "orientationY": 0,
                    # Yaw-only quaternion scaled by 1,000,000 for the AADL type.
                    "orientationZ": round(math.sin(yaw / 2) * 1_000_000),
                    "orientationW": round(math.cos(yaw / 2) * 1_000_000),
                },
                "targetCount": len(targets),
                "targets": targets,
            }
            writer.writerow({"message": json.dumps(message, separators=(",", ":"))})
    return count


def generate_between_request_logs(output: Path, request_count: int,
                                  max_logs_per_gap: int = 20) -> list[int]:
    """Generate HMD messages for each gap between requests."""
    if not 0 <= max_logs_per_gap <= 20:
        raise ValueError("max_logs_per_gap must be between 0 and 20")
    gap_counts = [secrets.randbelow(max_logs_per_gap + 1)
                  for _ in range(max(0, request_count - 1))]
    generate_logs(output, sum(gap_counts), 10, 5, 300, secrets.randbits(64))
    return gap_counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--guard-count", type=int, default=10)
    parser.add_argument("--device-count", type=int, default=5)
    parser.add_argument("--period-ms", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    count = generate_logs(args.output, args.count, args.guard_count,
                          args.device_count, args.period_ms, args.seed)
    print(f"Generated {count} messages in {args.output}")


if __name__ == "__main__":
    main()
