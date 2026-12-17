# RUNBOOK — the scoring run, from 1 April 2027

For: Andy Moran, running the one scoring run (`PLAN.md` §8 item 7) in WSL. Every step is a command; nothing in it needs a choice made on the day. A step that fails stops the run: fix the cause, log it in `PLAN.md` §14, and start that step again. Never edit a rule because of a result.

The confirmatory window is 6 November 2026 to 31 March 2027. The access module refuses its days until 1 April 2027 (UK date), frozen or not. Nothing from it may be published before the run below ends.

## 0. Before 1 April 2027

Done once, any time before the window closes.

1. **Code complete.** `main` holds every patch up to the last one in §14 before 1 April 2027. `pytest -q` passes. The tree is clean.
2. **MDO rehearsal: done.** Run on 14 December 2026 over 25 June to 4 November 2026 (`cmpd.declaration_check`). Every adopted battery had an MDO at gate closure in 84% of half-hours for SEIMPPR23 and 48% for FLOWSTH, because a few batteries declared none for days at a time. Deviation D3 bounds those gaps (§8 item 7, §14).
3. **NESO replies.** A reply that arrived after the freeze is reported beside the results and not applied (§8 item 6). The SEIMP cross-check keeps its `PROVISIONAL: GROUP MAPPING` label unless NESO has confirmed the mapping in writing. NESO answered the October repeated hour and the August duplicates on 17 December 2026: the first repeated timestamp is BST and the second GMT; the duplicates on 12 August 2025 and 19 August 2026 were a publishing error; and a group missing from the day-ahead file may reflect a change in what is published or a data gap, so a missing day stays missing data. None touches a confirmatory day, so these are reported beside the results, not applied. The days with no rows, 11 to 13 November 2026, are missing data under §5.1.
4. **Exploratory checks X1 and X2** (`predictions/exploratory_checks.md`, registered 17 December 2026): the code patch is pushed before 1 April 2027. If it is not, the checks are not run on this window.
5. **Disk.** At least 15 GB free. The baseline's raw data took 6.8 GB; the confirmatory pull makes about twice as many requests, since it adds MDO and MDB from 25 June 2026.

## 1. Tag the code (1 April 2027)

```bash
cd ~/constraint-market-power-data
conda deactivate
source .venv/bin/activate
git checkout main
git pull
git status            # must be clean
pytest -q
git tag v1.0-scoring
git push origin v1.0-scoring
```

Every command below runs from this commit. `cmpd.scoring` refuses to run if a tracked file differs from it.

## 2. Pull the confirmatory window

```bash
python -m cmpd.pull relief-side --window confirmatory
```

It saves to `data/raw/confirmatory/`: forecast flows and limits for both groups, BOD, BOALF, PN and MELS for 196 relief-side units, every relief-side interconnector unit, MDO and MDB from 25 June 2026, MNZT for the event audit's gas units, SEIMP's thermal constraint costs and the 2026–27 Constraint Breakdown. About 8,400 requests. An interrupted pull resumes where it stopped; rerun the same command.

**NESO's daily files lag.** NESO updates the Constraint Breakdown weekly, and the thermal costs on a similar lag. A file saved before NESO has published 31 March 2027 stays short, because the pull skips saved files. Check both:

```bash
python - <<'EOF'
import json, pathlib
raw = pathlib.Path("data/raw/confirmatory")
for meta in sorted(raw.glob("thermal_costs/SEIMP/*.meta.json")) + sorted(raw.glob("constraint_breakdown/*.meta.json")):
    print(meta, json.loads(meta.read_text())["rows"])
EOF
```

Each needs one row per day: 146 in all for the window. If either is short, delete that `.jsonl` and its `.meta.json` and pull again once NESO has caught up. BMRS and the forecast dataset have no such lag.

## 3. Coverage check and scoring

```bash
python -m cmpd.scoring --window confirmatory
```

It writes `data/interim/scoring/confirmatory/`. Read `summary.json` first:

- `groups.<group>.coverage_passes` (deviations D2 and D3) and `coverage_passes_frozen_rule`. In each main run, `bounded_mel_hole` and `bounded_mdo_gap` count the half-hours each deviation settled. `counts.tsv`'s `bounded_mel_hole` column holds both together. Both are reported beside every result. Under §8 item 7, a group below 95% is handled as a Gate 0 failure: if SEIMPPR23 fails, version 1 reports FLOWSTH alone and says why; if FLOWSTH fails, version 1 stops.
- `incomplete_by_reason`. "MDO gap, result differs within its bounds" counts the gaps D3 could not settle.
- `negative_control.check_pipeline_first`. If true, FLOWSTH's V0 share is above 1%: check the pipeline before reading any other result.
- `degraded_modes` must be empty. A `daily_cross_check` entry means the thermal costs were not saved.
- `daily_cross_check.days_with_a_row` should be 146.

