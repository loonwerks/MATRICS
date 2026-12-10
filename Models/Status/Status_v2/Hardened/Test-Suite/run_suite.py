"""Run six HMD tests, pausing for restarts and the malware build."""

import subprocess
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from verify_usb import DEFAULT_USB_IMAGE, verify_all_usb_files_encrypted


TEST_DIR = Path(__file__).resolve().parent
REPO_ROOT = TEST_DIR.parent
TEST_NUMBERS = (1, 2, 3, 4, 5, 6)
RESTART_AFTER = (3, 4)
HELLO_URL = "https://localhost:8443/hello"
HELLO_WAIT_SECONDS = 60


def wait_for_hello() -> bool:
    """Wait for the Wi-Fi guest to answer locally before running a test."""
    print("Waiting for the ground station to answer /hello...", flush=True)
    deadline = time.monotonic() + HELLO_WAIT_SECONDS
    context = ssl._create_unverified_context()
    last_error = "no response"
    while True:
        try:
            with urllib.request.urlopen(HELLO_URL, timeout=2, context=context) as response:
                if response.status == 200 and response.read() == b"hello":
                    print("Ground station is ready.", flush=True)
                    return True
                last_error = f"unexpected HTTP {response.status} or response body"
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last_error = str(error)
        if time.monotonic() >= deadline:
            print(f"Ground station did not answer /hello: {last_error}", file=sys.stderr)
            return False
        time.sleep(1)


def main() -> int:
    """Run every test and report which ones passed."""
    results = {}
    usb_passed = False
    if not wait_for_hello():
        return 2
    for number in TEST_NUMBERS:
        if number == 6:
            # Check the normal build before Test 6 intentionally wipes the USB.
            print("\n=== Checking all USB files for encrypted content ===", flush=True)
            try:
                checked_files = verify_all_usb_files_encrypted(DEFAULT_USB_IMAGE)
                usb_passed = True
                print(f"\nUSB: PASS ({checked_files} files checked; nonempty content looks encrypted)")
            except (OSError, ValueError) as error:
                print(f"\nUSB: FAIL ({error})")
            try:
                input(
                    "\nBuild with CONFIG=qemu-dataStorage-malware.mk and boot with the same usb.img "
                    "(leave RECREATE_USB_IMG unset), "
                    "then press Enter to run Test 6: "
                )
            except EOFError:
                print("\nStopped: malware build confirmation requires interactive input.",
                      file=sys.stderr)
                return 2
            if not wait_for_hello():
                return 2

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
            if not wait_for_hello():
                return 2

    print("\n=== Suite results ===")
    for number in TEST_NUMBERS:
        print(f"Test {number}: {'PASS' if results[number] else 'FAIL'}")
    print(f"USB content: {'PASS' if usb_passed else 'FAIL'}")
    print(f"Passed {sum(results.values())}/{len(TEST_NUMBERS)} tests.")
    return 0 if all(results.values()) and usb_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
