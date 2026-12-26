# CI Regression Report

[![CI on main](https://github.com/dkupratis-debug/ci-regression-report/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/dkupratis-debug/ci-regression-report/actions/workflows/ci.yml?query=branch%3Amain+event%3Apush) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Compare two test runs by stable test ID. See which test broke, which one recovered, and which signals disappeared when tests were skipped or removed.

![Terminal demo of ci_regression_report.py on the sample billing snapshots. Both runs show 3 passed, 1 failed, and 2 skipped. The report names session.expiry as a new failure, billing.export.totals as a new skip, search.date-filter as recovered, search.empty-state as execution restored, billing.invoice.currency as added, and billing.export.columns as removed. The shell then prints exit code 1.](docs/sample-regression-report.gif)

## Compare two recorded Playwright runs

Both runs passed. The full suite ran 12 tests, and a deliberate checkout filter reduced the candidate to 9. The report returns **1** for review and names the three missing checkout checks. [Evidence and reproduction instructions](examples/playwright/README.md)

```powershell
python ci_regression_report.py examples/playwright/baseline.json examples/playwright/candidate.json
```

You can also create snapshots from completed pytest JUnit reports. The converter uses each testcase’s `classname::name` and writes only test IDs and outcomes to standard output.

```powershell
python junit_to_snapshot.py path/to/pytest-report.xml
```

The converter accepts flat completed pytest suites whose explicit `tests` counts match their testcase records. Optional suite or root `failures`, `errors` and `skipped` counts must match the recorded outcome elements. Unknown children, nested suites, unstructured text directly inside suite/testcase containers and testcase `status`/`result` attributes return **2**, with no partial snapshot. Those attributes are unsupported outcome indicators, including when added by a customized pytest report. Known properties, captured output, outcome body text and ordinary location attributes remain supported.

A skipped testcase with a teardown error becomes `failed`; both XML outcome counters still count. Duplicate IDs remain unsupported, including reports with separate failure and teardown-error cases for the same ID. Older pytest versions can also emit inconsistent testcase counts around teardown errors; these reports still return **2**, rather than being repaired or partially converted. [Evidence-boundary tests](tests/test_junit_evidence.py) exercise these rules. A self-consistent report can still omit work; the converter cannot prove which tests should have run.

[Follow Dave on GitHub](https://github.com/dkupratis-debug) for Python checks that find missing tests in passing builds.

## Try the fictional release review

From this folder, run the following commands with Python 3.11 or newer. There are no packages to install.

```powershell
python ci_regression_report.py examples/baseline.json examples/candidate.json
python ci_regression_report.py examples/baseline.json examples/candidate.json --format json
```

Both runs of the fictional billing app show **3 passed, 1 failed, and 2 skipped**. Reviewing the IDs reveals five changes to existing tests and one addition.

| Finding | Evidence |
| --- | --- |
| New failure | `session.expiry` passed before and now fails. |
| New skip | `billing.export.totals` ran before and is now skipped. |
| Removed | `billing.export.columns` passed before and is missing from the candidate snapshot. |
| Recovered | `search.date-filter` failed before and now passes. |
| Execution restored | `search.empty-state` was skipped before and now passes. |
| Added | `billing.invoice.currency` appears in the candidate and passes. |

The example returns **1**. A reviewer should investigate the session failure and confirm that export checks were skipped or removed intentionally.

## Snapshot format

```json
{
  "schema_version": 1,
  "tests": {
    "billing.export.totals": "passed",
    "session.expiry": "skipped"
  }
}
```

- Each snapshot is a UTF-8 JSON file up to 256,000 bytes with 1 to 2,000 tests.
- Use stable IDs from your test runner or export. IDs must be 1 to 128 characters and start with an ASCII letter, digit, or underscore. The remaining characters can also include dots, slashes, colons, hashes, brackets, and hyphens.
- Each status is `passed`, `failed`, or `skipped`. Duplicate keys and extra fields are rejected.
- Use snapshots with comparable suite scope. If CI shards or filters changed, confirm that with the release owner before treating missing IDs as losses.

Exit **0** means there are no review flags under the comparison rules. Exit **1** means a current failure, newly skipped test, or removed ID needs review. Exit **2** means an input could not be read or validated. Both report formats preserve that exit behavior.

Added tests that fail or skip are also listed as failures or skips. Existing skipped tests remain visible in the counts. The report describes what the snapshots record and cannot determine whether the changed behavior is intentional. The CLI reads the two supplied files and writes the report to standard output. It does not run tests or make network requests.

## Test

```powershell
python -B -m unittest discover -s tests -v
```

The tests cover the recorded and fictional release examples, identical counts with moving failures, new and existing failures, restored execution, skipped tests, malformed input, size limits, and JUnit conversion.

## License

[MIT](LICENSE)
