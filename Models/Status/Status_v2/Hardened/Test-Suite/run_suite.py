"""Run all five HMD tests, pausing to restart the ground station as needed."""

import subprocess
import sys
from pathlib import Path

from verify_usb import DEFAULT_USB_IMAGE, verify_all_usb_files_encrypted


TEST_DIR = Path(__file__).resolve().parent
REPO_ROOT = TEST_DIR.parent
TEST_NUMBERS = (1, 2, 3, 4, 5)
RESTART_AFTER = (3, 4)


def main() -> int:
    """Run every test and report which ones passed."""
    results = {}
    for number in TEST_NUMBERS:
        print(f"\n=== Running Test {number} of {len(TEST_NUMBERS)} ===", flush=True)
        result = subprocess.run(
            [sys.executable, str(TEST_DIR / f"run_test{number}.py")],
            cwd=REPO_ROOT,
            check=False,
        )
        results[number] = result.returncode == 0
        print(f"\nTest {number}: {'PASS' if results[number] else 'FAIL'}", flush=True)

        if number in RESTART_AFTER:
            try:
                input("\nRestart the ground station, then press Enter to continue: ")
            except EOFError:
                print("\nStopped: restart confirmation requires interactive input.", file=sys.stderr)
                return 2

    print("\n=== Checking all USB files for encrypted content ===", flush=True)
    try:
        encrypted_files = verify_all_usb_files_encrypted(DEFAULT_USB_IMAGE)
        usb_passed = True
        print(f"\nUSB: PASS ({encrypted_files} files matched the encrypted record layout)")
    except (OSError, ValueError) as error:
        usb_passed = False
        print(f"\nUSB: FAIL ({error})")

    print("\n=== Suite results ===")
    for number in TEST_NUMBERS:
        print(f"Test {number}: {'PASS' if results[number] else 'FAIL'}")
    print(f"USB encryption: {'PASS' if usb_passed else 'FAIL'}")
    print(f"Passed {sum(results.values())}/{len(TEST_NUMBERS)} tests.")
    return 0 if all(results.values()) and usb_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
