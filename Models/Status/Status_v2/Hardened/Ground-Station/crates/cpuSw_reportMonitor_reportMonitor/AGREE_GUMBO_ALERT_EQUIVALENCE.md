# reportMonitor: AGREE and GUMBO alert equivalence

The [AADL AGREE and GUMBO contracts](../../../AADL-Model/Hardened_SW.aadl) and [generated C2PO formula](src/component/spec.c2po) describe the same alert condition, subject to the bounded history described below.

## Model clauses

AGREE:

```aadl
annex agree {**
    node Counter(i: bool, reset: bool) returns (count: int);
    let
        count = if reset then 0
                else 0 -> if i then pre(count) + 1 else pre(count);
    tel;

    const threshold: int = 3;
    eq is_valid1: bool =
        if event(analysis_request) and event(analysis_report_in)
        then true
        else event(analysis_report_in) => Yesterday(
            Since(not(event(analysis_report_in)),
                  event(analysis_request) and not event(analysis_report_in)));
    eq is_invalid2: bool =
        Counter(event(analysis_request), event(analysis_report_in)) >= threshold;

    guarantee Alert "G: Send an alert if a report is received without a valid request or if three or more requests are received without a report." :
        if (event(analysis_report_in) and not(is_valid1)) or is_invalid2
        then event(alert_out)
        else not(event(alert_out));

    guarantee Forward_Report "G: Only forward a report if a valid request has been made and it is to a trusted destination." :
        if event(analysis_report_in) and is_valid1 and not(is_invalid2) and FOUND_IN_ALLOW_LIST(ALLOW_LIST, analysis_report_in.header.client)
        then event(analysis_report_out)
        else not(event(analysis_report_out));
**};
```

GUMBO (the clauses used by the alert and forwarding monitors):

```aadl
annex GUMBO {**
    state
        counter: Base_Types::Integer_32;
    functions
        def Counter(i: Base_Types::Boolean, reset: Base_Types::Boolean,
                    count: Base_Types::Integer_32): Base_Types::Integer_32 :=
            if (reset) s32"0"
            else (if (i) (count + s32"1") else count);
    initialize
        modifies counter;
        guarantee defaultCounter: counter == s32"0";
    compute
        modifies counter;
        guarantee counter_variable:
            counter == Counter(HasEvent(analysis_request),
                               HasEvent(analysis_report_in), In(counter));
    monitor
        guarantee Valid_Response_Request_Behavior:
            (HasEvent(analysis_report_in) ->:
                (HasEvent(analysis_request) or
                 (!HasEvent(analysis_report_in) Since[1, 126144000]
                    (HasEvent(analysis_request) and !HasEvent(analysis_report_in)))))
            and (counter < s32"3");
        guarantee Valid_And_Trusted_Report:
            HasEvent(analysis_report_in) and
            (HasEvent(analysis_request) or
             (!HasEvent(analysis_report_in) Since[1, 126144000]
                (HasEvent(analysis_request) and !HasEvent(analysis_report_in)))) and
            (counter < s32"3");
        alert Valid_Response_Request_Behavior on alert_out;
**};
```

## Why the alerts match

Let **R** mean a report occurs now, **Q** mean a request occurs now, and **C** mean the updated unanswered-request count. AGREE's validity equation can be rewritten:

```text
is_valid1 = if (Q and R) then true
            else (R implies Yesterday(Since(!R, Q and !R)))
          = !R or Q or Yesterday(Since(!R, Q and !R))
```

The GUMBO guarantee combines that predicate with the counter threshold:

```text
Valid_Response_Request_Behavior =
    (R implies (Q or (!R Since[1, 126144000] (Q and !R))))
    and (C < 3)
```

The lower bound of 1 corresponds to AGREE's Yesterday. The right-hand **Q and !R** means a request received with a report validates that report but cannot validate a later one. Thus both “request + report, then report” and “request, report, report” require an alert on the second report if no new request arrives.

AGREE requires an alert when a report is invalid or the count reaches three:

```text
AGREE alert = (R and !is_valid1) or (C >= 3)
            = !Valid_Response_Request_Behavior
```

The GUMBO alert declaration maps a false Valid_Response_Request_Behavior verdict to alert_out. HAMR's [generated alert routing](src/component/r2u2_monitor.rs#L171-L176) calls the alert output API for that false verdict and sends no alert for a true verdict.

## Why forwarding matches

Valid_And_Trusted_Report is true when a report has a current or unused earlier request and C is below three. The [Verus postcondition for handle_r2u2_verdict](src/component/r2u2_monitor.rs#L27-L46) requires analysis_report_out only when a report is present, that property's verdict is true, and the client is on the allow list. Otherwise it requires no forwarded report. This matches AGREE's Forward_Report event condition. The postcondition also requires the forwarded payload to equal the input; AGREE leaves that equality commented out because of the array size.

**History limit:** GUMBO/C2PO look back 126144000 dispatches, equivalent to 365 days at the declared 250 ms period; AGREE's Since is unbounded within an execution. Equivalence assumes a reboot within that window and no request or counter obligation crossing it.
