# Contributor notes

This is a SAM.gov opportunity finder and bid-packet desk. Read this before changing how packets are built, how facts are filled, or how eligibility is decided.

## Design rules — do not relax these

- **Never invent a business fact.** If it is not in `company.toml`, it appears as a visible `[[FILL: ...]]`. A plausible-sounding UEI, rate, or past-performance reference is a false statement on a federal submission.
- **Never submit a bid.** There is no SAM.gov submission API. The tool prepares a packet; a person reviews and sends it.
- **Never write a price, a rate, or an hour figure the operator did not enter.** Rates come from the rate card; hours stay blank for the human.
- **Never claim a certification that is not on file.** Credential mapping is exact: an Enrolled Agent does not satisfy a CPA requirement; a planned certification does not count.
- **Never paste an API key or password into chat, a commit, or a tracked file.** The SAM key lives in gitignored `.env.local` locally, or in host / GitHub Actions secrets.

## Configuration

The live fact bank is `company.toml`. It is gitignored. Ship only `company.example.toml`.

```bash
cp company.example.toml company.toml
python3 company.py --profile services
```

`company.py` reads `company.toml` if present and otherwise tells the user to copy the example. Do not load the example as a live fact bank — its values are blank on purpose.

`packets/`, `drafts/`, `*.sqlite3`, `.env`, and `.env.local` are also gitignored. Do not commit generated bid output.

## Layout

| Path | Role |
|---|---|
| `find_opportunities.py` | SAM.gov fetch, filter, score, digest, CLI |
| `company.py` | Fact bank loader and readiness report |
| `packet.py` | Bid packet conveyor belt |
| `capability.py` | Sources Sought / RFI capability responses |
| `proposal.py` | Proposal markdown |
| `fillable.py` | `[[FILL: ...]]` markers |
| `webapp/` | Local (or deployed) bid desk |
| `tests/` | pytest; filled fixtures live under `tests/fixtures/` |
| `.github/workflows/` | tests, optional daily search, image publish |

Profiles are defined in `PROFILES` inside `find_opportunities.py` and must use the same keys as the tables in `company.toml` (`services` and `industrial` as shipped).

## Tests

```bash
pip install pytest
pytest
```

If you add a field to the fact bank, add it to `company.example.toml` (blank), update any fixture that should carry it, and add a test that a missing value stays a visible blank.
