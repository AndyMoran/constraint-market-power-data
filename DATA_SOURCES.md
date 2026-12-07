# Data sources, and how to check the baseline from its own inputs

For: anyone who wants to rebuild or check a Part 2 result from the data it read.

Every input is public. The scoring run reads only files saved by `cmpd.pull`, and checks each one against its recorded SHA-256 before reading any (`CODING.md` §5.6). Sources revise their data, so a result is checked against its pinned inputs, not against a fresh download (`PIPELINE_RULES.md` §7). A fresh download is a new vintage and is reported as one.

## Sources

| Folder under `data/raw/<window>/` | Source | What it holds | Licence |
|---|---|---|---|
| `flows/<group>/` | NESO data portal, Day Ahead Constraint Flows and Limits (resource `38a18ec1-9e40-465d-93fb-301e80fd1352`) | Forecast flow and limit by constraint group and half-hour | NESO Open Licence |
| `thermal_costs/SEIMP/` | NESO data portal, Thermal Constraint Costs (2025-26: `407f3e9d-5c38-4a64-98f5-923dc4d64fb2`; 2026-27: `c730b788-4328-43dc-9f84-27fd3adeda59`) | Daily cost for the SEIMP group, used only as above or not above zero (`PLAN.md` §5.1) | NESO Open Licence |
| `bmrs/BOD/<unit>/` | Elexon BMRS, `/datasets/BOD/stream` | Bid-offer pairs | BMRS open data licence |
| `bmrs/BOALF/<unit>/` | Elexon BMRS, `/datasets/BOALF/stream` | Accepted bids and offers, with flags | BMRS open data licence |
| `bmrs/PN/<unit>/` | Elexon BMRS, `/datasets/PN/stream` | Final physical notifications | BMRS open data licence |
| `bmrs/MELS/<unit>/` | Elexon BMRS, `/datasets/MELS/stream` | Maximum export limits | BMRS open data licence |
| `bmrs/<dataset>/_links/<link>-<hash>/` | Elexon BMRS, same datasets | Interconnector units, fetched in batches of 50 | BMRS open data licence |
| `bmrs/MDO/`, `bmrs/MDB/` | Elexon BMRS | Battery declarations; none before 25 June 2026, so absent from the baseline | BMRS open data licence |
| `reference/bmunits.jsonl` | Elexon BMRS, `/reference/bmunits/all` | Unit list with lead parties and fuel types | BMRS open data licence |

NESO's API is `https://api.neso.energy/api/3/action`; BMRS's is `https://data.elexon.co.uk/bmrs/api/v1`. Unit-to-side mappings, plant types, parent companies and interconnector landing points are hand-built reference tables in `data/reference/`, with their sources in the files beside them.

**Attribution.** Contains BMRS data © Elexon Limited copyright and database right 2025-2026, used under the [BMRS open data licence](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/). Supported by National Energy SO Open Data, used under the [NESO Open Licence](https://www.neso.energy/data-portal/neso-open-licence). Neither Elexon nor NESO endorses this project.

## What each saved file carries

Every `<name>.jsonl` has a `<name>.meta.json` beside it, written after the data file (`CODING.md` §5.5): the request's scope, the fields, the row count, the SHA-256 of the file's bytes and the download time. A data file with no meta record is an interrupted download; the pull fetches it again, and the scoring run refuses it.

## What a scoring run records

`python -m cmpd.scoring --window <window>` writes to `data/interim/scoring/<window>/`:

- `summary.json`, with `code_commit` (the run refuses to start if tracked files differ from it) and `inputs`: the number of files, their rows, and one SHA-256 over every file's path and hash. Download times are left out of that hash, so the same bytes fetched again give the same hash.
- `inputs_manifest.tsv`: every input file's path, rows, SHA-256 and download time.
- `results_public.tsv` and `counts.tsv`: the results as `PLAN.md` §10 allows them to be published.
- Files ending `_internal` hold withheld cells and unit-level detail; they are not published.

## The baseline winter, as scored

Window 6 November 2025 to 31 March 2026, downloaded 5 to 6 December 2026, scored under deviations D1 and D2 (`PLAN.md` §14).

| | |
|---|---|
| Input files | 4,432 |
| Rows | 25,907,170 |
| Input SHA-256 | `c8f84739dee5f96d615c0b21402eb92977af4dd66d753add7ce1d3b68cc7c79a` |
| Size on disk | 6.8 GB |

## How to check the baseline

1. Download `cmpd_baseline_raw_2025-26.tar.xz` from its Zenodo record, DOI [10.5281/zenodo.24945654](https://doi.org/10.5281/zenodo.24945654), and unpack it so that the files sit under `data/raw/baseline/`.
2. Check every file: `cd data/raw/baseline && sha256sum -c SHA256SUMS`.
3. Check out the release tag, install as in `README.md`, and run `python -m cmpd.scoring --window baseline`.
4. Compare: `summary.json`'s `inputs.sha256` must equal the hash above, and `results_public.tsv` and `counts.tsv` must equal the published copies byte for byte.

To build a new vintage instead, run `python -m cmpd.pull relief-side --window baseline` on an empty `data/raw/baseline/`. It repeats every request from code. Its input hash will differ wherever a source has revised its data, and any result from it is reported as a new vintage.

## Missing data

Missing data is never filled. The rules are in `PLAN.md`: a half-hour with no forecast row is excluded from every denominator and counted (§5.1); a unit before its first or after its last physical notification is absent, and listed (§5.3, decision of 5 December 2026); any other gap makes the half-hour incomplete; holes in published MEL are bounded under D2; and §8 item 7's coverage rule decides whether a group's result stands, reported under the rule as frozen and under D2.
