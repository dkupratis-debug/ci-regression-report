"""A malformed or unsupported result must never become passing evidence."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ci_regression_report import InputError, compare
from junit_to_snapshot import read_junit


ROOT = Path(__file__).resolve().parents[1]
PASS = '<testcase classname="checkout" name="complete"/>'


class JunitEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'report.xml'

    def parse(self, xml):
        self.path.write_text(xml, encoding='utf-8')
        return read_junit(self.path)

    def test_suite_outcome_counts_cannot_contradict_testcases(self):
        for counter in ('failures', 'errors', 'skipped'):
            with self.subTest(counter=counter):
                with self.assertRaises(InputError):
                    self.parse(f'<testsuite tests="1" {counter}="1">{PASS}</testsuite>')

    def test_nonzero_outcomes_cannot_be_declared_zero(self):
        for outcome, counter in [('failure', 'failures'), ('error', 'errors'), ('skipped', 'skipped')]:
            with self.subTest(outcome=outcome):
                with self.assertRaises(InputError):
                    self.parse(f'<testsuite tests="1" {counter}="0"><testcase classname="a" name="b"><{outcome}/></testcase></testsuite>')

    def test_malformed_and_extreme_optional_counts_are_rejected(self):
        for count in ('-1', '+0', '0.0', 'NaN', '', ' 0 ', '\u0660', '9' * 5000):
            with self.subTest(count=count[:20]):
                with self.assertRaises(InputError):
                    self.parse(f'<testsuite tests="1" failures="{count}">{PASS}</testsuite>')

    def test_root_totals_cannot_hide_failed_or_missing_cases(self):
        for attributes in ('tests="2"', 'failures="1"', 'errors="1"', 'skipped="1"', 'failures="-1"'):
            with self.subTest(attributes=attributes):
                with self.assertRaises(InputError):
                    self.parse(f'<testsuites {attributes}><testsuite tests="1">{PASS}</testsuite></testsuites>')

    def test_unknown_or_nested_suite_children_are_rejected(self):
        for extra in ('<pending/>', '<testsuite tests="0"/>', '<failure>lost evidence</failure>'):
            with self.subTest(extra=extra):
                with self.assertRaises(InputError):
                    self.parse(f'<testsuite tests="1">{PASS}{extra}</testsuite>')

    def test_unknown_case_outcomes_cannot_be_inferred_as_passed(self):
        for child in ('<pending/>', '<rerunFailure/>', '<testcase/>', '<properties><pending/></properties>'):
            with self.subTest(child=child):
                with self.assertRaises(InputError):
                    self.parse(f'<testsuite tests="1"><testcase classname="a" name="b">{child}</testcase></testsuite>')

    def test_skip_then_teardown_error_is_failed_with_both_outcome_counters(self):
        # Real pytest output can contain both for one testcase; counters count
        # outcome elements, while the normalized snapshot gives errors priority.
        parsed = self.parse('<testsuite tests="1" errors="1" skipped="1" failures="0">'
                            '<testcase classname="a" name="b"><skipped/><error>teardown</error></testcase></testsuite>')
        self.assertEqual(parsed, {'a::b': 'failed'})

    def test_unsupported_outcome_attributes_do_not_imply_a_pass(self):
        for attributes in ('status="notrun"', 'result="suppressed"', 'status="run"'):
            with self.subTest(attributes=attributes):
                with self.assertRaises(InputError):
                    self.parse(f'<testsuite tests="1"><testcase classname="a" name="b" {attributes}/></testsuite>')

    def test_ordinary_case_location_attributes_remain_supported(self):
        result = self.parse('<testsuite tests="1"><testcase classname="a" name="b" '
                            'file="test_example.py" line="10" url="https://example.invalid/test"/></testsuite>')
        self.assertEqual(result, {'a::b': 'passed'})

    def test_unstructured_text_is_not_a_passing_case(self):
        for xml in (
            '<testsuite tests="1"><testcase classname="a" name="b">pending</testcase></testsuite>',
            f'<testsuite tests="1">failed{PASS}</testsuite>',
            f'<testsuite tests="1">{PASS}pending</testsuite>',
        ):
            with self.subTest(xml=xml):
                with self.assertRaises(InputError):
                    self.parse(xml)

    def test_supported_metadata_and_consistent_totals_keep_all_outcomes(self):
        cases = (
            '<testcase classname="a" name="passed"><properties><property name="owner" value="fictional"/></properties>'
            '<system-out>output</system-out><system-err>diagnostic</system-err></testcase>'
            '<testcase classname="a" name="failed"><failure message="assertion">details</failure></testcase>'
            '<testcase classname="a" name="errored"><error message="setup">details</error></testcase>'
            '<testcase classname="a" name="skipped"><skipped type="pytest.skip" message="reason"/></testcase>'
        )
        counts = 'tests="4" failures="1" errors="1" skipped="1"'
        result = self.parse(f'<testsuites {counts}><testsuite {counts}><properties><property name="run" value="sample"/></properties>{cases}</testsuite></testsuites>')
        self.assertEqual(result, {'a::passed': 'passed', 'a::failed': 'failed', 'a::errored': 'failed', 'a::skipped': 'skipped'})
        self.assertEqual(compare(result, result)['decision'], 'review_required')

    def test_minimal_report_still_works_without_optional_counters(self):
        self.assertEqual(self.parse(f'<testsuite tests="1">{PASS}</testsuite>'), {'checkout::complete': 'passed'})

    def test_cli_rejects_contradiction_without_printing_partial_snapshot_or_input(self):
        self.path.write_text(f'<testsuite tests="1" failures="1">{PASS}<properties><property name="private_note" value="fictional-private-value"/></properties></testsuite>', encoding='utf-8')
        result = subprocess.run([sys.executable, str(ROOT / 'junit_to_snapshot.py'), str(self.path)], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
        self.assertIn('Invalid JUnit report', result.stderr)
        self.assertNotIn('fictional-private-value', result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_cli_valid_snapshot_retains_comparison_contract(self):
        self.path.write_text(f'<testsuite tests="1" failures="0">{PASS}</testsuite>', encoding='utf-8')
        result = subprocess.run([sys.executable, str(ROOT / 'junit_to_snapshot.py'), str(self.path)], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data, {'schema_version': 1, 'tests': {'checkout::complete': 'passed'}})
        self.assertEqual(compare(data['tests'], data['tests'])['decision'], 'clear')
