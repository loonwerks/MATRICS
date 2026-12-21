# Hardened Status AADL Change Report for v1 to v2

## Comparison basis

| Item | Value |
|---|---|
| Baseline | [Status v1 Hardened AADL model](Status_v1/Hardened) |
| Target | [Status v2 Hardened AADL model](Status_v2/Hardened/AADL-Model) |

This source comparison covers AADL types, structure, connections, flows, and
properties, along with AGREE contracts and Resolute claims.

## Summary

Status v2 carries forward the v1 checkpoint design of one head-mounted display
(HMD) and one hardened ground station.

Most of the v2 changes fill in the necessary implementation details for the ground station. The model now says what each message contains, which process handles Wi-Fi and disk access, and how those processes are scheduled. Requests still pass through the firewall before analysis, and reports pass through the report monitor before transmission. V2 spells out how the ground station stores encrypted logs and how one log monitor alert reaches both the stored data and the response path.

AGREE and Resolute were rerun on the v2 AADL model. The AGREE changes below
describe how the contracts apply to the new messages and component boundaries.
The Resolute changes identify the revised paths, message types, and storage owner.

## How the Ground Station Handles Messages

### Wi-Fi and Incoming HMD Logs

V2 puts the external Wi-Fi connection in a C virtual machine (VM) called
`wifiDriverVM`. The existing Wi-Fi driver still routes received messages and
controls outgoing traffic after an alert. Both processes sit inside
`wifiDriver_sys`.

The receive and send ports now declare what they carry. A received Wi-Fi message
contains a client ID, a 256-character route field, and an encrypted log frame.
A sent Wi-Fi message contains the client ID and an encrypted response frame.
The route field is used at the receiving side of the Wi-Fi driver. Internal
requests and responses carry the client ID. Bluetooth and USB receive and send
ports now declare a fixed 100-byte placeholder message, `DummyMessage.Impl`.
The HMD device subcomponents use the same shared Wi-Fi and Bluetooth port types.

The v1 decryptor received and returned a `Log.Impl`. V2 gives it an encrypted
log at its input and a plaintext `Log.Impl` at its output. The decryptor still
passes the resulting log to `dataManager`.

### Reading and Writing HMD Logs

In v1, `dataManager` had direct access to the on-disk log array. V2 puts disk
access in a separate C VM called `dataStorage`. Both processes sit inside
`dataManager_sys`. The new storage process owns the 100-record encrypted log
array, has read/write access to it through `log_data`, and keeps the existing
confidentiality and AES-GCM properties on the stored data.

The model describes three exchanges inside `dataManager_sys`.

| Exchange | What the message carries |
|---|---|
| Write a log | `dataManager` sends one encrypted log and the guard ID, device ID, and timestamp that identify the file. |
| Read logs | `dataManager` sends the full analysis request to `dataStorage`. |
| Return stored logs | `dataStorage` returns the client ID, request criteria, record count, up to ten encrypted records, and the information needed to request the next batch. |

The model names stored files using `g<guardID>_d<deviceID>_t<timestamp>.hmdlog`.
It assumes each guard has one active device, and that device generates at most
one log per millisecond. The top-level HMD log flow ends at the data manager
system. Inside that system, separate flow declarations describe how the
plaintext log leads to an encrypted write and how the storage process receives it.

### Requests and Reports

The firewall still receives requests from the Wi-Fi driver and passes trusted
requests to `dataAnalysis`. The report monitor sees requests from the Wi-Fi
driver before the firewall filters them. When `dataAnalysis` asks for logs, the
same request goes to `dataManager` and `logMonitor`. V2 carries the client ID
and the full request criteria through these exchanges.

The storage path is modeled to return encrypted records for `dataManager` to
decrypt. The plaintext result goes through `logMonitor` to `dataAnalysis`.
The encryptor then takes the plaintext analysis report and sends an encrypted
Wi-Fi message through `reportMonitor`, the Wi-Fi driver, and the Wi-Fi VM.

### Zeroizing Logs and Responses After an Alert

The v1 log monitor sent one alert to `dataManager`. The v2 log monitor sends
two events at the same time, for the same alert condition. The event named
`alert_out` tells `dataManager` to clear the contents of later requested
responses. The event named `storage_alert_out` tells `dataStorage` to clear
the stored logs. Each event has its own connection through `dataManager_sys`.
The report monitor has a separate alert connection to the Wi-Fi driver to stop
outgoing reports.

## What the Messages Contain

| Item | Status v1 | Status v2 |
|---|---|---|
| Client information | Separate source and destination IDs | One 32-bit client ID carried with requests and responses |
| HMD log | Timestamp, user ID, suspect counts, and yaw, pitch, and roll | Timestamp, guard and device IDs, HMD position and orientation, and up to 15 target observations |
| Target observation | Suspects represented by aggregate counts | Target ID, location relative to the HMD, and an assessment of `Unreviewed`, `Safe`, or `Threat` |
| Analysis request | Integer fields for request ID, analysis type, user ID, and time bounds | Named analysis type, guard ID, inclusive start and end times, and a target ID for target history |
| Analysis response | An array of 60 logs with request and multipart fields. The separate report carried 100 bytes. | The client ID, original request criteria, a count of valid logs, up to ten logs, and fields for asking for the next batch |

