# `reportMonitor`: AGREE, GUMBO, Implementation, and Verus Contracts

## Conclusion

The AADL GUMBO monitor and C2PO specification express the same alert
condition as AGREE: alert when a report lacks a valid request **or** the
unanswered-request counter reaches three. The generated alert routing emits an
alert for a false monitor verdict. This equivalence is conditional on the
counter states agreeing and the requested history fitting within the 365-day
bound. A request on the first dispatch still makes the AGREE and GUMBO counters
different, as described below.

This document compares the specifications and generated control flow. It does
not claim that Verus proves AGREE–GUMBO equivalence or that the runtime monitor
has been exercised on the target.

## Sources and dispatch order

- The AGREE requirement, AADL GUMBO monitor, and declared 50 ms period are in
  [`Hardened_SW.aadl`](../../../../aadl/Hardened_SW.aadl).
- The later `user_schedule` assignment in
  [`meta.py`](../../meta.py) overrides its earlier schedule for every board.
- The SysML GUMBO compute contract is in
  [`GroundStation.sysml`](../../../../sysml/GroundStation.sysml) under
  `ReportMonitor_t`.
- The corresponding [`spec.c2po`](src/component/spec.c2po) uses the 365-day
  bound.
- [`lib.rs`](src/lib.rs) calls the monitor pre-hook, the application
  `timeTriggered`, and then the monitor post-hook, in that order.
- [`r2u2_monitor.rs`](src/component/r2u2_monitor.rs) loads input presence before
  `timeTriggered`, loads the updated counter afterward, steps R2U2, and emits
  `alert_out` only for a false `Valid_Response_Request_Behavior` verdict.

The application in
[`cpuSw_reportMonitor_reportMonitor_app.rs`](src/component/cpuSw_reportMonitor_reportMonitor_app.rs)
increments `counter` for a request and resets it for a report. When both occur
in one dispatch, the reset wins. Thus the monitor compares the **updated**
counter with three.

## AGREE's required alert

The AADL AGREE annex defines:

```aadl
eq is_invalid2: bool =
    Counter(event(analysis_request), event(analysis_report_in)) >= threshold;

guarantee Alert:
    if (event(analysis_report_in) and not(is_valid1)) or is_invalid2
    then event(alert_out)
    else not(event(alert_out));
```

Here `threshold` is `3`. If `R` means a report occurs, `V` means that report has
a valid current or unused earlier request, and `C` is the updated counter, the
required behavior is:

```text
AGREE alert = (R and not V) or (C >= 3)
```

AGREE's `Counter` resets to zero on a report. Without a report it retains its
count, incrementing for each request. At `C >= 3`, AGREE requires an alert on
that dispatch and on subsequent no-report dispatches until a report resets the
counter.

## Why the monitor alerts on the same condition

The AADL GUMBO monitor and generated C2PO use the same Boolean shape:

```aadl
guarantee Valid_Response_Request_Behavior:
    (HasEvent(analysis_report_in) ->:
        (HasEvent(analysis_request) or
         (!HasEvent(analysis_report_in)
            Since[1, 630720000] HasEvent(analysis_request))))
    and (counter < s32"3");

alert Valid_Response_Request_Behavior on alert_out;
```

Let `P` be the report-validity implication in the first parentheses. Generated
code writes `alert_out` when the property verdict is false, so its alert
condition is:

```text
generated alert = not (P and C < 3)
                = (not P) or (C >= 3)
                = (R and not V) or (C >= 3)
```

When no report occurs, `P` is true by implication, so the counter threshold
alone determines the verdict. When a report occurs, `P` is false precisely
when that report lacks a current or unused earlier request within the history
bound. The final expression is AGREE's `Alert` condition when both counters
have the same value.

### Threshold trace with aligned counters

Start with an idle boot dispatch, so both counters are zero. Deliver one
request on each of the next three dispatches and no report:

