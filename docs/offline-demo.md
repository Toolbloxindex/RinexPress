# Offline application and evidence view

**Packing with the newer writer** requires agreement on recipe 8. Version 0.6 includes a second, larger synthetic example. Choose **Try a synthetic example** below the 128 KiB writer option to see the file packed with that writer. Clear the option and pack again to see what the older receiver would require. The option starts off for every new local file. Choosing the payload also clears it. An old receiver cannot read an object tagged with the new recipe.

The offline Node checks exercise the actual worker and compare the new example with a separate Python encoding. They also require the default mode to keep that same gzip literally. This validates the exported code and data. A browser layout review of the new controls is pending.

**Delivery** keeps three groups separate. The default compares 528 quarter-hour files from 11 previously unseen French stations on two later dates. The returning group includes 128 assignments for eight earlier stations, including one unavailable file charged against both routes. The earlier study covers 512 files across 64 stations. Change the throughput, sender cost, queue delay or receiver assumption. Select a date and a result filter to see individual transfers. Save scenario exports the selected date and settings as JSON, including source digests and exact timing inputs when available. The filter only changes the visible table. A file arriving at exactly 300 seconds counts as on time.

The initial values reproduce the frozen later trial. Installed software and five times the measured sender CPU are assumed. All 528 files reached the modeled deadline under the new recipe, against 285 direct and 276 with the older software. The [later model](../studies/quarter/) charges the extra decompression step for a text-only sender. Earlier station files included 43 late results, all involving literal storage. The speed needed for 95% was the 487th smallest rate across those 512 files. The [earlier study](../studies/window/README.md) also includes competing text and observation products and a first-use receiver estimate. The two exact options preserve compressed source bytes. All measurements are offline. Late publication, queues and backlogs can make the delivery target unattainable.

The [paced loopback trials](../studies/receiver/README.md) and [new packaging controls](../studies/demand/) use 16 different files and trusted runtimes. They remain fixed as the model changes. The test harness checks each of 3,648 modeled file decisions, all 105 stored scenario summaries and the input to all four reported transfer tables.

Open the single `RinexPress.html` file from the delivery package in a current desktop browser. It contains the actual compressor, decoder, a synthetic observation sample, local license notices and selected numerical records. No runtime network requests or external scripts are needed. The browser worker verifies the recovered data before offering an output. The example runs automatically and is excluded from all trial statistics.

## What to try

1. Save the example archive and its original. Load the archive again and save the recovered file. Compare the original with the recovered file.
2. Open **Field results** and choose the European trial. Compare **Exact download** against **Original download**. The aggregate saving should read 53.67%.
3. Switch to **Best verified option**. The aggregate should read 1.13%. Select Spain to see why the pooled result is fragile. Inspect SMDV to see the actual byte counts and underlying source address.
4. Choose **Initial transfer** and **Unpaired** in the station table. The six BKG daily records with incomplete specialist comparisons are displayed. Their literal storage costs remain in the gross download comparison.
5. Choose **Eight years and two external networks** and **RBMC · Brazil**. Compare the 59 exact wins against the 4.52% median savings. The 5% gate failed. The 51.22% gross comparison answers a different question.
6. The group export contains every measured row for the chosen trial, provider and receiver. Search narrows the on-screen table only. Opening a station also offers a single-record export. Review the JSON hashes against the evidence in this repository.

## Rebuild

Use a native Python 3.12 environment. Install `requirements.txt` and `ziglang==0.14.1`. Set `GO` to an absolute path for the Go 1.26.12 executable and `GO27` to Go 1.27.5. On Windows include the `--zig` option in the first two commands below. The first build fetches pinned zlib, Zstandard and Go modules. Subsequent builds of the compatibility and web tools can use `--offline` with these caches. Node is used to test the result.

```sh
python tools/build.py --gzip --gzip27
python tools/build_compat.py
python tools/build_writers.py --web
python tools/web_compile.py
python tools/web_fixture.py
python tools/web_dataset.py --trials transfer replication west history
node tools/web_dataset_test.cjs
node tools/web_relay_test.cjs
python tools/web_bundle.py --study build/web/study.json
node --max-old-space-size=150 tools/bundle_test.cjs build/web/RinexPress.html
```

The example generator checks the native code. WebAssembly uses the C transform and browser equivalents of the historical writers. The Node test runs the embedded worker from the final HTML and verifies payload extraction, exact reconstruction and damage detection. The independent JS audit, CPU comparisons and exchange files provide other kinds of checks. A shared implementation can still have a common defect.

Sources are referenced by URL and SHA-256. The explorer carries only measured sizes, identifiers, times and related metadata. No measured station payloads are bundled. Unsupported downloads can be stored literally. Early trials used different algorithms and do not estimate the performance of the browser build on a new file.
