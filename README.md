# szlholdings.com

<!-- szl:header v1 -->
<!-- Native identity: szl-brand@4309f6fce89179331b0b3ed8c99494e76c5be256; Orbit v2 icon. -->
<p>
  <a href="https://github.com/szl-holdings">
    <img src="https://raw.githubusercontent.com/szl-holdings/szl-brand/4309f6fce89179331b0b3ed8c99494e76c5be256/kit/logos/orbit-v2/suite/szl-icon-32.svg" alt="SZL Holdings — Orbit v2" width="32" height="32" />
  </a>
</p>

**Control before action. Evidence after.**

[Product](https://a-11-oy.com) · [Proof](https://a11oy.net) · [GitHub organization](https://github.com/szl-holdings)
<!-- /szl:header -->

Company domain-of-record page for SZL Holdings, served by GitHub Pages from the root of this repository.

- Hostname: `szlholdings.com` (see `CNAME`); `www.szlholdings.com` redirects here once its CNAME exists.
- Content: the home page (`index.html`), public [investor](investors/index.html) and [developer](developers/index.html) diligence/onboarding pages, the [`/pypi/`](pypi/index.html) mirror page, `404.html`,
  `robots.txt`, `sitemap.xml` and `.well-known/security.txt`.
- No build step at deploy time and no external requests (system fonts, inline CSS); the tools in `tools/` are
  standard-library Python. `.nojekyll` keeps `.well-known/` served.
- Pages publishes the repository root as-is, so every tracked file is public. `.gitignore` keeps bytecode and build
  output out of the tree.

## Scope and data boundary

Clinical scope is UNKNOWN, including whether the repository is not for clinical use. GitHub Pages publishes the repository root as-is, so every tracked file is public. The `/pypi/` page is a published-only, allowlisted public projection of the private canonical `szl-holdings/szl-org-health` manifest; unpublished, held, internal, and third-party project identities are omitted.

## Historical status on 2026-11-17

The Pages build deploys, but the apex `A` record at the current DNS host (Google Cloud DNS; registrar Squarespace
Domains) points at `34.111.179.208`, not GitHub Pages, so `https://szlholdings.com/` does not serve this page. A bounded Windows readback on 2026-11-17 at 19:38 UTC returned that A record and a TLS handshake failure; this is a point-in-time observation, not continuous monitoring. The
`live` job in `verify` (Mondays and on manual dispatch) fails closed until it does
([last run, 2026-11-04](https://github.com/szl-holdings/szlholdings.com/actions/runs/41861152725):
`curl: (35) TLS connect error`).
A Cloudflare zone with DNS-only records was reported as staged at that time.

## DNS contract

| Record | Name | Value |
|---|---|---|
| A | `@` | `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` |
| AAAA (optional) | `@` | `2606:50c0:8000::153`, `2606:50c0:8001::153`, `2606:50c0:8002::153`, `2606:50c0:8003::153` |
| CNAME | `www` | `szl-holdings.github.io` |
| MX / TXT (SPF, DKIM) | `@`, `google._domainkey` | unchanged, Google Workspace |
| TXT (DMARC) | `_dmarc` | `v=DMARC1; p=none` (monitor-only) in the staged Cloudflare zone |

## DNS review before a Pages migration

The repository describes the Pages option. Confirm the hosting decision in
[issue #26](https://github.com/szl-holdings/szlholdings.com/issues/26) and read the current provider state
before considering any change. The earlier staging note is historical. Keep the current nameservers in
place during a web-only change. A nameserver move requires a separate review of delegation, DNSSEC,
the full zone, and the rollback plan.

Compare complete, normalized, operator-supplied inventories outside the checkout. Every tracked file here is
public. Never commit provider exports or paste them in CI logs.

```sh
python3 tools/pages_plan.py < /private/path/to/plan.json
```

Use one UTF-8 JSON object up to 4 MiB with exactly `before`, `after` and `selectors`. The last is a nonempty
list of all active DKIM selector labels. Both snapshots have these fields.

- `zone` must equal `szlholdings.com`, `complete` must be the boolean `true`, and `records` contains one row per value.
- Each row has a lowercase relative `name` (`@` for the apex), uppercase `type`, string `value` and boolean
  `proxied`. Use absolute MX and CNAME targets with a trailing dot. Join TXT chunks without presentation quotes.
  Include integer `priority` for MX and preserve optional integer `ttl` consistently. Do not omit unsupported
  records to make the plan pass. See `tests/test_pages_plan.py` for synthetic inputs.

The comparison permits only the documented apex addresses and DNS-only www alias. Missing mail evidence,
changed protected records, ambiguous input and direct mail dependencies on changed addresses block the
plan. Resolve missing DMARC evidence separately before resubmitting. Exit 2 means blocked. Exit 0 only
means the supplied snapshots match this policy. The tool cannot authenticate exports, discover selectors,
resolve indirect dependencies, validate mail delivery or authorize a change. Review those independently.
After an approved migration, verify certificate issuance, HTTPS enforcement, all five live paths and mail delivery.

## /pypi/ public mirror

`pypi/` exposes a **published-only, allowlisted public projection** of the private canonical
`szl-holdings/szl-org-health` manifest, with source commit and source-manifest SHA-256.
Unpublished/held/internal/third-party project identities are omitted. The canonical workflow,
gate and generator remain byte-for-byte mirrors; the release contract (`release-path.md`) has a
provenance comment prepended. `MIRROR.json` records the source commit and mirror time. This is a
dated source snapshot, not a claim of current PyPI version or independent attestation status.
Refresh only from a clean checkout that can read the private canonical source:

## What this is NOT

- As of the 2026-11-17 readback, `https://szlholdings.com/` did not serve this page; the observation was point-in-time, not continuous monitoring.
- The `www.szlholdings.com` redirect is not established by the excerpt; it redirects only once its CNAME exists.
- The `/pypi/` mirror is not a claim of current PyPI version or independent attestation status; it is a dated source snapshot.
- Mirror refresh is not supported from an arbitrary checkout; it requires a clean checkout that can read the private canonical source.
- The Pages records must not be proxied; they must stay DNS-only for GitHub to issue the certificate.

```
python3 tools/mirror_pypi_governance.py /path/to/szl-org-health
```

## Refreshing the package table

```
python3 tools/render_packages.py
```

reads `pypi/pypi-packages.v1.json` (the mirror) and rewrites the rows between the `packages:start` /
`packages:end` markers, the queued list and the read date. The read date is the manifest's `generated_at` (when the
szl-org-health audit read PyPI), so re-rendering unchanged data never re-dates the page. `--check` exits 2 on drift
without writing. Commit the result through a pull request.

## Verify locally

Standard library only, nothing to install:

```
python3 tools/verify_site.py               # structural checks: markup, no third-party requests, local links, sitemap, CNAME, security.txt
python3 tools/render_packages.py --check   # the package table matches the mirrored manifest
python3 -m unittest discover -s tests -v   # tests for the site tools and repository hygiene
```

With pytest instead: `python3 -m pip install -e '.[test]' && python3 -m pytest`. `pyproject.toml` describes no
installable package; it only provides that test environment and is marked `Private :: Do Not Upload`.

The scheduled and manual live check compares the apex, developer, investor, package and security-contact responses with the exact Git blobs for the default-branch revision checked out by the live job, including on manual dispatch from another ref. Each route must return HTTP 200, its expected media type and the committed bytes over verified HTTPS within 30 seconds. The log records timing and digest evidence per route. A revision mismatch can indicate a deployment still propagating. Run it from a Git checkout with `python3 tools/verify_live_site.py`. The transport uses curl, and the local TLS tests use OpenSSL.

CI: `verify` runs the structural checks and the unit tests on every pull request and every push to `main`
(`structural`), and the drift check and the live HTTPS probe on Mondays and on manual dispatch (`drift`, `live`).
`CodeQL` analyses Python and the workflows through the organization's SHA-pinned reusable workflow.

## Claims policy and proof boundary

Everything on the page is checkable: links resolve to the GitHub organization, the Hugging Face organization,
PyPI project pages and the live product. Nothing here asserts a result that is not published elsewhere with evidence.

What the checks prove: the committed page is well-formed, loads nothing from third parties, its local links and sitemap
URLs resolve, its package table equals the mirrored manifest, and `security.txt` is current. What they do not prove:
that `https://szlholdings.com/` serves this page (only the `live` job measures that), that the table matches PyPI today
(it shows the manifest's read date; newer releases may exist), that external sites are up, or the organization-profile
statements on the page (two-factor requirement, contact address), which CI cannot read.

Estate on Hugging Face: models, datasets and Spaces are published under the [SZLHOLDINGS](https://huggingface.co/SZLHOLDINGS) org.

## License

Apache-2.0 — see [LICENSE](LICENSE).
