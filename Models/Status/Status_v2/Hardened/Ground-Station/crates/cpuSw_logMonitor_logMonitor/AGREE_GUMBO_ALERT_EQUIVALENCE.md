# logMonitor: AGREE and GUMBO alert equivalence

The [AADL AGREE and GUMBO contracts](../../../AADL-Model/Hardened_SW.aadl) and [generated C2PO formula](src/component/spec.c2po) describe the same alert condition, subject to the bounded history described below.

## Model clauses

AGREE:

```aadl
annex agree {**
    eq is_valid: bool =
        if event(request_log) and event(response_log_in)
        then true
        else event(response_log_in) => Yesterday(
            Since(
                not(event(response_log_in)),
                event(request_log) and not(event(response_log_in))
            )
        );

    guarantee Alert "G: Send an alert if a response is received without a request." :
        if event(response_log_in) and not(is_valid)
        then event(alert_out) and event(storage_alert_out)
        else not(event(alert_out)) and not(event(storage_alert_out));

    guarantee Forward_Response "G: Only forward a response if a valid request has been made." :
        if event(response_log_in) and Historically(not(event(alert_out)))
        then event(response_log_out) and (response_log_out = response_log_in)
        else not(event(response_log_out));
**};
```

GUMBO:

```aadl
annex GUMBO{**
    monitor
        guarantee No_Response_Without_Request "G: Every response requires an unused request (bounded to 365 days)" :
            HasEvent(response_log_in) ->:
                (HasEvent(request_log) or
                 (!HasEvent(response_log_in) Since[1, 126144000]
                    (HasEvent(request_log) and !HasEvent(response_log_in))));
        guarantee Historically_No_Alert "G: No alert was ever sent (time out after one year)":
            Historically[0, 126144000] (
                HasEvent(response_log_in) ->:
                    (HasEvent(request_log) or
                     (!HasEvent(response_log_in) Since[1, 126144000]
                        (HasEvent(request_log) and !HasEvent(response_log_in)))));
        alert No_Response_Without_Request on alert_out;
        alert No_Response_Without_Request on storage_alert_out;
**};
```

## Why the alerts match

Let **R** mean a response occurs now and **Q** mean a request occurs now. AGREE accepts a response when Q occurs with it or an earlier request occurred without a response and no response has occurred since. Its validity equation can be rewritten:

```text
is_valid = if (Q and R) then true
           else (R implies Yesterday(Since(!R, Q and !R)))
         = !R or Q or Yesterday(Since(!R, Q and !R))
```

The GUMBO monitor guarantee **No_Response_Without_Request** is that same predicate, with a finite history:

```text
No_Response_Without_Request = R implies (Q or (!R Since[1, 126144000] (Q and !R)))
```

The lower bound of 1 corresponds to AGREE's Yesterday: the historical search ends before the current response. The right-hand side, **Q and !R**, matters too. A request and response in the same dispatch make that response valid, but do not leave a request for a later response. Thus both “request + response, then response” and “request, response, response” alert on the second response if there is no new request.

AGREE requires both alert events exactly when **R and !is_valid**. This is exactly when **No_Response_Without_Request** is false. The two GUMBO alert declarations above map that false verdict to both output ports.

HAMR's [generated alert routing](src/component/r2u2_monitor.rs) calls both output APIs when the No_Response_Without_Request verdict is false. A true verdict sends neither alert. This is the AGREE Alert guarantee.

The separate **Historically_No_Alert** monitor applies bounded Historically to **No_Response_Without_Request**. Since an alert occurs exactly when that guarantee is false, this matches the historical no-alert condition in AGREE's **Forward_Response** guard within the same history window.

The [Verus postcondition for `handle_r2u2_verdict`](src/component/r2u2_monitor.rs#L20-L39) requires `response_log_out` to contain the exact `response_log_in` value when a response is present and the **Historically_No_Alert** verdict is `Some(true)`. In every other case, it requires no forwarded response. This captures AGREE's forwarding condition and payload equality.

**History limit:** GUMBO and C2PO look back 126144000 dispatches, equivalent to 365 days at the declared 250 ms period. AGREE's Since and Historically are unbounded within an execution. Equivalence over an execution therefore assumes a reboot within that window and no request or alert obligation crossing the reboot.
