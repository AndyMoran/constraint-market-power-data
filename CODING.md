# Coding Standard

How each function, module and test in this repository is written.

For: anyone writing or reviewing Python here.

`PIPELINE_RULES.md` says what the pipeline must do: fail visibly, keep exclusions, stay deterministic, decide before looking. This file says how the code that does it is written. Prose in comments, docstrings and commit messages follows `WRITING.md`. Definitions come from `PLAN.md` and, once frozen, `config/preregistration.yaml`; code implements them and never restates them in a different form.

Adapted from Holzmann's "Power of 10" rules for safety-critical code (NASA JPL, 2006), by way of the coding standard of `dispatch-realisation`. Rules added from that project's experience say where they came from.

**Scope.** Every file in the repository, from the first commit. There are no exempt files.

**Must and prefer.** A **must** rule is broken only through the exception process below. A **prefer** rule is a default: break it when following it would make the code harder to read, and say why in a comment.

**Terms.**
- *Public function:* a function or method in `src/` whose name does not start with an underscore.
- *Data function:* a function that reads, parses, validates or transforms data from outside the code: a file, an API response, or a record built from one.
- *Value column:* any field carrying a measured or offered quantity: flow, limit, BOD levels and prices, PN, MEL, MDO, MDB, accepted volumes, metered volumes.

## 1. Structure

1. **Must:** no recursion.
2. **Must:** every public function has type hints and a docstring. The docstring's first line states its purpose or its result. A function that implements a definition in the plan names its section: "PLAN §5.5, residual supply index."
3. **Must:** names carry units: `offer_headroom_mwh`, `mel_mw`, `r_mwh`, `flow_mw`. A sum of `_mwh` and `_mw` is then visibly wrong.
4. **Must:** `snake_case` for functions and variables, `PascalCase` for classes, `UPPER_SNAKE_CASE` for constants.
5. **Prefer:** functions of 60 lines or fewer, with at most two levels of nesting. These are prompts to simplify, not reasons to split a function in an awkward place.

## 2. Data and state

1. **Must:** inputs are immutable. Records are frozen dataclasses. A function never changes a caller's list or array; it returns a new one. Copy a numpy view before storing it.
2. **Must:** no mutable module-level state. Constants only. Configuration is loaded once and passed in.
3. **Must:** time inside the pipeline is timezone-aware UTC. A naive `datetime` is an error. Settlement periods are derived from UTC timestamps.
4. **Must:** every source timestamp is parsed with the zone its source declares, then converted to UTC. NESO's constraint dataset writes its time field, `Date_ Time GMT_BST`, in UK local time (`PLAN.md` §5.1, from rows per day). Parse it with `zoneinfo.ZoneInfo("Europe/London")`. Raise on a time that does not exist at a clock change. A time that occurs twice in the autumn is excluded with its reason, never resolved by row order, unless the source documents the order. A half-hour with more than one row is excluded with its reason, never resolved by picking a copy. A bare date is read as midnight only where the source documents that it means midnight. *From `dispatch-realisation`: NESO's frequency files wrote some midnights as bare dates (R30).*
5. **Must:** MW and MWh are distinct types (`typing.NewType`), so that mypy rejects an expression that mixes them (PLAN §5.3). Conversion happens in one function per direction, with the duration as an argument.
6. **Must:** a record with a missing BM unit ID, group code or portfolio is excluded with its reason. It is never grouped under a placeholder such as `None`, `"None"` or `""`. *From `dispatch-realisation`: records without a unit ID were grouped as "None" and counted as a unit (deviation 9).*
7. **Must:** floats are never compared with `==`. Tolerances come from `config/preregistration.yaml`, with their source section.
8. **Must:** randomness is passed in. A function that needs random numbers takes a `numpy.random.Generator` seeded by its caller. There is no global random state.
9. **Prefer:** vectorised numpy to loops over rows. Where a loop is clearer, write the loop.

## 3. Checks and errors

1. **Must:** a check that protects a result is an explicit `if ...: raise`, or an `excluded(reason)` record (`PIPELINE_RULES.md` §2–§4). It is never an `assert`, because `python -O` removes assertions.
2. **Must:** each public function checks the contracts whose failure would silently corrupt a result: sign, range, units, and time continuity. A check that repeats one the type system or a caller already makes is not required.
3. **Must:** every sign convention is a named constant whose comment cites its written source (a NESO diagram, the BSC section and version). Code never infers a sign from the data. *From `dispatch-realisation`: a check that tried to confirm B1610's sign from the data gave a mixed result, and the BSC's written convention settled it (M23).*
4. **Prefer:** `assert` only for conditions that can fail only if the code itself is wrong.
5. **Must:** exceptions are specific and named in their module (`ManifestMismatch`, `ValueReadBeforeFreeze`). No bare `except` and no `except ...: pass`. `except Exception` is allowed only at a retrieval boundary that records the failure with its reason and carries on.
6. **Must:** meaningful results and errors are handled. A return value discarded on purpose is assigned to `_`.

