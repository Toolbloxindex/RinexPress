# Additional offline timing sensitivity

This separate engineering calculation was specified on 21 December 2026 after the original [pilot lock](plan.lock.json) and its artificial controls, before the physical benchmark. It has no role in the registered decisions. It uses no new station files, transfers, independent observations or software updates.

## Question

A mirror sends a batch to a preinstalled compatible remote recipient. Does overlap still help if the path introduces appreciable round-trip propagation and the recipient takes twice as long per file? The illustrative point is an extra 100 ms of round-trip delay and twice the measured recipient service time, with an ordinary sender. No particular user's network or hardware was sampled. Both the direct route and the archive face these same multipliers.

## Calculation

Use all 30 physical sequences, preserving original file order and all timing failures. For file `i` use the measured preparation interval `p[i]`, active paced write span `w[i]` and receiver interval `r[i]` through verification, durable write, readback and readiness to acknowledge. Times are integer nanoseconds. The extra application round trip `D` is held fixed across a batch. Let `s[i]` denote the first instant the sender may start the paced write and `a[i]` the acknowledgement arrival after recipient service. The first file starts sending at `p[0]`. For subsequent files use these constraints.

```text
serial         s[i] = a[i−1] + p[i]
overlapped     s[i] = max(s[i−1] + p[i], s[i−1] + w[i−1], a[i−2])
all            a[i] = max(s[i] + w[i] + D, a[i−1]) + r[i]
```

A negative acknowledgement index is treated as zero. The first term for overlap starts the next preparation when its predecessor starts writing. The second keeps the data connection serial. The third limits the number of unacknowledged files to two. The last line handles an in-order, one-at-a-time recipient. With constant propagation, moving forward delay to the acknowledgement side gives the same final arrival times. Each paced write already reserves the acknowledgement's byte allowance.

Report the zero-added-latency, unit-service discrepancy against each real wall time. If either transfer in a modeled pair differs by more than 2% in absolute relative terms, mark that comparison uncalibrated. No operational inference for uncalibrated or invalid cases. Retain them all. The original measurements determine the physical decisions regardless of fit.

Repeat at extra round trips of 0, 20, 50, 100, 250, 500, 1,000 and 2,000 ms. Independently multiply preparation and receipt service by 1, 1.25, 1.5, 2 and 5, rounding each duration up to a whole nanosecond. Use identical multipliers for each route. Leave active paced durations unchanged. For 1 and 5 Mb/s report both rounds. At 20 Mb/s only descriptive comparisons are available. Show how often the elapsed criterion of 10% below both direct and serial holds. This is a timing comparison only. The physical CPU gate is unchanged.

This is a fixed-service counterfactual. It does not simulate connection establishment, retransmissions, congestion, loss, encryption, additional buffering or a new clock for every task. A service multiplier scales the entire measured interval, including storage and scheduler waits. A matching zero-latency reconstruction checks the recurrence on these local elapsed times only. It cannot validate the remote conditions.
