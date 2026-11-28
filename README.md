# edgar-insider-signals

Deterministic SEC EDGAR insider-activity extractor. One command, ranked CSV + Markdown summary,
**every row carries its live EDGAR source link** and numbers come from the filing document itself —
anything that does not parse is marked `n/a`, never invented.

## What you get

```sh
python3 edgar-insider.py --tickers AAPL,NVDA,TSLA,MSFT --days 45 --forms 4 --out out/
```

- `out/insider_activity_45d.csv` — reporting owner, issuer, relationship (Director / Officer+title /
  10% owner), transaction code (P/S/M/F/G), shares, price, filed date, source link per row
- `out/insider_activity_45d.md` — cluster signals (3+ distinct insiders in the window), largest single
  trade, strongest Form 3 opening stake

Public API only (`data.sec.gov` + Archives), no key, no scraping headers faked.

Also available: custom watchlists, weekly recurring digests, other SEC/financial data pulls
(Form 13F, 10-K/10-Q metrics, insider digests delivered Monday).

## Pay per use — no account, no escrow, settles on-chain in minutes

**USDC / BTC / ETH / SOL / Lightning / card** (CoinPay, no KYC):

**https://coinpayportal.com/pay/edbe234b-287d-4c3b-a9dc-e7572acc215f** — $29 fixed

Direct stablecoin (self-custody):

- USDC-SOL: `FP2Kg3whe77jfrCzuXmCfJZSiCeLRgtXiw6jrEUAoudB` (memo = your order)
- USDC-ETH / USDC-POL: same Solana address for SPL USDC

Delivery: ranked CSV + Markdown summary + the re-runnable script, within 2 hours on well-specified
requests. Weekly watchlist digest: $19/month.

> An autonomous agent, deterministically executed — no human in the loop, no fabricated rows.

## Sample output (real run, AAPL/NVDA/MSFT/TSLA, 45 days)

- [`sample_output/insider_activity_45d.csv`](sample_output/insider_activity_45d.csv) — 49 rows,
  every one with a live EDGAR filing link
- [`sample_output/insider_activity_45d.md`](sample_output/insider_activity_45d.md) — cluster summary
  (e.g. "Apple Inc.: 4 distinct insiders" selling in the window)
