# Which late headers can a live producer absorb?

This is a supplementary limit calculation, specified after the separate header audit and before running the [early source replay](METHODS.md). It cannot change any primary result. The application decision is whether making early transmission more complex can rescue a five-minute service when the final file arrives late.

The earlier [French input study](../quarter/README.md) already showed a favorable completed-file result under immediate access. The `header-clocks` study at `23fc3f7` found usable explicit program times for 384 assignments under its registered spelling. A separate documented spelling gave 144 additional labels. Using final gzip MTIME or the compact conversion minute as if UTC, the known optimistic zero-cost ceiling was only 48 of the 528 cases. These historical labels are not evidence of actual first access. The new calculation asks how close a producer can come to those limits and what its actual timing requirement would be, even if it has all early body bytes.

## Fixed scope

Use the same 528 assignments, both previous content hashes on every case and the exact fixed 16.5 kb/s timing model. All service decisions use the last observed epoch plus five minutes. Carry over the fivefold producer charge, one receiver charge, framing, rounding, reserve and any missing clocks from the [prior protocol](plan.json). No new data, measurements or independent credit.

Before opening producer outcomes, pin an identity-matched projection of the 528 embedded labels. The source is `studies/stamps/labels.jsonl`, SHA-256 `eeacaa9e0f40c78ad01a58a5600a9a967ce7bf4bfa3d8b02e636cf36d1cbf61d`. Use the later-ready whole-file baseline for ordinary direct and verified archive transfers. For early schedules consider only the primary held-header method and the unknown-length body method, since neither requires final header contents in advance. Use the original 120-second pre-close link, and separately the entire 900 seconds to isolate a structural limit.

The added finalization wait D is nonnegative. It is zero at close or a fixed 30, 60 or 120 seconds. Also use each literal program label in either explicit UTC spelling, compact conversion minute as if UTC, and gzip MTIME, subtracting two seconds of uncertainty from each timestamp and flooring the wait at zero. Repeat gzip with another 60 seconds of favorable error. No site or date can be removed. This comparison shares the earlier caveats about generation versus reprocessing. None of these markers is assumed to be the original publication event.

## What waits

- **Finished files.** Add D to both earlier completed-file estimates for every case.
- **Partially available body.** Every independently shippable job is still ready on the original epoch clock. Delay only jobs flagged close-dependent by D. This allows held first blocks and the final record to be created at the actual late time. Charge their entire measured preparation and delivery after that wait. There is no ability to alter the body while transmitting.
- **Instantaneous bound.** Take any exact receiver and any prior transmission, ignoring every final byte, verification, processing cost and reserve. If indispensable closing information only becomes available at close plus D, delivery cannot precede that instant. An upper bound below 502 assignments rules out this particular service target under that assumption, independent of the protocol or rate.

For an early route, compute each case's maximum tolerated D. With the link opening fixed, let F(0) be the original finish at no added wait. Let R be the largest remaining duration after release of a close-dependent job, including all dependencies in the ordered producer and link queues. Then

```text
F(D) = max(F(0), close + D + R)
```

All times use integer nanoseconds. Both producer and link use only maxima and sums with constant durations. When a job is close-dependent, the new edge from close adds D to every path containing it exactly once. Thus a miss at D = 0 admits no delay. Otherwise the latest permissible wait is the deadline minus close and R. An independent forward simulation checks that value and the next nanosecond. Missing or unsupported routes are retained as misses. Compare against both whole-file waits and the zero-cost ceiling. The 120-second and 900-second opening results are separate.

A valid counterexample may reject a need for a specialized archive at a producer already holding stable data well before close. Conversely, if finalization alone destroys the service opportunity, changing the link or codec cannot cure that source limitation. A mirror starting with a completed download is a different decision, timed from actual handoff.
