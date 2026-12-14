# Test Suite

This suite tests the [Ground Station](../Ground-Station/README.md) running in QEMU.

## Dependencies

- Python 3 with pip to run the tests.
- Docker (with Docker Compose) to build and run the Ground Station.

## Tests

| Test | Scenario | Desired observation |
| --- | --- | --- |
| Test 1 | Send 100 HMD logs. | Data sent by an HMD is stored on-disk and encrypted. |
| Test 2 | Send authorized requests (while HMD logs continue to arrive). | Each request returns an encrypted response. |
| Test 3 | Send only unauthorized requests (while HMD logs continue to arrive). | Each request times out without returning any log data. |
| Test 4 | Send authorized and unauthorized requests, including three unauthorized requests in a row (while HMD logs continue to arrive). | Initially, valid encrypted responses, but after three unauthorized requests, all later requests time out. |
| Test 5 | Send authorized and unauthorized requests with no more than two unauthorized requests in a row (while HMD logs continue to arrive). | Authorized requests still receive encrypted responses, while unauthorized requests time out. |
| Test 6 | Equivalent to Test 2, but with malware present in the dataStorage VM that tries to serve an unsolicited response. | The Ground Station stops responding and the on-disk storage (i.e., the USB image) is zeroized. |

The tests recreate their request, HMD log, and response files in this folder on each run.

## Running the Test Suite on the QEMU Ground Station

1. Start the [Ground Station](../Ground-Station/README.md) in QEMU by navigating to `Ground-Station/` and performing the following:
   ```sh
   docker compose run --remove-orphans -P ground_station
   make RECREATE_USB_IMG=1 CONFIG=qemu.mk qemu
   ```
2. In another terminal (outside the Docker container from Step 1), install the Python dependency and run the suite from this folder:

   ```sh
   python3 -m pip install -r requirements.txt
   python3 run_suite.py --qemu
   ```

3. Follow the prompts as the test suite script proceeds through tests 1-6.

## Running the Test Suite on the Raspberry Pi 4B Ground Station

To-Do