| Dispatch | Request | Report | Updated count | AGREE `alert_out` | GUMBO verdict | Generated `alert_out` |
|---|---:|---:|---:|---:|---:|---:|
| Boot idle | No | No | 0 | No | True | No |
| 1 | Yes | No | 1 | No | True | No |
| 2 | Yes | No | 2 | No | True | No |
| 3 | Yes | No | 3 | **Yes** | **False** | **Yes** |
| 4 | No | No | 3 | **Yes** | **False** | **Yes** |

This trace assumes R2U2 supplies the current property verdict. If it supplies
none, the generated `if let Some(truth)` cannot emit the required alert.

The SysML `ReportMonitor_t` compute guarantee has the intended condition:

```text
if ((HasEvent(analysis_report_in) & not is_valid1) or is_invalid2) ?
    MustSend(alert_out) else NoSend(alert_out)
```

Its `is_invalid2` is `counter >= 3`. The AADL and C2PO formulas
encode the same condition by negating the no-alert property through a **false**
verdict.

## Forwarding and the verdict handler

`Valid_And_Trusted_Report` requires a report, a current or unused earlier
request, and `counter < 3`. The
[`handle_r2u2_verdict`](src/component/r2u2_monitor.rs) path forwards the exact
report only for a true verdict **and** an allow-listed
`analysis_report_in.header.client`; otherwise it writes no report output.
That allow-list check is in the handler, despite “Trusted” appearing in the
monitor property's name without a trust predicate in its formula.

The generated post-hook invokes both verdict handlers before writing the alert
event. The first handler (`Valid_Response_Request_Behavior`) has no forwarding
branch. The second handler makes the forwarding decision. The app's Verus
postcondition constrains the counter update, and the handler's Verus
postcondition constrains forwarding. The Boolean equivalence with AGREE `Alert`
comes from the formulas above, rather than those Verus postconditions.

One implementation detail deserves a separate check: the handler calls
`get_analysis_report_in()` only for a true forwarding verdict. An invalid
report with a false verdict remains unconsumed by that handler. If the queue
continues presenting it on later dispatches, the monitor may repeatedly see
the same report. This behavior needs separate runtime checking.

## Additional alignment issues

### The history window spans 365 days

The AADL report monitor declares a **50 ms** period. Both `user_schedule`
assignments in `meta.py` total **50 ms**; the final assignment remains
unconditional and gives `reportMonitor` one 2 ms slot per cycle. At one
monitor step per cycle, `630720000 × 0.05` seconds equals **365 days**.
Both AADL `Since[1, 630720000]` occurrences and the C2PO specification use
that bound. AGREE's `Yesterday(Since(...))` is unbounded within an execution,
so a yearly reboot policy remains an assumption for equivalence. Verify that
the larger bound is accepted and that its R2U2 resource cost is practical.

### First-dispatch counter initialization differs

AGREE's `Counter` node uses `0 -> ...`, so its first output is zero even if a
request occurs on the first dispatch. The GUMBO state initializes to zero and
the application increments on that first request, producing one. If the first
three dispatches all carry requests, GUMBO reaches three on dispatch three,
while AGREE reaches three on dispatch four. An idle first dispatch makes the
two counters align. The model does not state that the first dispatch is idle,
so the initialization convention should be made consistent in AGREE and GUMBO.

### The counter is not an unauthorized-client counter

The AADL architecture sends `wifiDriver.analysis_request` to both
`reportMonitor.analysis_request` and `firewall.analysis_request_in`. The report
monitor counts **every request event before firewall filtering**, regardless
of the client's address. A report resets its count. Thus the specified rule is
“three requests without a report,” not literally “three unauthorized requests
in a row.” Unauthorized requests often contribute because the firewall drops
them and no report follows, but authorized requests can contribute too. If the
desired rule is specifically an unauthorized-request streak, that policy needs
an explicit authorization signal or predicate and a matching state update.

## Recommended next steps

1. Check the threshold trace on the target.
2. Decide whether the intended trigger is three unanswered requests or three
   consecutive unauthorized requests; model the latter explicitly if needed.
3. Verify the 365-day temporal horizon and align first-dispatch counter
   semantics with AGREE.
4. Exercise the traces above, including the threshold dispatch, a later idle
   dispatch, a report without a request, and a first-dispatch request. Check
   both `alert_out` and `analysis_report_out`.
