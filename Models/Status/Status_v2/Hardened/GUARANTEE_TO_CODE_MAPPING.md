# Model Guarantee to Code Implementation Mapping

This file maps each guarantee in the model to where the guarantee is implementated within the code-base.

## Resolute Guarantees

| Resolute Guarantee # | Model Guarantee | seL4 Configuration |
|---|---|---|---|
| R1 | **is_seL4_compliant**<br>"Component cpuSW is seL4 compliant" |  |
| R1.a | **is_seL4_compliant**<br>"Component cpuSW is only bound to a processor that has the 'seL4' OS property" |  |
| R1.b | **each_thread_in_separate_process**<br>"Each thread is contained in a separate process" |  |
| R2 | **is_firewalled**<br>"Firewall is properly added to component dataAnalysis" |  |
| R2.a | **firewall_exists**<br>"Checks whether firewall is connected to dataAnalysis" |  |
| R2.b | **component_not_bypassed**<br>"No communication path avoids the firewall" |  |
| R3 | **is_monitored_gated**<br>"Monitor is properly added to dataManager" |  |
| R3.a | **monitor_exists**<br>"Checks whether monitor exists between dataManager and dataAnalysis" |  |
| R3.b | **alert_connected**<br>"Monitor's alert is properly connected to dataManager" |  |
| R3.c | **component_not_bypassed**<br>"No communication path avoids the logMonitor" |  |
| R4 | **is_monitored_gated**<br>"Monitor is properly added to encryptor" |  |
| R4.a | **monitor_exists**<br>"Checks whether monitor exists between encryptor and wifiDriver" |  |
| R4.b | **alert_connected**<br>"Monitor's alert is properly connected to wifiDriver" |  |
| R4.c | **component_not_bypassed**<br>"No communication path avoids the reportMonitor" |  |
| R5 | **is_message_encrypted**<br>"Message AnalysisReport on component wifiDriver is encrypted" |  |
| R6 | **uses_authorized_communication**<br>"Component dataManager only communicates using wifiDriver communication driver" |  |
| R7 | **confidential_data_secure_storage**<br>"Confidential data is only accessible by dataManager and is encrypted if stored on-disk" |  |
| R7.a | **single_access**<br>"Confidential data is only accessible by dataManager" |  |
| R7.b | **data_secured**<br>"Data is stored on disk and encrypted" |  |

## AGREE Guarantees

| AGREE Guarantee # | Model Guarantee | Verus | Code |
|---|---|---|---|
| A1 | **dataManager:Zeroize_Payload**<br>"Zeroize outgoing responses once alert is received and when a request has been made" |  |  |
| A2 | **dataManager:Zeroize_Cache**<br>"Zeroize cache once an alert is received" |  |  |
| A3 | **logMonitor:Alert**<br>"Send an alert if more than one response is received without a request" |  |  |
| A4 | **logMonitor:Forward_Response**<br>"Only forward a response if the alert has never been triggered" |  |  |
| A5 | **reportMonitor:Alert1**<br>"Send an alert if more than one report is received without a request" |  |  |
| A6 | **reportMonitor:Alert2**<br>"Send an alert if 3 or more requests are received without a report." |  |  |
| A7 | **reportMonitor:Forward_Report**<br>"Only forward a report if a valid request has been made and it is to a trusted destination" |  |  |
| A8 | **decryptor:Payload_Decrypted**<br>"Outgoing payload is decrypted" |  |  |
| A9 | **encryptor:Payload_Encrypted**<br>"Outgoing payload is encrypted" |  |  |
| A10 | **encryptor:Header_Unencrypted**<br>"Outgoing header is not encrypted" |  |  |
| A11 | **firewall:Forward_Request**<br>"Only forward a request if it is from a trusted source" |  |  |
| A12 | **wifiDriver:Process_Report**<br>"Stop outgoing communication once an alert has been received" |  |  |
