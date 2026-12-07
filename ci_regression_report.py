"""Compare two small JSON test snapshots without running their test suites."""

import argparse
import json
import re
import sys
from pathlib import Path


MAX_BYTES = 256_000
MAX_TESTS = 2_000
TEST_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:/#\[\]-]{0,127}")
STATUSES = ("passed", "failed", "skipped")
CHANGE_LABELS = {
    "new_failures": "New failures",
    "still_failing": "Failures already present",
    "new_skips": "New skips",
    "recovered": "Failed tests now passing",
    "execution_restored": "Previously skipped tests now passing",
    "added": "Added tests",
    "removed": "Removed tests",
}


class InputError(ValueError):
    """A snapshot cannot be compared safely."""


def reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate JSON key")
        result[key] = value
    return result


def read_snapshot(path):
    try:
        with path.open("rb") as source:
            payload = source.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("could not read file") from None

    if len(payload) > MAX_BYTES:
        raise InputError(f"file exceeds {MAX_BYTES:,} bytes")
    try:
        snapshot = json.loads(payload.decode("utf-8"), object_pairs_hook=reject_duplicates)
    except InputError:
        raise
    except (ValueError, RecursionError):
        raise InputError("expected a valid UTF-8 JSON object") from None

    if not isinstance(snapshot, dict) or snapshot.keys() != {"schema_version", "tests"}:
        raise InputError("expected exactly schema_version and tests")
    if type(snapshot["schema_version"]) is not int or snapshot["schema_version"] != 1:
        raise InputError("schema_version must be 1")
    tests = snapshot["tests"]
    if not isinstance(tests, dict) or not 1 <= len(tests) <= MAX_TESTS:
        raise InputError(f"tests must be an object with 1 to {MAX_TESTS:,} entries")
    for test_id, status in tests.items():
        if not TEST_ID.fullmatch(test_id):
            raise InputError("test ID contains unsupported characters or exceeds 128 characters")
        if not isinstance(status, str) or status not in STATUSES:
            raise InputError("test status must be passed, failed, or skipped")
    return tests


def compare(baseline, current):
    changes = {name: {} for name in CHANGE_LABELS}
    for test_id in sorted(baseline.keys() | current.keys()):
        previous = baseline.get(test_id)
        latest = current.get(test_id)

        if latest is None:
            changes["removed"][test_id] = previous
            continue
        if previous is None:
            changes["added"][test_id] = latest
        if latest == "failed":
            category = "still_failing" if previous == "failed" else "new_failures"
            changes[category][test_id] = latest
        elif latest == "skipped" and previous != "skipped":
            changes["new_skips"][test_id] = latest
        elif latest == "passed" and previous == "failed":
            changes["recovered"][test_id] = latest
        elif latest == "passed" and previous == "skipped":
            changes["execution_restored"][test_id] = latest

    counts = {}
    for label, snapshot in (("baseline", baseline), ("current", current)):
        counts[label] = {status: 0 for status in STATUSES}
        for status in snapshot.values():
            counts[label][status] += 1

    review_keys = ("new_failures", "still_failing", "new_skips", "removed")
    return {
        "decision": "review_required" if any(changes[key] for key in review_keys) else "clear",
        "counts": counts,
        "changes": changes,
    }


def format_text(report):
    lines = [
        "REVIEW REQUIRED" if report["decision"] == "review_required" else "NO REVIEW FLAGS"
    ]
    for label, counts in report["counts"].items():
        counts_text = ", ".join(f"{count} {status}" for status, count in counts.items())
        lines.append(f"{label.title()}  {counts_text}")

    for name, changes in report["changes"].items():
        if changes:
            lines.extend(("", CHANGE_LABELS[name]))
            lines.extend(f"  {test_id} [{status}]" for test_id, status in changes.items())
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="known-good or previous summary")
    parser.add_argument("current", type=Path, help="candidate summary")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)

    snapshots = []
    for label in ("baseline", "current"):
        try:
            snapshots.append(read_snapshot(getattr(args, label)))
        except InputError as error:
            print(f"Invalid {label} snapshot: {error}", file=sys.stderr)
            return 2

    report = compare(*snapshots)
    print(json.dumps(report, indent=2) if args.format == "json" else format_text(report))
    return 1 if report["decision"] == "review_required" else 0


if __name__ == "__main__":
    sys.exit(main())
