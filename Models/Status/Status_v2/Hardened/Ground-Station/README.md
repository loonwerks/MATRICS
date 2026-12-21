# Ground Station

This is a HAMR-generated system based on the [AADL model](../AADL-Model/).

## Directory structure

| Directory | Contents |
| --- | --- |
| `components/` | Generated C components and VM integration. |
| `crates/` | Generated Rust components. |
| `attestation/` | Attestation scripts and configuration. |
| `bin/`, `scheduler/`, `types/`, `util/` | Build helpers and shared system code. |

## Dependencies

- Python 3.10 or newer to run the tests.
- Docker (with Docker Compose) to build and run the Ground Station.
- For Raspberry Pi 4B Deployment:
  - Raspberry Pi 4B with 4GB of RAM (with applicable power supply)
  - SD Card and Reader
  - USB to UART TTL Cable
  - USB 3.0 Flash Drive
  - Local WiFi Network

## Running the Ground Station

To run the ground station perform the following:

1. Launch Docker from this directory with the following command:

          docker compose run --remove-orphans -P ground_station

     **NOTE:** On Ubuntu, use the following to avoid permission errors with the mounted project directory:
     ```sh
     docker compose run --remove-orphans -u "1001:$(id -g)" -P ground_station
     ```

2. There are two build targets for the ground station: QEMU and the Raspberry Pi 4B.

     a. To verify the ground station with Verus and run the QEMU instance perform the following command within the Docker container:

          make CONFIG=qemu.mk qemu

     ** Each subsequent run will use the same USB storage. To generate a fresh, empty USB run the following: `make RECREATE_USB_IMG=1 CONFIG=qemu.mk qemu`
     
     b. To verify the ground station with Verus and build the Raspberry Pi 4B image perform the following:

     - Update the cpuSw_wifiDriver_wifiDriverVM_wifiDriver's [rootfs/etc/wpa_supplicant.conf](./components/cpuSw_wifiDriver_wifiDriverVM_wifiDriver/board/rpi4b_4gb/rootfs/etc/wpa_supplicant.conf) to reflect the name and password of your local WiFi network

     - Run `make CONFIG=rpi4b.mk` within the Docker container

     To run on the Raspberry Pi 4B, take the `loader.img` that was just built in the `/build` directory and follow the additional instructions in [RaspberryPi4B-SD-Card](../RaspberryPi4B-SD-Card/README.MD) to load the SD Card for the Raspberry Pi 4B.

> [!NOTE]
>  If switching between QEMU and the Raspberry Pi 4B, delete the `/build` directory and then run `make clobber`.

> [!NOTE]
>  There is an additional option to build the ground station with malware (e.g., qemu-dataStorage-malware.mk, qemu-dataAnalysis-bug.mk, etc.); this is used for testing as described in [Test-Suite](../Test-Suite/README.md). 

3. Wait for the Ground Station to be up and running. The Ground Station should be fully up shortly after observing the following in the terminal window:
     ```sh
     Binding to Flask App with Gunicorn
     [2026-01-01 00:00:34 +0000] [171] [INFO] Starting gunicorn 23.0.0
     [2026-01-01 00:00:34 +0000] [171] [INFO] Listening at: unix:/root/ground_station.sock (171)
     [2026-01-01 00:00:34 +0000] [171] [INFO] Using worker: sync
     [2026-01-01 00:00:34 +0000] [172] [INFO] Booting worker with pid: 172
     ```

4. Send HMD logs or analysis requests to the Ground Station is a little different for both targets: QEMU and the Raspberry Pi 4B.

     a. First, identify the address of the target.

      - On Qemu, the address is https://localhost:8443

      - On the Raspberry Pi 4B, the boot output displayed through UART shows both the default route and the Wi-Fi interface address:

           ```sh
           Show default route (gateway):
           default via 192.168.40.1 dev wlan0
           Show this VM's IP address:
           ... inet 192.168.40.X/24 ... wlan0
           ```

           Use the address after `inet` on `wlan0` (for example, `192.168.40.X`) such that the address is https://192.168.40.X

     b. Run POST /hmd or GET /request requests. For examples of these messages, download [Postman](https://www.postman.com/downloads/) and select `File` >> `Import` with the [Ground Station.postman_collection.json](../Ground%20Station.postman_collection.json).
