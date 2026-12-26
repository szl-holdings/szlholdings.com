"""Compare the live corporate site with immutable files in the checked-out revision."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://szlholdings.com"
ROUTES = (
    ("/", "index.html", "text/html"),
    ("/developers/", "developers/index.html", "text/html"),
    ("/investors/", "investors/index.html", "text/html"),
    ("/pypi/", "pypi/index.html", "text/html"),
    ("/.well-known/security.txt", ".well-known/security.txt", "text/plain"),
)


def probe(origin, route, expected, expected_type, deadline=30):
    """Require the canonical HTTPS response itself to deliver the committed bytes."""
    with tempfile.TemporaryDirectory() as work:
        body = Path(work) / "response"
        result = subprocess.run(
            [
                "curl", "--disable", "--silent", "--show-error", "--proto", "=https",
                "--max-time", str(deadline), "--max-filesize", str(max(len(expected), 1)),
                "--header", "Accept-Encoding: identity", "--output", str(body),
                "--write-out", "%{response_code}\\n%{content_type}\\n%{time_total}", origin + route,
            ],
            capture_output=True, text=True, check=False,
        )
        fields = result.stdout.split("\n")
        status = int(fields[0]) if fields and fields[0].isdigit() else 0
        media = fields[1].split(";", 1)[0].strip().lower() if len(fields) > 1 else ""
        facts = {
            "path": route,
            "http_status": status,
            "media_type": media,
            "curl_exit": result.returncode,
            "expected_sha256": hashlib.sha256(expected).hexdigest(),
        }
        if len(fields) == 3:
            facts["seconds"] = float(fields[2])
        if result.returncode in {35, 51, 60}:
            state = "LIVE_TLS_FAILED"
        elif result.returncode == 28:
            state = "LIVE_TIMEOUT"
        elif result.returncode and result.returncode != 63:
            state = "LIVE_PROBE_FAILED"
        elif status != 200:
            state = "LIVE_HTTP_MISMATCH"
        elif media != expected_type:
            state = "LIVE_MEDIA_MISMATCH"
        elif result.returncode == 63:
            state = "LIVE_CONTENT_MISMATCH"
        else:
            actual = body.read_bytes()
            facts["served_sha256"] = hashlib.sha256(actual).hexdigest()
            state = "LIVE_HTTPS_OK" if actual == expected else "LIVE_CONTENT_MISMATCH"
        return {**facts, "state": state}


def main():
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    verdict = "LIVE_HTTPS_OK"
    for route, path, media in ROUTES:
        expected = subprocess.check_output(["git", "cat-file", "blob", f"{revision}:{path}"], cwd=ROOT)
        result = probe(ORIGIN, route, expected, media)
        print(json.dumps({"source_revision": revision, **result}), flush=True)
        if verdict == "LIVE_HTTPS_OK" and result["state"] != verdict:
            verdict = result["state"]
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"state={verdict}\n")
    return int(verdict != "LIVE_HTTPS_OK")


if __name__ == "__main__":
    sys.exit(main())
