# Mixed-order confirmation on new stations

**STOP for the registered upgrade.** Reading the declared order saved between 28% and 38% on each of eight new mixed files. The [plan](plan.json) required at least six to fall by half and six to beat the best verified comparison. None fell by half and only five beat the comparison. The favorable aggregate and the repeated Spanish cases cannot qualify either the text or the dependent exact-delivery claim. Keep mode 129 as the default. Mode 130 remains an experimental option for compatible receivers.

## What changed on new stations

The [screen](METHODS.md) used first-epoch numeric declarations before any scoring. Eight of 116 previously unseen station codes qualified as mixed. All eight were from [ISPRA](https://gnss.isprambiente.it/handbook-cli/) on five dates. No compressor or compressed-size threshold entered selection. All eight had complete comparison coverage.

Sizes below count whole text archives in bytes. Positive percentages indicate a smaller mode 130 archive. Dates are year and day of year. All eight receiver labels begin with TPS.

| Site | Receiver | Date | Mode 129 | Mode 130 | Best comparison | Saved vs 129 | Saved vs best |
|---|---|---:|---:|---:|---:|---:|---:|
| ACSA | MR-2 | 2025086 | 821,019 | 567,918 | 534,036 | 30.83% | −6.34% |
| ANCM | NET-G3 | 2024256 | 645,289 | 414,955 | 476,936 | 35.69% | +13.00% |
| CAFA | NET-G5 | 2026308 | 1,032,664 | 680,653 | 683,240 | 34.09% | +0.38% |
| CATM | NET-G5 | 2025086 | 2,071,049 | 1,289,122 | 1,364,080 | 37.76% | +5.50% |
| PAC1 | ODYSSEY_E | 2025086 | 636,730 | 442,234 | 470,041 | 30.55% | +5.92% |
| SBDT | NET-G5 | 2026062 | 2,003,910 | 1,266,533 | 1,351,552 | 36.80% | +6.29% |
| SCA1 | MR-2 | 2026308 | 822,119 | 550,912 | 528,108 | 32.99% | −4.32% |
| SERB | NET-G5 | 2024021 | 918,513 | 660,281 | 539,872 | 28.11% | −22.30% |
| **Total** | | | **8,951,293** | **5,872,608** | **5,947,865** | **34.39%** | **+1.27%** |

The 75,257-byte lead over the best comparison is fragile. Leaving out SBDT makes mode 130 larger by 0.21% overall. Leaving out SERB instead increases the lead to 3.62%. The same extremes arise on omitting their dates. Both MR-2 records lost. NET-G5 includes the largest individual loss, a near tie, and two wins over 5%. Eight sites from one provider give little basis for selecting by receiver label.

The [comparison ladder](../rivals/METHODS.md) includes higher-cost PPMd and all-order SRNX searches. Standard SRNX presets followed by XZ 6 won six files and by Zstandard 19 won two. A fixed default SRNX plus Zstandard 19 costs only 25,170 bytes over the per-file minimum. Its recovery product holds the observations checked by the SRNX comparator, which permits differences in text layout. The RinexPress text comparison requires the exact unwrapped CRX. Full delivery additionally preserves every original gzip byte.

| Product on 8 new mixed sites | Bytes | Encode CPU s | Decode CPU s |
|---|---:|---:|---:|
| Original download | 12,875,407 | — | — |
| Text, mode 129 | 8,951,293 | 1.50 | 1.42 |
| Text, mode 130 | 5,872,608 | 1.52 | 1.40 |
| Original delivery, mode 130 | 5,873,000 | 6.39 | 5.05 |
| Fixed SRNX plus Zstandard 19 | 5,973,035 | 5.07 | 0.62 |
| Per-file minimum, choice free | 5,947,865 | 7.99 | 0.77 |

All eight full archives used the classic 32 KiB writer. Together they saved 54.39% against the download and 1.26% against the minimum. The most direct use of the text-only product is an application prepared to keep the extracted CRX. Restoring those bytes from the eight full archives cost 1.32 CPU seconds. Creating and fully recovering the original gzip cost substantially more. The delivery size conditions passed, but the prior text gate failed.

## Why the pilot looked different

The [channel diagnostic](CHANNELS.md), added after screening and before timing, found that only Doppler resets used lower orders in the new mixed files. Fewer than 2% of the declarations used order one. At the [three previously exposed Spanish sites](../orders/), nine separate mixed station-days had about 26% order-one signal-strength declarations. Code and Doppler used order two and phase used order three. This is a plausible explanation for the different scale of the effect. The providers, receiver configurations and dates also differ. First-epoch declarations do not characterize every arc in a file.

| Repeated sites, held apart | Files | Mode 129 text B | Mode 130 text B | Mode 130 original B | Best comparison B |
|---|---:|---:|---:|---:|---:|
| Mixed TPS NET-G5 | 9 | 40,067,453 | 9,417,990 | 9,418,431 | 10,410,680 |
| Ordinary LEICA GR50 | 2 | 2,081,919 | 2,081,919 | 2,082,017 | 2,386,276 |

All nine mixed Spanish text archives originally exceeded their downloads, 24,670,046 bytes in total. Using the declared order reduced text size by 76.49% and made exact delivery 61.82% smaller than direct storage. All nine beat the strengthened minimum, with 9.54% aggregate text savings. SPAB had a mixed NET-G5 record on day 065 of 2024, no listed entry on day 320 of 2024 and ordinary GR50 records on the two later dates. SMDV and TALV remained mixed on all four available dates. No repeated date enters the independent decision.

## Controls and limits

All 30 new ordinary controls retained exactly their previous text sizes, 30,157,405 bytes combined. Their 37,065,561 bytes of full archives saved 44.07% against downloads but exceeded the smallest comparison total by 18.58%. All six RGAPA files needed literal original storage, adding the 88-byte frame on each. All six had smaller text archives. RIBE, SALS, CASO, CNAR, CBRN and LUAR therefore expose a separate gzip writer limitation. Keeping their original downloads avoids this overhead.

Every selected file restored byte for byte. All 49 pre-change mode 129 hashes matched. Equal sizes in mode 130 do not imply identical archives because the mode field itself changes. Every file had complete comparator coverage, including five ordinary controls requiring RINEX expansion as the SRNX input. The [Windows generation](cross/generate.json), [Linux restoration and regeneration](cross/restore.json) and [WebAssembly exchange](cross/web.json) agreed on nine pairs of physical archives, covering both text and original recovery. All share the C observation transform.

The 49-file Linux comparison ran from 22:42:56.941 to 23:01:36.156 UTC on 20 December 2026. It used two workers, one logical CPU per active file, in one invocation. Total measured record CPU was 2,200.73 seconds and invocation wall was 1,119.21 seconds. The host also ran other work. Treat timings as local estimates. The three exchange commands took 26.90, 25.05 and 48.14 seconds respectively. There was no paid compute or transferred software charge in this size study.

The [protocol and build instructions](METHODS.md) link the original public sources, excluded dates, control logic and command sequence. The [per-site table](by_site.csv), [raw measurements](measurements.jsonl), [environment](host.json) and [decision](summary.json) are committed at `bca1c69`. Run `python tools/track_analysis.py --check` from the repository root to verify the result offline.
