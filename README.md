<p align="center">
  <img src="assets/banner.svg" alt="fertilizer-allocation-guard banner" width="100%">
</p>

<h1 align="center">fertilizer-allocation-guard</h1>

<p align="center">
  <strong>Allocation lifted? Price capped? Farmer still waiting?</strong><br>
  An offline audit for fertilizer dealers and union-level monitors in Bangladesh:
  unlifted allocation, stock ledger, over-cap pricing, duplicate slips, and a
  fair FIFO plan for the farmer waitlist — from three CSV files.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License: MIT">
  <img src="https://img.shields.io/github/actions/workflow/status/abusamet/fertilizer-allocation-guard/ci.yml?branch=main&label=CI" alt="CI">
  <img src="https://img.shields.io/badge/version-0.1.0-blue" alt="Version 0.1.0">
  <img src="https://img.shields.io/badge/python-3.9%2B-yellow" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen" alt="PRs Welcome">
</p>

## Why this exists

Every season the same story repeats in Bangladesh: national fertilizer stock
is reported adequate, yet farmers queue for hours at dealer shops, get less
than they need, or pay above the fixed rate — while part of a dealer's
allocation was never lifted from the warehouse, or stock sits in the godown
while a waitlist grows outside. The records usually exist, but in separate
registers nobody cross-checks: the allocation letter, the lifting record, the
sale slips, and the informal queue of waiting farmers.

`fertilizer-allocation-guard` cross-checks those four records offline. It
ships **no price list and no allocation data** — every cap and limit comes
from your own CSV files and flags, so it stays correct whatever the current
official rates are.

## Key features

- **Unlifted allocation** — allocated vs lifted kg per dealer/fertilizer,
  with the unlifted percentage (`UNLIFTED_ALLOCATION`, `OVER_LIFTED`).
- **Stock ledger** — opening + lifted − damaged − sold; selling more than
  you hold is a critical `NEGATIVE_STOCK` flag.
- **Over-cap pricing** — each sale checked against the price cap on file;
  `OVERPRICE` reports the exact overcharge in taka. Sales with no cap on
  file are flagged `MISSING_PRICE_CAP` instead of silently passing.
- **Duplicate slips** — the same slip number on two sales (`DUPLICATE_SLIP`).
- **Fair-share checks** — optional `--max-kg-per-bigha` and
  `--max-kg-per-farmer` limits (`EXCESS_PER_BIGHA`,
  `REPEAT_BUYER_EXCESS` across `01…`/`+8801…` phone formats), plus
  `OUTSIDE_UNION` sales.
- **Held stock + fair queue** — stock sitting while a farmer has waited
  `--held-stock-days` or more (`HELD_STOCK_WHILE_WAITING`), and a FIFO
  allocation plan that serves the longest-waiting farmer first, capped per
  farmer.
- **Reports** — English/Bangla text, JSON, or CSV; phone numbers masked;
  `--strict` exits `2` on any critical flag so it can gate a daily routine.
- **Zero dependencies** — Python 3.9+ standard library only, fully offline.

## Architecture

<p align="center">
  <img src="assets/architecture.svg" alt="Architecture diagram" width="100%">
</p>

Three CSV inputs feed one deterministic audit engine; out come flags, the
stock table, and the waitlist plan. No network, no database, no secrets.

## Quick start

```bash
git clone https://github.com/abusamet/fertilizer-allocation-guard.git
cd fertilizer-allocation-guard
python -m fertilizer_allocation_guard audit \
  --allocations examples/allocations.csv \
  --sales examples/sales.csv \
  --waitlist examples/waitlist.csv \
  --max-kg-per-bigha 30 --max-kg-per-farmer 150 \
  --today 2027-01-01
```

Verified output on the bundled fictional examples:

