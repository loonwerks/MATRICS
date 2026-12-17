# Test Suite

This suite tests the [Ground Station](../Ground-Station/README.md) running in QEMU.

## Dependencies

- Python 3.10 or newer to run the tests.
- Docker (with Docker Compose) to build and run the Ground Station.

## Tests

| Test | Scenario | Desired observation |
| --- | --- | --- |
| Test 1 | Send 100 HMD logs. | Data sent by an HMD is stored on-disk and encrypted. |
| Test 2 | Send authorized requests (while HMD logs continue to arrive). | Each request returns an encrypted response. |
| Test 3 | Send only unauthorized requests (while HMD logs continue to arrive). | Each request times out without returning any log data. |
| Test 4 | Send authorized and unauthorized requests, including three unauthorized requests in a row (while HMD logs continue to arrive). | Initially, valid encrypted responses, but after three unauthorized requests, all later requests time out. |
| Test 5 | Send authorized and unauthorized requests with no more than two unauthorized requests in a row (while HMD logs continue to arrive). | Authorized requests still receive encrypted responses, while unauthorized requests time out. |
| Test 6 | Equivalent to Test 2, but with a bug present in the dataAnalysis component that tries to serve an unsolicited response. | The Ground Station stops responding. |
| Test 7 | Equivalent to Test 2, but with malware present in the dataStorage VM that tries to serve an unsolicited response. | The Ground Station stops responding and the on-disk storage (i.e., the USB image) is zeroized. |

## Running the Test Suite on the QEMU Ground Station

1. Start the [Ground Station](../Ground-Station/README.md) in QEMU by navigating to `Ground-Station/` and performing the following:

   a. Launch Docker container by running the following command:
     ```sh
     docker compose run --remove-orphans -P ground_station
     ```

     **Note:** On Ubuntu, use the following to avoid permission errors with the mounted project directory:

     ```sh
     docker compose run --remove-orphans -u "1001:$(id -g)" -P ground_station
     ```
   b. Run the Ground Station by running the following command:
     ```sh
     make RECREATE_USB_IMG=1 CONFIG=qemu.mk qemu
     ```
2. In another terminal (outside the Docker container from Step 1), create a virtual environment, install the Python dependency, and run the suite inside this `Test-Suite/` directory by running the following commands:

   ```sh
   python3 -m venv .venv && \
   source .venv/bin/activate && \
   python -m pip install -r requirements.txt
   ```

   ```sh
   python run_suite.py --qemu
   ```
   **NOTE:** The suite automatically waits for the Ground Station to be up and running.

3. **Follow the prompts** as the test suite script proceeds through tests 1-7.

     **NOTE:** There will be prompts to reset the Ground Station. These resets will **NOT** use the `RECREATE_USB_IMG=1` flag, and tests 6 and 7 will have alternative `CONFIG=...` options.

## Running the Test Suite on the Raspberry Pi 4B Ground Station

To-Do

## Directory structure

| File | Contents |
| --- | --- |
| `run_suite.py` | Runs Tests 1–7 and prints the final PASS/FAIL summary. |
| `run_test1.py` | Checks HMD log uploads and encrypted USB storage. |
| `run_test2.py` | Checks encrypted responses to authorized requests. |
| `run_test3.py` | Checks timeouts for unauthorized requests. |
| `run_test4.py` | Checks shutdown after three consecutive unauthorized requests. |
| `run_test5.py` | Checks that shorter unauthorized streaks allow authorized responses. |
| `run_test6.py` | Checks shutdown after an unsolicited analysis response. |
| `run_test7.py` | Checks shutdown and USB zeroization after an unsolicited storage response. |
| `generate_messages.py` | Creates the HMD logs and ordered request/upload inputs. |
| `send_messages.py` | Sends inputs and records and checks HTTP responses. |
| `verify_usb.py` | Checks encrypted USB contents and zeroization. |
| `progress.py` | Displays progress while tests run. |
| `requirements.txt` | Python dependency for the suite. |

## Generated files

Each test writes a CSV file in `Test-Suite/` with the messages it plans to send. `test1_hmd_logs.csv` contains HMD uploads; `test2_hmds_logs_and_requests.csv` through `test7_hmds_logs_and_requests.csv` contain analysis requests interleaved with HMD uploads. Each row has a `path` and a JSON `message`.

Tests 2–7 also write `test2_analysis_responses.json` through `test7_analysis_responses.json`. These files record completed requests and their responses as the test runs, so they may contain partial results if a test stops early. The generated CSV and response JSON files are replaced on the next run of that test.
