"""Check a proposed Pages web-record change against two offline DNS inventories.

Read a normalized JSON plan on stdin. No network, provider credentials or writes.
Passing is a snapshot comparison only. It grants no change authority.
"""

import ipaddress
import json
import re
import sys
from collections import Counter

ZONE = "szlholdings.com"
APEX_V4 = sorted(f"185.199.{i}.153" for i in range(108, 112))
APEX_V6 = sorted(f"2606:50c0:{i}::153" for i in range(8000, 8004))
WWW = "szl-holdings.github.io."
SELECTOR = re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?")
MAX_BYTES = 4 * 1024 * 1024
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.ASCII | re.I)


def _absolute_target(value):
    return (value.endswith(".") and len(value) <= 254
            and all(LABEL.fullmatch(label) for label in value[:-1].split(".")))


def _snapshot(snapshot):
    if (not isinstance(snapshot, dict) or set(snapshot) != {"zone", "complete", "records"}
            or snapshot["zone"] != ZONE or snapshot["complete"] is not True
            or not isinstance(snapshot["records"], list) or not snapshot["records"]):
        raise ValueError("incomplete")

    rows = []
    for record in snapshot["records"]:
        if (not isinstance(record, dict)
                or set(record) - {"name", "type", "value", "priority", "proxied", "ttl"}
                or type(record.get("proxied")) is not bool):
            raise ValueError("record")
        name, kind, value = (record.get(k) for k in ("name", "type", "value"))
        if not all(isinstance(s, str) and s.strip() for s in (name, kind, value)):
            raise ValueError("field")
        if (not re.fullmatch(r"[A-Z][A-Z0-9-]*", kind) or name == ZONE or name.endswith("." + ZONE)
                or not re.fullmatch(r"@|(?:\*\.)?[a-z0-9_-]+(?:\.[a-z0-9_-]+)*|\*", name)):
            raise ValueError("owner or type")
        priority = record.get("priority")
        if kind in {"MX", "TXT"} and record["proxied"]:
            raise ValueError("invalid proxy")
        if kind in {"CNAME", "MX"} and not _absolute_target(value):
            raise ValueError("target")
        if kind == "MX":
            if type(priority) is not int or not 0 <= priority <= 65535:
                raise ValueError("mx")
        elif priority is not None:
            raise ValueError("priority")
        ttl = record.get("ttl")
        if ttl is not None and (type(ttl) is not int or ttl <= 0):
            raise ValueError("ttl")
        if kind in ("A", "AAAA"):
            value = str((ipaddress.IPv4Address if kind == "A" else ipaddress.IPv6Address)(value))
        rows.append((name, kind, value, priority, record["proxied"], ttl))
    if len(rows) != len(set(rows)):
        raise ValueError("duplicate")
    return rows


def _mail(rows, selectors):
    def values(owner, kind):
        return [v for n, k, v, _, _, _ in rows if (n, k) == (owner, kind)]

    errors = set()
    targets = {ZONE + ".", "www." + ZONE + "."}
    if any(k in {"MX", "CNAME"} and n != "www" and v.lower() in targets
           for n, k, v, *_ in rows):
        errors.add("WEB_DEPENDENCY_REVIEW")
    if not values("@", "MX"):
        errors.add("MX_REQUIRED")
    policies = [v for v in values("@", "TXT") if re.match(r"(?i)^v=spf1(?:\s|$)", v)]
    if len(policies) != 1:
        errors.add("SPF_REQUIRED")
    elif re.search(r"(?i)\s[+?~-]?a(?:[:/\s]|$)", policies[0]):
        errors.add("WEB_DEPENDENCY_REVIEW")
    policies = [v for v in values("_dmarc", "TXT") if re.match(r"(?i)^v=DMARC1\s*;", v)]
    if (len(policies) != 1 or len(re.findall(r"(?i);\s*p\s*=", policies[0])) != 1
            or not re.search(r"(?i);\s*p=(none|quarantine|reject)\s*(;|$)", policies[0])):
        errors.add("DMARC_REQUIRED")
    for selector in selectors:
        name = selector + "._domainkey"
        txt, aliases = values(name, "TXT"), values(name, "CNAME")
        if len(txt) + len(aliases) != 1 or (txt and (
                len(re.findall(r"(?i)(^|;)\s*p\s*=", txt[0])) != 1
                or not re.search(r"(?i)(^|;)\s*p=[^;\s]", txt[0]))):
            errors.add("DKIM_REQUIRED")
        if any(n == name and proxied for n, _, _, _, proxied, _ in rows):
            errors.add("DKIM_PROXY")
    return errors


def _protected(rows):
    return Counter(r for r in rows if r[:2] not in {
        ("@", "A"), ("@", "AAAA"), ("www", "A"), ("www", "AAAA"), ("www", "CNAME")
    })


def _web_ok(rows):
    apex = [r for r in rows if r[0] == "@" and r[1] in ("A", "AAAA", "CNAME")]
    www = [r for r in rows if r[0] == "www"]
    v4 = sorted(r[2] for r in apex if r[1] == "A")
    v6 = sorted(r[2] for r in apex if r[1] == "AAAA")
    return (v4 == APEX_V4 and (not v6 or v6 == APEX_V6)
            and len(apex) == len(v4) + len(v6)
            and [(r[1], r[2]) for r in www] == [("CNAME", WWW)]
            and all(not r[4] for r in apex + www))


def check(before, after, selectors):
    """Return fixed error codes. Never include record contents in diagnostics."""
    if (not isinstance(selectors, list) or not selectors
            or not all(isinstance(s, str) and SELECTOR.fullmatch(s) for s in selectors)
            or len(set(selectors)) != len(selectors)):
        return ["INVALID_SELECTOR_INVENTORY"]
    try:
        old, new = _snapshot(before), _snapshot(after)
    except ValueError:
        return ["INVALID_SNAPSHOT"]
    errors = _mail(old, selectors) | _mail(new, selectors)
    if _protected(old) != _protected(new):
        errors.add("PROTECTED_RECORD_DRIFT")
    if not _web_ok(new):
        errors.add("PAGES_WEB_MISMATCH")
    return sorted(errors)


def _unique(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("duplicate key")
    return result


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("size")
        plan = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        if not isinstance(plan, dict) or set(plan) != {"before", "after", "selectors"}:
            raise ValueError("scope")
        errors = check(**plan)
    except (ValueError, RecursionError, OSError):
        errors = ["INVALID_PLAN"]
    print(json.dumps({"snapshot_match": not errors, "errors": errors, "change_authorized": False}))
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
