# Can an anonymous reader see the key yet?

An archive mirror, a station recording continuously, and a processor with a finished file on disk face different constraints. Here the reader only asks about a public object, on one path and at fixed instants. This test has no codec and never requests the object body.

## Sampling before any checks

[Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs) describes nominal quarter-hour filing. The [anonymous S3 service](https://data.gnss.ga.gov.au/docs/rinex-file-s3/v1.0/s3-access.html) offers public paths under `public/highrate`. These [high-rate products](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) are observation files. Navigation may require a separate source. The data are provided by Geoscience Australia under Creative Commons Attribution 3.0 Australia.

The [plan](plan.json) was [locked](plan.lock.json) on 21 December 2026 at 00:57:12 UTC in commit `1f19362`. The [selection](selection.json) in `1684e80` used only the earlier [inventory](../australia/inventory.json) and exclusion lists. A prefix had to supply all four names on each of eight previous sampled hours and use the stream-derived S code. Exclusion of 1,728 previously assigned station codes left 37 eligible prefixes. The first eight under [the predeclared digest ordering](../../tools/visibility_select.py) give thirty-two distinct assignments over a single shared hour. The February-to-December inventory observations cannot guarantee that the same paths exist on 21 December 2026. A missing object is never replaced.

The names denote slots starting at 01:00, 01:15, 01:30 and 01:45 UTC on day 355. Each closes 15 minutes later. At 60, 150, 300 and 600 seconds from close, the order rotates by quarter and scheduled delay. The observer stops checking a name on its first 200, even if stale or otherwise unusable. One known positive control before and after the hour uses the size from Australian input 224. There are at most 130 attempts including errors. A start more than 50 seconds late is logged as a scheduling miss.

## Status, freshness and clock checks

The [observer](../../tools/visibility_probe.py), [analysis](../../tools/visibility_analysis.py) and [decision rule](../../tools/visibility_model.py) were committed in `d390a4e` before calibration. A single supervised foreground process sent anonymous HTTPS HEAD requests one at a time, with at least one second between starts. Each request reserved its identity and sequence number before contacting the service. It requested cache revalidation. No retries, redirects, authorization headers, uploads, new directory listings, station-file reads or observation body downloads were permitted. Denial, throttling, a Retry-After header, any status except 200 and 404, transport failure or failed calibration would end the study.

According to the [HeadObject API](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html), this method returns response metadata and errors may be generic. An absent key, an unavailable path or an upstream issue can produce an unsuccessful observation. A positive length is a necessary check here. It cannot establish validity, content identity, successful download or a subsequent delivery deadline.

A usable response must meet all of these rules.

- The response has status 404 or a 200 with a positive decimal Content-Length.
- The server Date interval, including its whole-second resolution, is within five seconds of the local request interval. Both monotonic and wall-clock spans are at most ten seconds and differ by at most one second.
- Age is absent or zero, with no detected cache hit, stale response, warning or duplicate key header. Absence of these signals alone cannot establish that a response reached the origin.
- A known-size control must be a usable 200 with exactly 1,070,364 announced bytes.

The conservative lower time is two seconds before the earlier of local request start and server Date. The upper time is two seconds after the later of local response completion and server Date plus one second. The offset diagnostic subtracts the local midpoint from the midpoint of the one-second Date interval. These are engineering margins without an external time reference.

Only a usable 404 followed by a usable 200 for the same key counts as a transition. A 200 on the initial check has no reliable lower absence bound. A sequence of 404s without a later 200 has no observed resolution. A Last-Modified header supplies a separate comparison, never a substitute for either observation. For a first usable 200, the arithmetic remainder is 300 seconds minus the conservative upper check time from close. This means time left for a reader starting then. It excludes retrieval, validation, processing and delivery.

## Decision and replay

The coverage requirement is two passing controls plus at least 24 usable positives on six stations and three quarters. Any interrupted run or inadequate coverage yields **INCONCLUSIVE**. With coverage, **PROMISING** requires at least two station codes with a qualifying transition on at least two quarters each, using a conservative lower absence bound of at least 30 seconds from close. Otherwise the result is **STOP**. The report retains 120 and 300 second counts separately. No rule establishes first publication or continuous unavailability between requests.

The [request table](requests.csv) retains each actual check. The [assignment table](observed.csv) also includes every unresolved path. Audit them without access to the service.

```sh
python tools/visibility_select.py --check
python -m unittest tests.test_visibility
python tools/visibility_analysis.py --check --check-source
node tools/visibility_audit.cjs
```

The independent [Node audit](../../tools/visibility_audit.cjs) was committed at `127fad3` after the first two quarters were partly observed. It checks the fixed schedule, statuses, clock bounds and classifications, with no role in selecting requests or changing decisions. Replaying software cannot recreate the external historical observation. The observer's one permitted launch window is closed.