## 4. Determinism

`PIPELINE_RULES.md` §8 requires byte-identical outputs from the same inputs and code. In code, that means:

1. **Must:** every collection is sorted with an explicit key before it is iterated for output or written: `sorted(paths)`, units by ID, records by (group, time).
2. **Must:** nothing depends on filesystem listing order, API response order, or set and dict ordering that came from unsorted input.
3. **Must:** JSON is written with `sort_keys=True` and a fixed float format, and CSV with a fixed column order.
4. **Must:** no output contains the current time, a random value, or an absolute path, except a manifest's download time.

## 5. Retrieval, files and the network

1. **Must:** every loop is bounded. `for` runs over a finite collection. A `while` loop (paging, retries, polling) has an explicit cap and raises when it reaches it.
2. **Must:** an HTTP request makes at most four attempts: the first, then up to 3 retries after waits of 2, 4 and 8 seconds. Each attempt times out after 60 seconds. Retries are for timeouts, connection errors, HTTP 429 and 5xx only; any other 4xx fails at once.
3. **Must:** each request logs source, scope, destination, row count and UTC time, and never a credential, token or request header. A request that still fails is recorded, not hidden.
4. **Must:** retrieval is segmented, by day or by month, never one giant request. A failed run keeps the segments it finished and resumes from the first missing one.
5. **Must:** files are written atomically. Write to a temporary file in the same folder, check it (it parses, and its row count and time span are as expected), then rename it into place. The manifest row is written last, so a partial download can never be mistaken for a complete one.
6. **Must:** a raw file is reused only if its SHA-256 matches its manifest row. A mismatch raises; it never triggers a silent re-download. A new download is a new vintage, with its own manifest row (`PIPELINE_RULES.md` §7).
7. **Must:** a pull states its scope and size before it starts.
8. **Must:** every pull records the vintage it received: the settlement run, the publish time, or the dataset's last-modified date. A source that returns "latest" by default is called with the vintage named wherever the API allows, and the manifest says when it does not. *From `dispatch-realisation`: B1610 returns the latest settlement run by default, so the same request on different dates can differ (M6).*
9. **Must:** every read of source data goes through one access module, `src/access.py`. Before the freeze it refuses any request that selects a value column, and raises `ValueReadBeforeFreeze`. It allows counts, minimums and maximums of time fields, distinct codes, field names and a dataset's file list. The guard lifts only when `config/preregistration.yaml` is marked frozen *and* its freeze tag exists in the repository, except inside an opened method-development window (`PIPELINE_RULES.md` §16). Frozen or not, it refuses the confirmatory window's days until the day after the window's last day, by UK local date.
10. **Must:** every query to NESO's CKAN API is built by one tested function from a small set of allowed patterns. *From `dispatch-realisation`: NESO's firewall rejected some SQL query patterns.* A pattern that fails is recorded in `DATA_SOURCES.md` with the date, and never retried in a new form by hand.
11. **Prefer:** official access (the BMRS API, NESO CKAN, published files) before scrapers or session handling.

## 6. Forbidden

**Must not:** `eval`, `exec`, monkeypatching, dynamic imports, `inplace=True`, or global `numpy.random` calls. Passing a function as an argument is allowed where the design needs it, such as the synthetic constraint groups, and nowhere else.

## 7. Tests

1. **Must:** pytest, with warnings treated as errors. No test touches the network; external calls are mocked.
2. **Must:** tests cover every definition in `PLAN.md` §5, every check in §3, and every path that produces `excluded(reason)`.
3. **Must:** each data function is tested with valid input, and with empty and malformed input wherever the real source can produce them. Timestamp parsing is tested at both clock changes.
4. **Must:** calculations are tested against hand-worked examples, with the working in the test's docstring.
5. **Must:** the known-answer suite runs in CI and fails the build when a band in `PLAN.md` §7 is missed (`PIPELINE_RULES.md` §12).
6. **Must:** the pre-freeze guard (§5.9) has its own tests: a value column is refused, a count is allowed, the guard stays on when the config says frozen but the tag is missing, a method window that overlaps a plan window stops every read, and the confirmatory window is refused while it runs, even when frozen.
7. **Must:** the disclosure rules (`PIPELINE_RULES.md` §18) have their own tests, including a case where a suppressed cell could be recovered by subtraction.
8. **Must:** each package keeps at least 80% line coverage. This is a floor that flags untested code, not a target; rules 2–7 decide what is tested.

## 8. Tools

The same commands run locally and in CI, from the first commit, and CI fails on any finding:

| Tool | Job | Scope |
|---|---|---|
| `ruff format` | Formatting, black style, 88 characters | Every file |
| `ruff check` | Lint, import order, common bugs | Every file |
| `mypy --strict` | Strict type checking | All of `src/` and `tests/` |
| `pytest` | Tests, warnings as errors, coverage | All tests |

