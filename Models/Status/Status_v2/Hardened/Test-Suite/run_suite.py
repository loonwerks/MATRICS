"""Run the test suite on QEMU or Raspberry Pi 4B."""

import argparse
import ipaddress
import subprocess
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from verify_usb import verify_all_usb_files_encrypted, wait_for_usb_visibility

TEST_DIR = Path(__file__).resolve().parent
REPO_ROOT = TEST_DIR.parent
TEST_NUMBERS = (1, 2, 3, 4, 5, 6, 7)
HELLO_WAIT_SECONDS = 180

def ground_station_ready(base_url: str) -> bool:
    """Wait for the Wi-Fi guest to answer hello before running a test."""
    print("Waiting for the ground station to be ready to receive messages", flush=True)
    deadline = time.monotonic() + HELLO_WAIT_SECONDS
    context = ssl._create_unverified_context()
    last_error = "No Response"
    while True:
        try:
            with urllib.request.urlopen(
                base_url + "/hello", timeout=2, context=context
            ) as response:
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


if __name__ == "__main__":
     target = "qemu"
     base_url = "https://localhost:8443"
          
     parser = argparse.ArgumentParser(description="Run the test suite for either QEMU or RPI4B")
     parser.add_argument("--qemu", action="store_true", help="use local QEMU")
     parser.add_argument("--rpi4b", action="store_true", help="use a Raspberry Pi 4B")
     parser.add_argument("--ip", help="Raspberry Pi 4B IPv4 address (requires --rpi4b)")
     args = parser.parse_args()
     if args.rpi4b:
          if not args.ip:
               parser.error("--rpi4b requires --ip <ip>")
          try:
               address = ipaddress.IPv4Address(args.ip)
          except ipaddress.AddressValueError:
               parser.error("--ip must be a valid IPv4 address")
          target = "rpi4b"
          base_url = f"https://{address}"
     elif args.ip:
          parser.error("--ip can only be used with --rpi4b")

     results = {}
     if target == "rpi4b":
          usb_precheck_result = None
          if not ground_station_ready(base_url):
               sys.exit(2)
          for number in TEST_NUMBERS:
               if number == 6:
                    try:
                         input(
                              "\nRestart the Raspberry Pi 4B with a loader.img compiled with: make CONFIG=rpi4b-dataAnalysis-bug.mk\n"
                              "Then press Enter here to continue: "
                         )
                    except EOFError:
                         print("\nStopped: bug build confirmation requires interactive input.", file=sys.stderr)
                         sys.exit(2)
                    if not ground_station_ready(base_url):
                         sys.exit(2)
               elif number == 7:
                    try:
                         wait_for_usb_visibility(USB_VISIBILITY_WAIT_SECONDS)
                         location = input(
                              "\nPress Enter to continue OR\n"
                              "power down the Raspberry Pi, plug its USB into this computer, and "
                              "enter the mounted USB directory to check its contents: "
                         ).strip()
                    except EOFError:
                         print("\nStopped: USB check prompt requires interactive input.", file=sys.stderr)
                         sys.exit(2)
                    if location:
                         try:
                              checked_files = verify_all_usb_files_encrypted(
                                   timeout_seconds=0, visibility_wait_seconds=0,
                                   usb_mount=Path(location).expanduser(),
                              )
                              usb_precheck_result = True
                              print(f"\nUSB: PASS ({checked_files} encrypted HMD logs checked)")
                         except (OSError, ValueError) as error:
                              usb_precheck_result = False
                              print(f"\nUSB: FAIL ({error})")
                    else:
                         print("USB encryption check skipped.")
                    try:
                         input(
                              "\nIf you moved the USB, eject it from this computer "
                              "and reconnect it to the Raspberry Pi 4B. "
                              "Restart with a loader.img compiled with: "
                              "make CONFIG=rpi4b-dataStorage-malware.mk\n"
                              "Then press Enter here to continue: "
                         )
                    except EOFError:
                         print("\nStopped: malware build confirmation requires interactive input.", file=sys.stderr)
                         sys.exit(2)
                    if not ground_station_ready(base_url):
                         sys.exit(2)

               print(f"\n=== Running Test {number} of {len(TEST_NUMBERS)} ===", flush=True)
               result = subprocess.run(
                    [sys.executable, str(TEST_DIR / f"run_test{number}.py"),
                    "--base-url", base_url],
                    cwd=REPO_ROOT,
                    check=False,
               )
               if number == 1 and result.returncode == 2:
                    sys.exit(2)
               results[number] = result.returncode == 0
               print(f"\nTest {number}: {'PASS' if results[number] else 'FAIL'}", flush=True)
               if number == 1 and not ground_station_ready(base_url):
                    sys.exit(2)

               if number == 3 or number == 4: # Restart the ground station after tests 3 and 4
                    try:
                         input(
                              "\nRestart the Raspberry Pi 4B with a loader.img compiled with: make CONFIG=rpi4b.mk\n"
                              "Then press Enter here to continue: "
                         )
                    except EOFError:
                         print("\nStopped: restart confirmation requires interactive input.", file=sys.stderr)
                         sys.exit(2)
                    if not ground_station_ready(base_url):
                         sys.exit(2)
               if number == 7:
                    try:
                         input(
                              "\nPower down the Raspberry Pi 4B, insert the USB into a computer,\n"
                               "and verify all data is zeroized.\n"
                              "Then press Enter here to continue: "
                         )
                    except EOFError:
                         print("\nStopped: bug build confirmation requires interactive input.", file=sys.stderr)
                         sys.exit(2)

          print("\n=== Suite results ===")
          for number in TEST_NUMBERS:
               print(f"Test {number}: {'PASS' if results[number] else 'FAIL'}")
          print(f"USB content: {('PASS' if usb_precheck_result else 'FAIL') if usb_precheck_result is not None else 'SKIPPED'}")
          print(f"Passed {sum(results.values())}/{len(TEST_NUMBERS)} tests.")
          if all(results.values()) and usb_precheck_result is not False:
               sys.exit(0)
          else:
               sys.exit(1)
     elif target == "qemu":
          usb_passed = False
          if not ground_station_ready(base_url):
               sys.exit(2)
          for number in TEST_NUMBERS:
               if number == 6:
                    try:
                         input(
                              "\nIn the QEMU terminal, press ctrl+a, then x to exit QEMU.\n"
                              "Restart the ground station with: make CONFIG=qemu-dataAnalysis-bug.mk qemu\n"
                              "Then press Enter here to continue: "
                         )
                    except EOFError:
                         print("\nStopped: bug build confirmation requires interactive input.", file=sys.stderr)
                         sys.exit(2)
                    if not ground_station_ready(base_url):
                         sys.exit(2)
               elif number == 7:
                    # Check the normal build before Test 7 intentionally wipes the USB.
                    print("\n=== Checking all USB files for encrypted content ===", flush=True)
                    try:
                         checked_files = verify_all_usb_files_encrypted()
                         usb_passed = True
                         print(f"\nUSB: PASS ({checked_files} files checked; nonempty content looks encrypted)")
                    except (OSError, ValueError) as error:
                         print(f"\nUSB: FAIL ({error})")
                    try:
                         input(
                              "\nIn the QEMU terminal, press ctrl+a, then x to exit QEMU.\n"
                              "Restart the ground station with: make CONFIG=qemu-dataStorage-malware.mk qemu\n"
                              "Then press Enter here to continue: "
                         )
                    except EOFError:
                         print("\nStopped: malware build confirmation requires interactive input.", file=sys.stderr)
                         sys.exit(2)
                    if not ground_station_ready(base_url):
                         sys.exit(2)

               print(f"\n=== Running Test {number} of {len(TEST_NUMBERS)} ===", flush=True)
               result = subprocess.run(
                    [sys.executable, str(TEST_DIR / f"run_test{number}.py"),
                    "--base-url", base_url],
                    cwd=REPO_ROOT,
                    check=False,
               )
               results[number] = result.returncode == 0
               print(f"\nTest {number}: {'PASS' if results[number] else 'FAIL'}", flush=True)

               if number == 3 or number == 4: # Restart the ground station after tests 3 and 4
                    try:
                         input(
                              "\nIn the QEMU terminal, press ctrl+a, then x to exit QEMU.\n"
                              "Restart the ground station with: make CONFIG=qemu.mk qemu\n"
                              "Then press Enter here to continue: "
                         )
                    except EOFError:
                         print("\nStopped: restart confirmation requires interactive input.", file=sys.stderr)
                         sys.exit(2)
                    if not ground_station_ready(base_url):
                         sys.exit(2)

          print("\n=== Suite results ===")
          for number in TEST_NUMBERS:
               print(f"Test {number}: {'PASS' if results[number] else 'FAIL'}")
          print(f"USB content: {'PASS' if usb_passed else 'FAIL'}")
          print(f"Passed {sum(results.values())}/{len(TEST_NUMBERS)} tests.")
          if all(results.values()) and usb_passed:
               sys.exit(0)
          else:
               sys.exit(1)
