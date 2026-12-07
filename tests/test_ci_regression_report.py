import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from ci_regression_report import MAX_BYTES, MAX_TESTS, InputError, compare, main, read_snapshot


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class ReportTests(unittest.TestCase):
    def test_recorded_playwright_run_flags_passing_but_narrower_suite(self):
        evidence = EXAMPLES / "playwright"
        report = compare(read_snapshot(evidence / "baseline.json"),
                         read_snapshot(evidence / "candidate.json"))
        self.assertEqual(report["decision"], "review_required")
        self.assertEqual(report["counts"]["baseline"], {"passed": 12, "failed": 0, "skipped": 0})
        self.assertEqual(report["counts"]["current"], {"passed": 9, "failed": 0, "skipped": 0})
        self.assertEqual(
            report["changes"]["removed"],
            {
                "tests.test_checkout::test_checkout_completes_with_thank_you[chromium]": "passed",
                "tests.test_checkout::test_checkout_requires_first_name[chromium]": "passed",
                "tests.test_checkout::test_checkout_requires_postal_code[chromium]": "passed",
            },
        )

    def test_fictional_run_explains_equal_pass_counts(self):
        report = compare(read_snapshot(EXAMPLES / "baseline.json"),
                         read_snapshot(EXAMPLES / "candidate.json"))

        self.assertEqual(report["decision"], "review_required")
        self.assertEqual(report["counts"]["baseline"], report["counts"]["current"])
        self.assertEqual(report["changes"]["new_failures"], {"session.expiry": "failed"})
        self.assertEqual(report["changes"]["new_skips"], {"billing.export.totals": "skipped"})
        self.assertEqual(report["changes"]["removed"], {"billing.export.columns": "passed"})
        self.assertEqual(report["changes"]["recovered"], {"search.date-filter": "passed"})
        self.assertEqual(report["changes"]["execution_restored"], {"search.empty-state": "passed"})
        self.assertEqual(report["changes"]["added"], {"billing.invoice.currency": "passed"})

    def test_new_failures_and_skips_also_include_newly_added_tests(self):
        report = compare({"one": "passed"}, {"one": "passed", "two": "failed", "three": "skipped"})
        self.assertEqual(report["changes"]["new_failures"], {"two": "failed"})
        self.assertEqual(report["changes"]["new_skips"], {"three": "skipped"})
        self.assertEqual(list(report["changes"]["added"]), ["three", "two"])
        self.assertEqual(report["decision"], "review_required")

    def test_unchanged_failures_still_require_review(self):
        report = compare({"one": "failed"}, {"one": "failed"})
        self.assertFalse(report["changes"]["new_failures"])
        self.assertEqual(report["changes"]["still_failing"], {"one": "failed"})
        self.assertEqual(report["decision"], "review_required")

    def test_unchanged_skips_are_never_counted_as_passing(self):
        report = compare({"one": "skipped"}, {"one": "skipped"})
        self.assertEqual(report["counts"]["current"], {"passed": 0, "failed": 0, "skipped": 1})
        self.assertEqual(report["decision"], "clear")

    def test_cli_produces_json_even_when_it_flags_review(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            result = main([str(EXAMPLES / "baseline.json"), str(EXAMPLES / "candidate.json"),
                           "--format", "json"])
        self.assertEqual(result, 1)
        self.assertEqual(json.loads(stdout.getvalue())["decision"], "review_required")

    def test_passing_snapshots_return_zero(self):
        with tempfile.TemporaryDirectory() as work:
            snapshot = Path(work) / "passing.json"
            snapshot.write_text('{"schema_version":1,"tests":{"sample::valid[USD]":"passed"}}',
                                encoding="utf-8")
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                result = main([str(snapshot), str(snapshot)])
            self.assertEqual(result, 0)
            self.assertIn("1 passed, 0 failed, 0 skipped", stdout.getvalue())


class SnapshotTests(unittest.TestCase):
    def test_rejects_malformed_duplicate_wrong_version_and_invalid_states(self):
        examples = (
            b"\xff",
            b'{"schema_version": 1,',
            b'{"schema_version":1,"tests":{"repeat":"passed","repeat":"failed"}}',
            b'{"schema_version":true,"tests":{"one":"passed"}}',
            b'{"schema_version":1,"tests":{"one":"unknown"}}',
            b'{"schema_version":1,"tests":{"one":null}}',
            rb'{"schema_version":1,"tests":{"one\u001b":"passed"}}',
            b'{"schema_version":1,"tests":{},"details":"unrecognized"}',
            b'{"schema_version":1,"tests":{}}',
        )
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "bad.json"
            for data in examples:
                with self.subTest(data=data):
                    path.write_bytes(data)
                    with self.assertRaises(InputError):
                        read_snapshot(path)

    def test_rejects_files_and_test_counts_over_limits(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "too-big.json"
            path.write_bytes(b" " * (MAX_BYTES + 1))
            with self.assertRaisesRegex(InputError, "file exceeds"):
                read_snapshot(path)
            payload = {"schema_version": 1,
                       "tests": {f"test_{i}": "passed" for i in range(MAX_TESTS + 1)}}
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "entries"):
                read_snapshot(path)

    def test_invalid_cli_input_does_not_echo_snapshot_content_or_print_a_report(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "bad.json"
            path.write_text('{"schema_version":1,"tests":{"fictional_value":"not-a-status"}}',
                            encoding="utf-8")
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = main([str(EXAMPLES / "baseline.json"), str(path)])
            self.assertEqual(result, 2)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("Invalid current snapshot", stderr.getvalue())
            self.assertNotIn("fictional_value", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
