"""Convert a bounded pytest JUnit XML report to a CI Regression Report snapshot."""

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from ci_regression_report import MAX_BYTES, MAX_TESTS, TEST_ID, InputError


OUTCOME_COUNTS = {"failure": "failures", "error": "errors", "skipped": "skipped"}
METADATA = {"properties", "system-out", "system-err"}


def check_children(element, allowed):
    """Do not silently drop unsupported outcome evidence or nested suites."""
    if (element.text or "").strip():
        raise InputError("unstructured text in JUnit container")
    for child in element:
        if child.tag not in allowed or (child.tail or "").strip():
            raise InputError("unsupported JUnit child element or text")
        if child.tag == "properties":
            check_children(child, {"property"})
        elif child.tag in METADATA | set(OUTCOME_COUNTS) | {"property"} and len(child):
            raise InputError("unsupported nested JUnit metadata or outcome")


def check_counts(element, expected):
    """Optional summaries must agree; compare digits without unbounded int parsing."""
    for name, count in expected.items():
        declared = element.get(name)
        if declared is None:
            continue
        if (not declared.isascii() or not declared.isdigit()
                or (declared.lstrip("0") or "0") != str(count)):
            raise InputError("JUnit summary counts do not match testcase evidence")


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
        check_children(root, {"testsuite"})
        suites = list(root)
    else:
        raise InputError("expected one or more JUnit test suites")

    tests = {}
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for suite in suites:
        check_children(suite, {"testcase"} | METADATA)
        cases = suite.findall("testcase")
        if suite.get("tests") != str(len(cases)):
            raise InputError("suite test count does not match the cases in the report")
        counts = {"tests": len(cases), "failures": 0, "errors": 0, "skipped": 0}
        for case in cases:
            check_children(case, set(OUTCOME_COUNTS) | METADATA)
            if "status" in case.attrib or "result" in case.attrib:
                raise InputError("testcase status/result attributes are unsupported outcome indicators")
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
            for element in case:
                if element.tag in OUTCOME_COUNTS:
                    counts[OUTCOME_COUNTS[element.tag]] += 1
            if outcomes & {"error", "failure"}:
                tests[test_id] = "failed"
            elif "skipped" in outcomes:
                tests[test_id] = "skipped"
            else:
                tests[test_id] = "passed"
        check_counts(suite, counts)
        for name, count in counts.items():
            totals[name] += count

    if root.tag == "testsuites":
        check_counts(root, totals)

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
