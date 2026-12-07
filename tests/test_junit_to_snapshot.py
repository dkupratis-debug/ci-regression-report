import tempfile
import unittest
from pathlib import Path

from ci_regression_report import InputError
from junit_to_snapshot import read_junit


class JunitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "summary.xml"

    def parse(self, document):
        self.path.write_text(document, encoding="utf-8")
        return read_junit(self.path)

    def test_converts_summary_to_valid_test_ids_and_statuses(self):
        parsed = self.parse(
            '<testsuites><testsuite tests="4">'
            '<testcase classname="tests.test_cart" name="test_cart[chromium]"/>'
            '<testcase classname="tests.test_cart" name="test_error[chromium]">'
            '<error>hidden</error></testcase>'
            '<testcase classname="tests.test_cart" name="test_failure[chromium]">'
            '<failure>hidden</failure></testcase>'
            '<testcase classname="tests.test_cart" name="test_skip[chromium]">'
            '<skipped/></testcase>'
            '</testsuite></testsuites>'
        )
        self.assertEqual(
            parsed,
            {
                "tests.test_cart::test_cart[chromium]": "passed",
                "tests.test_cart::test_error[chromium]": "failed",
                "tests.test_cart::test_failure[chromium]": "failed",
                "tests.test_cart::test_skip[chromium]": "skipped",
            },
        )

    def test_duplicate_ids_and_inconsistent_counts_are_rejected(self):
        case = '<testcase classname="test_example" name="test_value"/>'
        with self.assertRaisesRegex(InputError, "duplicate"):
            self.parse(f'<testsuite tests="2">{case}{case}</testsuite>')
        with self.assertRaisesRegex(InputError, "test count"):
            self.parse(f'<testsuite tests="2">{case}</testsuite>')

    def test_rejects_dtd_malformed_and_empty_reports(self):
        for document in ("<!DOCTYPE testsuite><testsuite tests='0' />",
                         "<testsuite", "<testsuite tests='0' />"):
            with self.subTest(document=document):
                with self.assertRaises(InputError):
                    self.parse(document)


if __name__ == "__main__":
    unittest.main()
