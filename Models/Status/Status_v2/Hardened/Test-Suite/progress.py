"""Small single-line progress display for the test suite."""

import sys


BAR_WIDTH = 20
LINE_WIDTH = 78


def show_progress(stage: str, current: float, total: float, detail: str = "") -> None:
    """Replace the current terminal line with a 20-character progress bar."""
    fraction = min(1.0, current / total) if total else 1.0
    filled = round(BAR_WIDTH * fraction)
    bar = "#" * filled + "-" * (BAR_WIDTH - filled)
    line = f"{stage:<7} [{bar}] {int(current):>3}/{int(total):<3} {detail[:25]}"
    # Carriage return replaces the previous status; padding erases old text.
    sys.stdout.write("\r" + line.ljust(LINE_WIDTH))
    sys.stdout.flush()