Public figures are in `results_public.tsv`, with §10's withholding already applied. The files ending `_internal` name units and stay private.

## 4. The event audit (PLAN §5.7 step 9)

```bash
python -m cmpd.event_audit --raw data/raw/confirmatory prices
python -m cmpd.event_audit --raw data/raw/confirmatory --out data/interim/event_audit/confirmatory run
python -m cmpd.prediction --raw data/raw/confirmatory --audit data/interim/event_audit/confirmatory
```

The options come before the command. Both stop if the folder holds no forecast rows, so a mistyped path cannot give an empty audit. `prices` fetches Elexon's acceptance prices for each candidate half-hour and resumes like the pull. `run` writes the counts for every run and `run_info.json`, which holds the commit and one hash over the inputs; `tracked_files_differ_from_commit` must be false. `prediction` writes `prediction_check.tsv`: each count and test share against the second prediction's 90% interval, for Enfield inside and outside. It also writes `prediction_check.json`, with Sheaf's first day offering, which shows which scenario's fleet held.

Only two of the audit's files are public. `counts_public.tsv` holds every run's counts with PLAN §10's floors already applied: a withheld count has an empty value and its reason. `prediction_check_public.tsv` shows an observed figure only where every count behind it is published there. Everything else in the folder (`summary.json`, the `_t_p_b.csv` rows, `prediction_check.tsv` and `.json`, `run_info.json`) is internal. `run_info.json` must say `"public_counts": "counts_public.tsv"`; if it says "not written", the raw folder has no saved BM unit list, so the audit had no lead parties to count. Re-run the pull, which fetches the list, then `run` again.

In the audit's `summary.json`, `e4_declared_basis_t_p_b` counts how each battery's E4 energy was found: `mdo`, `mel_half_hour` before adoption, or `mdo_missing`, where E4 cannot be tested.

## 5. Rerun the baseline (deviation D1)

```bash
python -m cmpd.scoring --window baseline --out data/interim/scoring/baseline_rerun
python -m cmpd.rerun_check data/interim/scoring/baseline data/interim/scoring/baseline_rerun
```

The first folder is the early run's output at `v1.0-baseline`. If it is no longer on disk, use the full copy saved on 7 December 2026 (`Downloads/baseline_0063`); the GitHub release holds the public files only, so `rerun_check` would report the internal ones missing. `rerun_check` exits 1 on any difference, and every difference is reported (§8 item 7). Do not pull the baseline again: its raw files are pinned (Zenodo 10.5281/zenodo.24945654), and a fresh pull would add files the early run never had.

## 6. Archive and report

1. Copy `data/interim/scoring/confirmatory/`, `data/interim/event_audit/confirmatory/` and the rerun check's output to Downloads.
2. Archive `data/raw/confirmatory/` as for the baseline: tar.xz, SHA256SUMS and the inputs manifest, as a new Zenodo dataset linked to the freeze DOI.
3. Write up in May 2027 (§13). Every figure comes from these files. Each number says what it is conditional on (`WRITING.md` rule 17).

## 7. Exploratory checks (after §6)

Run X1 (gas as a group, battery energy limited across consecutive half-hours) and X2 (where battery headroom went) exactly as `predictions/exploratory_checks.md` defines them. Label every figure exploratory. They change nothing in §3 or §4. Only their public files may be shared, under PLAN §10.

## Known gaps, still to close before 1 April 2027

- **NESO's in-merit cross-check** (§5.7) has never been built. NESO's skip files covered December 2024 to August 2026 when last listed. If they reach the confirmatory window, the cross-check is owed; otherwise its absence is reported.
- **MNZT before the window.** E2 reads MNZT records saved for the window only, as in the method window. A gas unit whose MNZT was last set before 6 November 2026 counts as cannot be tested. The method window had the same limit; the second prediction's E2 cannot-be-tested share (0.38) allows for it.
- **Exploratory checks X1 and X2** are registered (`predictions/exploratory_checks.md`) but not yet coded.