```text
Fertilizer allocation audit
Sales checked: 5 | sold: 650 kg | unlifted: 1500 kg | overcharge: Tk 700 | critical flags: 3

Stock by dealer/fertilizer:
  Demo Traders UREA: allocated 5000 kg, lifted 3500 kg, sold 300 kg, stock 3400 kg, waitlist 5100 kg
  Demo Traders DAP: allocated 2000 kg, lifted 2000 kg, sold 150 kg, stock 1800 kg, waitlist 0 kg
  Sample Enterprise UREA: allocated 3000 kg, lifted 3200 kg, sold 200 kg, stock 3000 kg, waitlist 0 kg

Flags:
  ! [DUPLICATE_SLIP] S3: slip SL-002 already used on sale S2
  ! [OVERPRICE] S2: Demo Farmer B (017***02) paid 32.00/kg vs cap 25.00/kg on 100 kg
  ! [OVER_LIFTED] Sample Enterprise/UREA: lifted 200 kg more than allocated
  - [EXCESS_PER_BIGHA] S2: Demo Farmer B took 50.0 kg/bigha (limit 30.0)
  - [EXCESS_PER_BIGHA] S3: Demo Farmer C took 150.0 kg/bigha (limit 30.0)
  - [HELD_STOCK_WHILE_WAITING] Demo Traders/UREA: 3400 kg in stock while Demo Farmer E (017***05) waits 4 day(s) for 100 kg
  - [OUTSIDE_UNION] S3: sold to Otherpara but dealer union is Charpara
  - [REPEAT_BUYER_EXCESS] 017***01/UREA: same phone bought 200 kg UREA (cap 150 kg)
  - [REPEAT_BUYER_EXCESS] 017***04/UREA: same phone bought 200 kg UREA (cap 150 kg)
  - [UNLIFTED_ALLOCATION] Demo Traders/UREA: 1500 kg of 5000 kg allocation not lifted (30%)

Fair FIFO allocation plan for waitlist:
  Demo Farmer E (017***05) UREA: give 100 of 100 kg (short 0 kg, waiting 4 day(s))
  Demo Farmer F (017***06) UREA: give 150 of 5000 kg (short 4850 kg, waiting 2 day(s))
```

### Input formats

`allocations.csv` — one row per dealer + fertilizer:

```csv
dealer,fertilizer,allocated_kg,lifted_kg,opening_kg,damaged_kg,price_cap_per_kg,dealer_union
```

`sales.csv` — one row per sale slip:

```csv
sale_id,date,dealer,fertilizer,farmer,phone,union,land_bigha,kg,price_per_kg,slip_no
```

`waitlist.csv` (optional) — farmers waiting for stock:

```csv
farmer,phone,union,fertilizer,kg_needed,since,dealer
```

### Useful flags

```bash
# Bangla summary for the shop board
python -m fertilizer_allocation_guard audit \
  --allocations allocations.csv --sales sales.csv --lang bn

# JSON for an AI agent or dashboard; exit 2 on critical flags
python -m fertilizer_allocation_guard audit \
  --allocations allocations.csv --sales sales.csv \
  --format json --strict > report.json
```

Run the tests:

```bash
pip install pytest
python -m pytest -q   # 22 tests
```

## Agentic prompts & automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — system prompt for
  an AI agent that turns the JSON report into a plain-language action list
  without inventing prices or records.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — a
  daily dealer-audit routine: export CSVs, run the audit, gate on
  `--strict`, serve the waitlist in FIFO order.

## Honest limitations

- It audits the records you give it. Sales that were never written down
  cannot be detected — the duplicate-slip and negative-stock checks only
  catch inconsistencies *inside* the records.
- Price caps, per-bigha and per-farmer limits are yours to supply from the
  current official notice; the example numbers are fictional.
- It is an audit aid, not a legal finding. A flag means "check this", not
  proof of wrongdoing.
- Not published on PyPI; run it from the cloned repo as shown above.

## Roadmap

- Bag-count (50 kg) input mode alongside kg.
- Month-over-month allocation coverage trend per union.
- Printable Bangla waitlist board from the FIFO plan.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Sample data must be obviously
fictional; never commit real farmer or dealer records.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abu Samet Ibna Haque.
