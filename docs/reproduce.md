# Reproduce the studies

The newer French test is described in the [quarter-hour reproduction guide](../studies/quarter/REPRODUCE.md). Its measurements belong to revision 4131928 with a purpose-built sender and receiver compared against adae696. The separate [receiver packaging measurements](../studies/demand/) are at 5ca61fc. Pin these revisions before attempting a timing rerun. Main has since integrated the 128 KiB writer as an opt-in option. Its decoder works without a switch. Main preserves the default encoder from v0.5. Run `python -m unittest tests.test_dictionary` on a native build, or run the bundled tests on the supplied WebAssembly engine with `python tools/verify_evidence.py --node`.

## Check the numbers without a network

From the root of a source checkout or an extracted copy of the package, run either command.

```sh
python tools/verify_evidence.py
python tools/verify_evidence.py --node
```

The first command requires only Python 3.11 or later. It checks every listed package file, reopens the frozen plans, recalculates the comparative trial results from the per-file measurements and compares the embedded demo records with the regenerated tables. It also recomputes the special-case tests, the timing repeat, compatibility analysis and European and historical sensitivity checks. All four daily comparison studies must be present. In a source checkout the manifest and bundled demo are optional.

The second command additionally uses Node.js to audit the receipts independently, exercise the data filters and, when present, run the embedded WebAssembly worker on the synthetic fixture. Run it on a trusted package only. The worker must pack and restore the whole download, extract the inner text, and reject a deliberately changed archive. JavaScript and native builds share codec source. These checks do not redownload station data, repeat the measurements or prove independence of the algorithm.

The separately assembled offline package includes `REVISION` for the source commit, `MANIFEST.sha256` for accidental changes and `History.bundle` for pinned builds. Run `git clone --branch main History.bundle source` inside that package. GitHub's automatic source ZIP has the current application and examples. Use a full clone of the [repository](https://github.com/Toolbloxindex/RinexPress) for its commit history.

The extended checks replay the Australian, Brazilian, compression, rollover, file-clock, queueing and paced collection analyses from their saved measurements. The two early-transmission checks use the independent JavaScript implementation with `--node`. They otherwise depend on a quarter-specific archive implementation. They test when early byte delivery *could* finish. They do not measure producer access to those bytes. See [the source clock assessment](../studies/stamps/README.md) before interpreting any five-minute count.

### Check the writer hints separately

These steps distinguish the 48 previously acquired files in the [native timing study](../studies/dispatch/) from the [seven artificial files](../examples/checked-batch/) used to check receiver compatibility. All four commands run offline.

~~~sh
python -I examples/checked-batch/check.py --check-source
python tools/dispatch_report.py --check --check-source
python tools/dispatch_switch.py --check
node tools/dispatch_audit.cjs --switches
~~~

The artificial example's inventory predates the package version change. Main checks its source digest by restoring the single version string in memory. Use the checked-batch worktree below to check those original bytes directly. Keep the archived inventories intact when updating the package.

### High-rate, fallback and order experiments

The portable checks also cover [Preflate and missing helpers](../studies/preflate/README.md), [eight new mixed-order sites](../studies/tracks/README.md), [512 original downloads](../studies/relay/REPRODUCE.md), [deadline arithmetic](../studies/window/README.md), [native loopback](../studies/native-link/) and the [receiver package experiment](../studies/receiver/README.md). Measurements live alongside the application for offline checks. The release defaults and browser codec were unchanged by these studies. The measured Linux binaries use a different experimental interface revision.

The Git bundle contains additional historical branches pinned in [the packaging script](../tools/package.py). In a clone of the bundle, use these commands to obtain the exact experimental trees. The following directories must not already exist. Use the study's pre-measurement revision in a fresh directory before recreating costly physical runs.

~~~sh
git worktree add --detach ../high-rate adae696
git worktree add --detach ../natural-orders ef7c0d5
git worktree add --detach ../quarter 4131928
git worktree add --detach ../demand 5ca61fc
git worktree add --detach ../checked-batch 7e6f239
git worktree add --detach ../dispatch 99d1bd6
~~~

For repackaging from a bundle clone, make the six frozen references available locally using these commands.

~~~sh
git branch evidence-high-rate adae696
git branch evidence-natural ef7c0d5
git branch evidence-quarter 4131928
git branch evidence-demand 5ca61fc
git branch evidence-checked 7e6f239
git branch evidence-dispatch 99d1bd6
~~~

## Run a fresh comparison