HMD and target positions use signed millimeters. HMD orientation uses four
integer quaternion components scaled by 1,000,000. Timestamps and request bounds
use 64-bit millisecond values on the same time base. The named analysis types are
`All_Records`, `Threat_Only`, `Safe_Only`, `Unreviewed_Only`, and
`Target_History`.

When `moreAvailable` is true, `nextStartTime` identifies the timestamp of
the first matching log left out of the response. The client can use that
timestamp as the inclusive start time of the next request. AGREE specifies what
these fields contain after zeroization.

### Sizes Used in the Model

V2 gives logs and responses separate AES-128-GCM message formats. Both contain a
12-byte nonce, a 16-byte authentication tag, and a 4-byte field that records the
actual ciphertext length.

| Item | Size in the AADL model |
|---|---:|
| Encrypted log message | 4,096 bytes, including room for 4,064 bytes of ciphertext |
| Encrypted response message | 24,576 bytes, including room for 24,544 bytes of ciphertext |
| Target observations in one log | 300 bytes for 15 observations |
| Plaintext response log array | 3,520 bytes for ten logs, including alignment padding |
| One stored log record | 4,112 bytes for the encrypted log and 16 bytes of file information |
| Encrypted response log array | 41,120 bytes for ten stored records |
| On-disk log array | 411,200 bytes for 100 stored records |

## AGREE Contracts

| ID | Guarantee | Status in v2 | What changed |
|---|---|---|---|
| A1 | `dataManager:Zeroize_Payload` | Updated | A request at or after zeroization still requires a cleared response payload. V1's zeroization check covered the log entries. V2 also checks that the request criteria are null, the log count and next start time are zero, and `moreAvailable` is false. The null request uses `All_Records` with zero IDs and times. The null log has zero values for its timestamp, IDs, position, orientation, and target count. Its target slots contain null targets assessed as `Unreviewed`. The thread and its enclosing system both state the guarantee. |
| A2 | `dataManager:Zeroize_Cache` | Updated | Now `dataStorage:Zeroize_Cache`. From the zeroize event onward, v1's check required null logs in the modeled plaintext cache. V2's check requires zero nonce, ciphertext, and authentication tag bytes in every modeled stored record. The AADL ports and flows describe writes, retrieval, and decryption of stored records. The link between the modeled cache and files on disk is outside this guarantee. |
| A3 | `logMonitor:Alert` | Updated | V1 sent one alert on a response without a valid request. V2 sends two events together, one to the data manager and one to storage. A request and response can still arrive in the same step. If the monitor looks back for a request, v2 requires one that arrived on its own, with no intervening response. |
| A4 | `logMonitor:Forward_Response` | Updated | V1 forwarded a response when the current request check passed. V2 forwards responses only while no alert has ever been sent. The forwarded response must still match the one the monitor received. |
| A5 | `reportMonitor:Alert1` | Updated | Now part of `reportMonitor:Alert`. A report without a valid request remains an alert trigger. The combined rule sends an alert when either trigger applies. This resolves the v1 conflict when one rule required an alert and the other forbade it. |
| A6 | `reportMonitor:Alert2` | Updated | Now part of `reportMonitor:Alert`. The threshold remains three requests without a report. |
| A7 | `reportMonitor:Forward_Report` | Updated | The monitor still requires a valid request, a trusted destination, and a count below the three-request threshold. V2 checks the client ID for trust. A request and report can arrive in the same step. An earlier request must have arrived on its own, with no intervening report. V2 omits the requirement that the forwarded report equal the received report. The separate AGREE check on the encryptor-to-monitor connection (`c19`) checks the event, header, nonce, tag, and ciphertext length. The AADL connection carries the complete message. |
| A8 | `decryptor:Payload_Decrypted` | Updated | V1 required the input and output logs to differ. When an encrypted log arrives, v2 requires the input and output to satisfy the abstract AES-128-GCM decryption relation. |
| A9 | `encryptor:Payload_Encrypted` | Updated | V1 required the input and output payloads to differ. When an analysis response arrives, v2 requires the input and output payloads to satisfy the abstract AES-128-GCM encryption relation. |
| A10 | `encryptor:Header_Unencrypted` | Same | Both versions require the outgoing header to equal the incoming header. In v2 that header carries the client ID. |
| A11 | `firewall:Forward_Request` | Updated | The firewall still forwards an allowed request unchanged and blocks other requests. V2 uses the client ID in place of the source field and replaces the four placeholder allow-list entries with `192.168.1.101` through `192.168.1.104`. |
| A12 | `wifiDriver:Process_Report` | Updated | The driver still stops sending reports from the first alert onward. Before an alert, v1 required a send event when a report arrived. V2 also requires the outgoing message to match the report the driver received. |

## Resolute Claims

