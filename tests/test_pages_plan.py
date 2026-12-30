"""Exercise the optional Pages plan using only synthetic DNS snapshots."""

import copy
import unittest

from tools.pages_plan import check


def record(kind, owner, value, **extra):
    return dict(type=kind, name=owner, value=value, proxied=False, **extra)


def plan():
    before = {
        "zone": "szlholdings.com",
        "complete": True,
        "records": [
            record("MX", "@", "mx.example.net.", priority=10),
            record("TXT", "@", "v=spf1 mx -all"),
            record("TXT", "_dmarc", "v=DMARC1; p=reject"),
            record("TXT", "test._domainkey", "v=DKIM1; p=abc"),
            record("TXT", "other", "preserve-this-value"),
        ],
    }
    after = copy.deepcopy(before)
    before["records"].append(record("A", "@", "192.0.2.1"))
    after["records"].extend(record("A", "@", f"185.199.{i}.153") for i in range(108, 112))
    after["records"].append(record("CNAME", "www", "szl-holdings.github.io."))
    return before, after


def find(snapshot, kind, owner):
    return next(r for r in snapshot["records"] if (r["type"], r["name"]) == (kind, owner))


class PagesPlanTests(unittest.TestCase):
    def blocked(self, before, after, selectors=("test",)):
        errors = check(before, after, list(selectors))
        self.assertIsInstance(errors, list)
        self.assertTrue(errors)
        self.assertTrue(all(isinstance(code, str) for code in errors))
        self.assertNotIn("preserve-this-value", str(errors))

    def test_valid_plan_is_order_independent_and_does_not_modify_inputs(self):
        before, after = plan()
        after["records"].reverse()
        original = copy.deepcopy((before, after))
        self.assertEqual(check(before, after, ["test"]), [])
        self.assertEqual((before, after), original)

    def test_dkim_alias_and_full_ipv6_set(self):
        before, after = plan()
        for snapshot in (before, after):
            find(snapshot, "TXT", "test._domainkey").update(
                type="CNAME", value="key.example.net."
            )
        after["records"].extend(
            record("AAAA", "@", f"2606:50c0:{i}::153") for i in range(8000, 8004)
        )
        self.assertEqual(check(before, after, ["test"]), [])
        after["records"].pop()
        self.blocked(before, after)

    def test_snapshot_scope_and_completeness(self):
        for side in (0, 1):
            for field, value in (("complete", False), ("complete", 1),
                                 ("zone", "example.net"), ("records", [])):
                with self.subTest(side=side, field=field, value=value):
                    snapshots = plan()
                    snapshots[side][field] = value
                    self.blocked(*snapshots)

    def test_missing_mail_records_even_when_snapshots_agree(self):
        for kind, owner in (("MX", "@"), ("TXT", "@"), ("TXT", "_dmarc"),
                            ("TXT", "test._domainkey")):
            with self.subTest(kind=kind, owner=owner):
                before, after = plan()
                after["records"].remove(find(after, kind, owner))
                self.blocked(before, after)
                before["records"].remove(find(before, kind, owner))
                self.blocked(before, after)

    def test_selector_inventory_and_mx_priority_are_required(self):
        self.blocked(*plan(), selectors=[])
        self.blocked(*plan(), selectors=["test", "another"])
        before, after = plan()
        for snapshot in (before, after):
            del find(snapshot, "MX", "@")["priority"]
        self.blocked(before, after)

    def test_mail_changes_and_invalid_web_targets(self):
        for kind, owner, changes in (
            ("MX", "@", {"priority": 20}),
            ("TXT", "@", {"value": "v=spf1 -all"}),
            ("TXT", "other", {"value": "changed"}),
            ("A", "@", {"proxied": True}),
            ("A", "@", {"value": "192.0.2.1"}),
            ("CNAME", "www", {"proxied": True}),
            ("CNAME", "www", {"value": "other.example.net."}),
        ):
            with self.subTest(kind=kind, owner=owner, changes=changes):
                before, after = plan()
                find(after, kind, owner).update(changes)
                self.blocked(before, after)

    def test_additions_and_duplicate_records(self):
        for extra in (
            record("TXT", "new", "preserve-this-value"),
            record("TXT", "other", "preserve-this-value"),
            record("A", "www", "192.0.2.42"),
            record("A", "@", "185.199.108.153"),
        ):
            with self.subTest(kind=extra["type"], owner=extra["name"]):
                before, after = plan()
                after["records"].append(extra)
                self.blocked(before, after)

    def test_unchanged_mail_can_depend_on_web_addresses(self):
        for kind, name, changes in (
            ("MX", "@", {"value": "szlholdings.com."}),
            ("TXT", "@", {"value": "v=spf1 +a -all"}),
            ("TXT", "@", {"value": "v=spf1 a:www.szlholdings.com -all"}),
            ("TXT", "test._domainkey", {"type": "CNAME", "value": "WWW.szlholdings.com."}),
        ):
            with self.subTest(kind=kind, name=name):
                before, after = plan()
                for snapshot in (before, after):
                    find(snapshot, kind, name).update(changes)
                self.assertIn("WEB_DEPENDENCY_REVIEW", check(before, after, ["test"]))

    def test_invalid_mail_or_unknown_fields(self):
        for kind, owner, changes in (
            ("MX", "@", {"priority": False}),
            ("MX", "@", {"value": "relative"}),
            ("TXT", "@", {"proxied": True}),
            ("TXT", "other", {"name": "szlholdings.com"}),
            ("TXT", "other", {"extra": 1}),
            ("TXT", "_dmarc", {"value": "v=DMARC1; p=none; p=reject"}),
            ("TXT", "test._domainkey", {"value": "v=DKIM1; p=abc; p=def"}),
        ):
            with self.subTest(kind=kind, owner=owner):
                before, after = plan()
                for snapshot in (before, after):
                    find(snapshot, kind, owner).update(changes)
                self.blocked(before, after)

    def test_secondary_mx_and_selector_must_survive(self):
        before, after = plan()
        for snapshot in (before, after):
            snapshot["records"].extend([
                record("MX", "@", "backup.example.net.", priority=20),
                record("TXT", "second._domainkey", "v=DKIM1; p=xyz"),
            ])
        self.assertEqual(check(before, after, ["test", "second"]), [])
        after["records"].pop(-2)
        self.blocked(before, after, ["test", "second"])
        before["records"].pop(-2)
        after["records"].pop()
        self.blocked(before, after, ["test", "second"])

    def test_stdin_never_authorizes_or_discloses_records(self):
        import json
        from pathlib import Path
        import subprocess
        import sys

        tool = Path(__file__).resolve().parents[1] / "tools" / "pages_plan.py"
        before, after = plan()
        valid = json.dumps(dict(before=before, after=after, selectors=["test"]))
        ambiguous = valid.replace('"complete": true', '"complete": false, "complete": true')
        for data, code in [(valid, 0), (ambiguous, 2), ("preserve-this-value", 2)]:
            proc = subprocess.run([sys.executable, "-B", str(tool)], timeout=5,
                                  input=data, text=True, capture_output=True)
            self.assertEqual(proc.returncode, code)
            self.assertNotIn("preserve-this-value", proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertIs(result["change_authorized"], False)
            self.assertIs(result["snapshot_match"], code == 0)