Use a fresh sibling directory for each study. A frozen version is important. Later writers have a large effect, and rerunning a newer algorithm on old inputs is development. Historical snapshots contain the wording used at registration. Everywhere in the comparisons, “scan” denotes the upstream `--order-search=scan --order-margin=off --pred-margin=off` options. As the [pinned code](https://github.com/entrope/srnx/blob/073cfefda0690195229fc6520d083b8011623e0f/bin/rnx2srnx.c#L622-L626) specifies, the search stops after two consecutive orders fail to improve. No claim is made about the best possible specialist configuration.

The original measurement used x86-64 Linux, AVX2, Python 3.14 with Zstandard 1.5.7, a C compiler, system libbrotlienc and libbrotlidec, Git and Go. Check the exact `host.json` of each trial. The native codec can also use the Python bindings in `requirements.txt`. Verify all compressed bytes as results may depend on the backend, build and writer version. Timings depend on the machine and other workloads.

From this directory create the pinned reference checkouts once. These commands require network access.

```bash
git clone https://github.com/entrope/srnx.git srnx
git -C srnx checkout --detach 073cfefda0690195229fc6520d083b8011623e0f
git clone https://github.com/BLAKE3-team/BLAKE3.git blake3
git -C blake3 checkout --detach df610ddc3b93841ffc59a87e3da659a15910eb46
```

Set `GO` to the absolute path of a Go 1.26.12 executable and `GO27` to Go 1.27.5. On a machine with enough free space and time, pick exactly one row using the `trial` variable. Each transfers real public observations. The alternative reference for versions 0.4 and 0.5 is a separately built copy that is only eligible under each protocol's fallback rules.

| trial | version | revision | source files | script |
|---|---|---|---:|---|
| transfer | 0.2 | 172034d | 156 | compare.py |
| replication | 0.3 | 36a6085 | 192 | replicate.py |
| west | 0.4 | 511c923 | 144 | west_compare.py |
| history | 0.5 | 98bf1fb | 292 | history_compare.py |

```bash
set -euo pipefail
trial=west
case "$trial" in
  transfer)    ref=172034d7aa0ae2975a21b53c6e5bba403d16753f ; fetch=fetch ; score=compare ; report=analyze ;;
  replication) ref=36a6085679b088e8cfd4e85cd95ebbd2dee63441 ; fetch=replication_fetch ; score=replicate ; report=replication_analysis ;;
  west)        ref=511c923222a8bdbc82cd6a21b6029700fa21ad6c ; fetch=west_fetch ; score=west_compare ; report=west_analysis ;;
  history)     ref=98bf1fba68baf18f46838ff19d723c416d8070cd ; fetch=history_fetch ; score=history_compare ; report=history_analysis ;;
  *) exit 2 ;;
esac
git clone --no-checkout --branch main History.bundle "rerun-$trial"
cd "rerun-$trial"
git checkout --detach "$ref"
if [ "$trial" = transfer ]; then
  python3 tools/build.py --gzip
else
  python3 tools/build.py --gzip --gzip27
fi
if [ "$trial" = west ] || [ "$trial" = history ]; then
  python3 tools/build_compat.py
fi
if [ "$trial" = history ]; then
  python3 tools/build_writers.py
fi
bash tools/build_reference.sh
if [ "$trial" != transfer ]; then
  python3 tools/crx_reference.py
fi
if [ "$trial" = west ] || [ "$trial" = history ]; then
  (cd tools && python3 -c 'from pathlib import Path; import compare_headers as h; print(h.build(Path("../../srnx").resolve(), Path("../../blake3").resolve()))')
fi
python3 "tools/$fetch.py"
python3 "tools/$score.py" --jobs 2
python3 "tools/$report.py" --out build/replay
```

A changed file must fail its manifest check. Keep completed receipts in the same environment. To resume, rerun the download, scoring and report lines in the same checkout. Do not copy previous timing results into the new output. Compare `build/replay` to the original `studies/<trial>` in the package, including every exclusion. The main release also contains the cross-platform runners for the selected records. For the European exchange use `tools/exchange.py` and `tools/exchange.cjs` from commit `a541d0d` with the 0.4 codec. The original Western study branch did not contain those two runners.

The browser rebuild is described in [offline-demo.md](offline-demo.md). To package a verified local build from main with Git and Node available, run `python tools/package.py build/RinexPress.zip`. The ZIP only contains committed source and results, synthetic fixtures, the self-contained HTML and the pinned Git history. Raw public observations, caches and credentials stay outside the package.
