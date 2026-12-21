# Test Suite

This suite tests the [Ground Station](../Ground-Station/README.md) running in QEMU or on a Raspberry Pi 4B.

## Dependencies

- Python 3.10 or newer to run the tests.
- Docker (with Docker Compose) to build and run the Ground Station.
- For Raspberry Pi 4B:
  - Raspberry Pi 4B with 4GB of RAM (with applicable power supply)
  - SD Card
  - USB to UART TTL Cable
  - USB 3.0 Flash Drive
  - Local WiFi Network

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

1. Start the [Ground Station](../Ground-Station/README.md) in QEMU by navigating to [`Ground-Station/`](../Ground-Station) and performing the following:

   a. Launch Docker container by running the following command:
     ```sh
     docker compose run --remove-orphans -P ground_station
     ```

     **NOTE:** On Ubuntu, use the following to avoid permission errors with the mounted project directory:
     ```sh
     docker compose run --remove-orphans -u "1001:$(id -g)" -P ground_station
     ```

   b. Run the Ground Station by running the following command:
     ```sh
     make RECREATE_USB_IMG=1 CONFIG=qemu.mk qemu
     ```

  > [!NOTE]
  >  If switching between QEMU and the Raspberry Pi 4B, delete the `/build` directory and then run `make clobber`.
2. In another terminal (outside the Docker container from Step 1), create a virtual environment, install the Python dependency, and run the suite inside this `Test-Suite/` directory by running the following commands:

   ```sh
   python3 -m venv .venv && \
   source .venv/bin/activate && \
   python -m pip install -r requirements.txt
   ```

   ```sh
   python run_suite.py --qemu
   ```
  > [!NOTE]
  >  The suite automatically waits (for a max of 3 minutes) for the Ground Station to be up and running.

3. **Follow the prompts** as the test suite script proceeds through tests 1-7.

  > [!NOTE]
  > There will be prompts to reset the Ground Station. These resets will **NOT** use the `RECREATE_USB_IMG=1` flag, and tests 6 and 7 will have alternative `CONFIG=...` options.

**Optional:** Tests can be run individually by the following, where N is test 1, 2, 3, 4, 5, 5, 6, or 7. In this case, the Ground Station must already be up and running.
```sh
python run_testN.py --base-url https://localhost:8443
```


> [!NOTE]
>  The Ground Station should be fully up shortly after observing the following in the terminal window:
>  ```sh
>  Binding to Flask App with Gunicorn
>  [2026-01-01 00:00:34 +0000] [171] [INFO] Starting gunicorn 23.0.0
>  [2026-01-01 00:00:34 +0000] [171] [INFO] Listening at: unix:/root/ground_station.sock (171)
>  [2026-01-01 00:00:34 +0000] [171] [INFO] Using worker: sync
>  [2026-01-01 00:00:34 +0000] [172] [INFO] Booting worker with pid: 172
>  ```

## Running the Test Suite on the Raspberry Pi 4B Ground Station

1. Start the [Ground Station](../Ground-Station/README.md) on the Raspberry Pi 4B by navigating to [`Ground-Station/`](../Ground-Station) and performing the following:

   a. Launch Docker container by running the following command:
     ```sh
     docker compose run --remove-orphans -P ground_station
     ```

    **NOTE:** On Ubuntu, use the following to avoid permission errors with the mounted project directory:
     ```sh
     docker compose run --remove-orphans -u "1001:$(id -g)" -P ground_station
     ```

   b. Run the Ground Station by performing the following:
   
     - Update the cpuSw_wifiDriver_wifiDriverVM_wifiDriver's [rootfs/etc/wpa_supplicant.conf](../Ground-Station/components/cpuSw_wifiDriver_wifiDriverVM_wifiDriver/board/rpi4b_4gb/rootfs/etc/wpa_supplicant.conf) to reflect the name and password of your local WiFi network
   
     - Run `make CONFIG=rpi4b.mk` within the Docker container

     To run on the Raspberry Pi 4B, take the `loader.img` that was just built in the `/build` directory and follow the additional instructions in [RaspberryPi4B-SD-Card](../RaspberryPi4B-SD-Card/README.MD) to load the SD Card for the Raspberry Pi 4B.

     When the Raspberry Pi 4B is booting, note the the address after `inet` on `wlan0` such that the IP address is 192.168.40.X for Step 2 (where X will be replaced with a number):

     ```sh
     Show default route (gateway):
     default via 192.168.40.1 dev wlan0
     Show this VM's IP address:
     ... inet 192.168.40.X/24 ... wlan0
     ```

  > [!NOTE]
  >  If switching between QEMU and the Raspberry Pi 4B, delete the `/build` directory and then run `make clobber`.
2. In another terminal (outside the Docker container from Step 1), create a virtual environment, install the Python dependency, and run the suite inside this `Test-Suite/` directory by running the following commands, replacing 192.168.40.X with the IP address from Step 1:

   ```sh
   python3 -m venv .venv && \
   source .venv/bin/activate && \
   python -m pip install -r requirements.txt
   ```

   ```sh
   python run_suite.py --rpi4b --ip 192.168.40.X
   ```
  > [!NOTE]
  >  The suite automatically waits (for a max of 3 minutes) for the Ground Station to be up and running.

3. **Follow the prompts** as the test suite script proceeds through tests 1-7.

  > [!NOTE]
  > There will be prompts to reset the Ground Station and to verify the contents of the USB (optional). Tests 6 and 7 will have alternative `CONFIG=...` options.

**Optional:** Tests can be run individually by the following, where N is test 1, 2, 3, 4, 5, 5, 6, or 7. In this case, the Ground Station must already be up and running.
```sh
python run_testN.py --base-url https://192.168.40.X
```


> [!NOTE]
>  The Ground Station should be fully up shortly after observing the following in the terminal window:
>  ```sh
>  Binding to Flask App with Gunicorn
>  [2026-01-01 00:00:34 +0000] [171] [INFO] Starting gunicorn 23.0.0
>  [2026-01-01 00:00:34 +0000] [171] [INFO] Listening at: unix:/root/ground_station.sock (171)
>  [2026-01-01 00:00:34 +0000] [171] [INFO] Using worker: sync
>  [2026-01-01 00:00:34 +0000] [172] [INFO] Booting worker with pid: 172
>  ```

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
