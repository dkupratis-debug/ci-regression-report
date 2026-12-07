"""Convert a bounded pytest JUnit XML report to a CI Regression Report snapshot."""

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from ci_regression_report import MAX_BYTES, MAX_TESTS, TEST_ID, InputError


def read_junit(path):
    try:
        with path.open("rb") as source:
            payload = source.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("could not read file") from None
    if len(payload) > MAX_BYTES:
        raise InputError(f"file exceeds {MAX_BYTES:,} bytes")

    try:
        document = payload.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InputError("expected UTF-8 XML") from None
    if "<!DOCTYPE" in document or "<!ENTITY" in document:
        raise InputError("document type and entity declarations are unsupported")
    try:
        root = ET.fromstring(document)
    except ET.ParseError:
        raise InputError("expected complete JUnit XML") from None

    if root.tag == "testsuite":
        suites = [root]
    elif root.tag == "testsuites" and all(child.tag == "testsuite" for child in root):
        suites = list(root)
    else:
        raise InputError("expected one or more JUnit test suites")

    tests = {}
    for suite in suites:
        cases = suite.findall("testcase")
        if suite.get("tests") != str(len(cases)):
            raise InputError("suite test count does not match the cases in the report")
        for case in cases:
            classname = case.get("classname")
            name = case.get("name")
            if not classname or not name:
                raise InputError("test case needs a classname and name")
            test_id = f"{classname}::{name}"
            if not TEST_ID.fullmatch(test_id):
                raise InputError("test ID contains unsupported characters or exceeds 128 characters")
            if test_id in tests:
                raise InputError("duplicate test ID")
            if len(tests) == MAX_TESTS:
                raise InputError(f"report exceeds {MAX_TESTS:,} tests")

            outcomes = {element.tag for element in case}
            if outcomes & {"error", "failure"}:
                tests[test_id] = "failed"
            elif "skipped" in outcomes:
                tests[test_id] = "skipped"
            else:
                tests[test_id] = "passed"

    if not tests:
        raise InputError("no completed test cases in the report")
    return dict(sorted(tests.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        tests = read_junit(args.report)
    except InputError as error:
        print(f"Invalid JUnit report: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"schema_version": 1, "tests": tests}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