*From `dispatch-realisation`: rules adopted after code existed meant 229 lint failures and exempt files. Starting strict avoids both.*

## 9. Notebooks

Notebooks explore and illustrate; they never produce a published number. Every published number comes from `src/` against pinned manifests.

- **Must:** name notebooks `NN_descriptive_name.ipynb`.
- **Must:** open with objective, inputs and outputs, and close with a summary.
- **Must:** run top to bottom without error (`jupyter nbconvert --to notebook --execute`), and have outputs cleared before committing.
- **Must:** read data only through `src/access.py`, so the pre-freeze guard applies.
- **Must:** a notebook that shows results by portfolio, company or BM unit never enters the repository in version 1.
- **Prefer:** past about 500 lines, move reusable code into `src/`.

## 10. Figures

1. **Must:** axes and values carry physical units (MWh, MW, per cent of periods) wherever they help a reader.
2. **Must:** no figure identifies a portfolio, company or BM unit, by name, ID or a label that points to one, and every figure meets the disclosure thresholds (`PLAN.md` §10).
3. **Must:** every saved figure has a caption giving what it shows, what it is conditional on (`WRITING.md` rule 17), the data source with its licence attribution, and the date range.
4. **Must:** palettes are colourblind-safe.
5. **Prefer:** Tufte's principles: maximise the data-ink ratio, label directly, use colour only to encode information, keep axes honest. No 3D, gradients, shadows or decorative legends.

```python
import matplotlib as mpl

mpl.rcParams.update(
    {
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "font.family": "sans-serif",
        "font.size": 11,
        "legend.frameon": False,
    }
)
```

## 11. Commits

- **Must:** messages take the form `type: short description`, where type is one of `feat`, `fix`, `data`, `docs`, `test`, `refactor` or `chore`. Example: `feat: residual supply index (PLAN §5.5)`.
- **Must:** commits are authored "Andy Moran" <andrewgmoran@proton.me>, with no AI co-author or session trailer lines. AI help is disclosed in the README's AI use statement.
- **Must:** stage files by name (`git add <file>`), never with `git add -A` or `git add .`, so nothing enters a commit unreviewed. *From `dispatch-realisation`: uncommitted figures entered a commit through `git add -A`.*
- **Must not:** commit secrets, raw or interim data (`data/raw/`, `data/interim/`, kept out by `.gitignore`), or any output by portfolio, company or BM unit.

## Exceptions

A **must** rule is broken only when following it would make the code wrong or clearly worse.

1. **Mark it in the code.** A comment on the line, or above the function: `# CODING-EXCEPTION §3.2: <reason>`. A tool suppression (`# noqa: E501`, `# type: ignore[...]`) carries its reason on the same line.
2. **Approval.** Andy approves every exception, in review, before the commit.
3. **Lasting exceptions are logged.** An exception that covers a whole file or package, or more than one function, also gets a decision-log row in `PLAN.md` §14.
4. **Temporary exceptions name their end.** The comment states the condition that removes it: `until the freeze tag exists`.
5. **The pre-freeze guard (§5.9) has no exceptions.**

## Checklist before commit

```bash
uv run ruff format .
uv run ruff check .
uv run mypy --strict src tests
uv run pytest
```

- [ ] Does every new public function have type hints, a docstring and a § reference where one applies?
- [ ] Does it check the contracts that could silently corrupt a result?
- [ ] Does every data read go through `src/access.py`?
- [ ] Is every timestamp parsed with its source's zone, and every sign constant cited?
- [ ] Is every collection sorted before it is written?
- [ ] Any `while` loop without a cap? Any `except` that hides a failure?
- [ ] Any number in the code that belongs in `config/preregistration.yaml`?
- [ ] Are the files staged by name?
- [ ] Is every exception marked, approved and, if lasting, logged?

## Example

A cache rule from an earlier project, as written there:

```python
def load_or_download(cache_path: Path, download_fn):
    if cache_path.exists():
        try:
            return pd.read_parquet(cache_path)
        except Exception:
            logger.warning(f"Invalid cache: {cache_path}")
    df = download_fn()
    df.to_parquet(cache_path, index=False)
    return df
```

As this repository writes it:

```python
class ManifestMismatch(Exception):
    """A raw file's bytes do not match its manifest row."""


def load_raw(path: Path, expected_sha256: str) -> bytes:
    """Return a raw file's bytes, checked against its manifest hash.

    PIPELINE_RULES §7. A missing file raises FileNotFoundError.
    """
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected_sha256:
        raise ManifestMismatch(
            f"{path}: {digest[:12]} != manifest {expected_sha256[:12]}"
        )
    return data
```

The first version catches every exception, logs a warning and downloads again. A corrupted file is silently replaced by a new vintage, and the analysis never learns that its inputs changed. The second version checks the file against the hash recorded when it was downloaded, and stops when they differ. Downloading is a separate, deliberate step that writes its own manifest row.