| ID | Claim | Status in v2 | What changed |
|---|---|---|---|
| R1 | `is_seL4_compliant` | Same | Still checks the hardened software system `cpuSW`. The system now contains the Wi-Fi and storage VM processes. |
| R1.a | `is_seL4_compliant` (processor binding) | Same | The helper `is_seL4_component` still checks the target's processor bindings for the seL4 OS property. The ground-station software retains its physical CPU binding. |
| R1.b | `each_thread_in_separate_process` | Same | Still checks for one thread per process. The new VM processes add two processes to the hierarchy that the rule checks. |
| R2 | `is_firewalled` | Updated | Still checks firewall placement before `dataAnalysis` for `AnalysisRequest.Impl`. The firewall-to-analysis connection changes from `c23` to `c22`. |
| R2.a | `firewall_exists` | Updated | Still checks that the firewall connects directly to `dataAnalysis`. The claim now passes `c22` to the check. |
| R2.b | `component_not_bypassed` (firewall) | Same | Still checks whether an analysis request can bypass the firewall. |
| R3 | `is_monitored_gated` (log responses) | Updated | The claim follows `dataManager` into its new subsystem and checks `AnalysisResponse.Impl` in place of `ResponseLog.Impl`. The alert-port check changes as described in R3.b. |
| R3.a | `monitor_exists` (log monitor) | Same | The claim still looks for a monitor upstream of the analysis component. The model performs this lookup within `is_monitored_gated`. |
| R3.b | `alert_connected` (log monitor) | Updated | The rule now checks for a connection from `alert_out` in place of `alert`. The separate `storage_alert_out` connection is outside this check. |
| R3.c | `component_not_bypassed` (log monitor) | Updated | The bypass check now follows `AnalysisResponse.Impl` in place of `ResponseLog.Impl`. |
| R4 | `is_monitored_gated` (outbound reports) | Updated | The claim follows the internal Wi-Fi driver into its new subsystem and checks `OutgoingWifiMessage.Impl` in place of `AnalysisReport.Impl`. The alert-port check changes as described in R4.b. |
| R4.a | `monitor_exists` (report monitor) | Updated | The claim still looks for a monitor upstream of the Wi-Fi driver. The model performs this lookup within `is_monitored_gated`, using the Wi-Fi driver inside the new subsystem. |
| R4.b | `alert_connected` (report monitor) | Updated | The rule now checks for a connection from `alert_out` in place of `alert`. |
| R4.c | `component_not_bypassed` (report monitor) | Updated | The bypass check follows `OutgoingWifiMessage.Impl` to the Wi-Fi driver inside its new subsystem. |
| R5 | `is_message_encrypted` | Updated | The claim now checks `OutgoingWifiMessage.Impl` in place of `AnalysisReport.Impl`, using the internal Wi-Fi driver process. |
| R6 | `uses_authorized_communication` | Updated | The claim follows the data manager into its new subsystem and identifies the Wi-Fi VM thread as the authorized communications driver. |
| R7 | `confidential_data_secure_storage` | Updated | The claim now identifies `dataStorage` as the trusted thread with access to the stored log array. V1 named `dataManager`. |
| R7.a | `single_access` (trusted access) | Updated | The source implements this check in `trusted_data_access`. It still counts data-access connections to the named trusted thread, which is now `dataStorage`. |
| R7.b | `data_secured` | Same | Still checks for an `Encrypted` property when confidential data is bound to on-disk memory. The array now belongs to `dataStorage` and retains the `AES_GCM` property. |

## AADL Source-file Summary

| File | Status | Summary |
|---|---|---|
| `Common.aadl` | Changed | Typed device ports, fixed-width HMD and request fields, distinct log and response frames, and encrypted storage records |
| `GroundStation.aadl` | Changed | Processor timing, virtual processor and storage bindings, typed interfaces, AGREE contracts, and updated Resolute arguments |
| `Hardened_SW.aadl` | Changed | Wi-Fi and storage VM processes, nested subsystems, domains, paths, and AGREE monitor and encryption contracts |
| `MATRICS_Model_Transformations.aadl` | Changed | IPv4 allow list, fixed array metadata, AGREE null constants and abstract AES-GCM relations, and the Resolute alert-port lookup |
| `Status_v1.aadl` → `Status_v2.aadl` | Renamed | The package name is the sole source change. The checkpoint still connects HMD Wi-Fi send to ground-station receive and models the TCP binding, TLS property, and two end-to-end flows |
| `HMD.aadl` | Unchanged | Byte-identical |
| `HMD_Computer.aadl` | Unchanged | Byte-identical |
| `HMD_HUD.aadl` | Unchanged | Byte-identical |
| `MATRICS_Properties.aadl` | Changed | Named bounds for targets per log and logs per response |

## HAMR Note

Status v2 adds GUMBO contracts and scheduling assignments to aid code generation. Rather than proving the GUMBO contracts as a direct reflection of the AGREE contracts, we directly map the AGREE guarantees to code in the [GUARANTEE_TO_CODE_MAPPING.md](Status_v2/Hardened/GUARANTEE_TO_CODE_MAPPING.md).
