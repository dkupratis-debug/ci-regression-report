# Playwright checkout coverage example

On December 7, 2026, the full Chromium suite passed 12 tests in 15.72 seconds. A second run passed 9 tests in 9.06 seconds after deliberately omitting `tests/test_checkout.py`. Both runs used the same source commit and the public Sauce Demo storefront. [Playwright QA Demo source](https://github.com/dkupratis-debug/playwright-qa-demo/tree/2bc10331dbb5084d280331838ef5af502be4007a)

The reduced candidate simulates a pipeline filter that drops coverage. The saved snapshots come from the two runs’ JUnit reports. Comparing them returns `1` and names the three removed checks.

```text
REVIEW REQUIRED
Baseline  12 passed, 0 failed, 0 skipped
Current  9 passed, 0 failed, 0 skipped

Removed tests
  tests.test_checkout::test_checkout_completes_with_thank_you[chromium] [passed]
  tests.test_checkout::test_checkout_requires_first_name[chromium] [passed]
  tests.test_checkout::test_checkout_requires_postal_code[chromium] [passed]
```

Those three checks passed in the full run. The candidate has no result for them, so checkout completion and both form validations need review before claiming equivalent coverage.

## Reproduce from the source

Run the two suites from a separate checkout with Python 3.11 or newer and access to the public demo site. On Windows, use a short path for the checkout and environment.

```powershell
git clone https://github.com/dkupratis-debug/playwright-qa-demo.git
Set-Location playwright-qa-demo
git switch --detach 2bc10331dbb5084d280331838ef5af502be4007a
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
$env:BASE_URL = "https://www.saucedemo.com"
.\.venv\Scripts\python.exe -m pytest -o addopts= --browser chromium -q --junitxml=reports/evidence-baseline.xml
.\.venv\Scripts\python.exe -m pytest -o addopts= --browser chromium -q --ignore=tests/test_checkout.py --junitxml=reports/evidence-candidate.xml
```

Then run the conversion and comparison from this project’s root. The paths assume the two repositories are siblings.

```powershell
python junit_to_snapshot.py ../playwright-qa-demo/reports/evidence-baseline.xml | Set-Content -Encoding Ascii baseline.json
python junit_to_snapshot.py ../playwright-qa-demo/reports/evidence-candidate.xml | Set-Content -Encoding Ascii candidate.json
python ci_regression_report.py baseline.json candidate.json
```

The converter accepts UTF-8 pytest JUnit XML up to 256,000 bytes and checks each declared suite count. It rejects duplicate test IDs and document type or entity declarations. The committed snapshots contain only IDs and normalized outcomes. The saved raw reports remain local.
