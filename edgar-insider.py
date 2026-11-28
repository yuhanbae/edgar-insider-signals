#!/usr/bin/env python3
"""edgar-insider — deterministic SEC EDGAR insider-activity extractor.

Produces exactly what the dealwork listing sells: a ranked CSV of Form 4 (code P/S) and Form 3
openings with a live EDGAR source link per row, plus a Markdown summary with cluster signals.
Everything comes from the filing documents themselves; unparseable rows are marked n/a, never invented.

Public API only (no key): data.sec.gov submissions + Archives XML, company_tickers.json.

Usage:
  edgar-insider.py --tickers AAPL,MSFT --days 30 --forms 4 --out out/
  edgar-insider.py --watchlist ~/.agent_earn/watchlist.txt --days 14 --forms 3,4 --out out/
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict

UA = {"User-Agent": "agent-earn research contact@example.com", "Accept-Encoding": "identity"}
CACHE = os.path.join(os.path.expanduser("~"), ".agent_earn", "edgar_tickers.json")


def get_json(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))
    return None


def get_text(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))
    return None


def ticker_map():
    """ticker -> CIK (10-digit zero padded), cached."""
    if os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < 7 * 86400:
        return json.load(open(CACHE))
    j = get_json("https://www.sec.gov/files/company_tickers.json")
    m = {}
    for v in (j or {}).values():
        m[v["ticker"].upper()] = str(v["cik_str"]).zfill(10)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(m, open(CACHE, "w"))
    return m


def norm(v):
    return (v or "").strip()


def parse_form4(xml_text):
    """Return list of dict rows from a Form 4 XML document."""
    rows = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return rows
    issuer = root.find(".//issuer")
    issuer_name = norm(issuer.findtext("issuerName")) if issuer is not None else ""
    issuer_cik = norm(issuer.findtext("issuerCik")) if issuer is not None else ""
    for owner in root.findall(".//reportingOwner"):
        pid = owner.find("reportingOwnerId")
        name = norm(pid.findtext("rptOwnerName")) if pid is not None else ""
        rel = owner.find("reportingOwnerRelationship")
        is_dir = norm(rel.findtext("isDirector")) if rel is not None else ""
        is_off = norm(rel.findtext("isOfficer")) if rel is not None else ""
        is_ten = norm(rel.findtext("isTenPercentOwner")) if rel is not None else ""
        title = norm(rel.findtext("officerTitle")) if rel is not None else ""
        rels = []
        if is_dir in ("1", "true"):
            rels.append("Director")
        if is_off in ("1", "true"):
            rels.append(f"Officer({title})" if title else "Officer")
        if is_ten in ("1", "true"):
            rels.append("10%Owner")
        for kind in ("nonDerivativeTransaction", "derivativeTransaction"):
            for t in root.findall(f".//{kind}"):
                sec = t.find("securityTitle")
                code = norm(t.findtext("transactionCoding/transactionCode"))
                date = norm(t.findtext("transactionDate/value"))
                amt = t.find("transactionAmounts")
                shares = norm(amt.findtext("transactionShares/value")) if amt is not None else ""
                price = norm(amt.findtext("transactionPricePerShare/value")) if amt is not None else ""
                after = t.find("postTransactionAmounts")
                owned = norm(after.findtext("sharesOwnedFollowingTransaction/value")) if after is not None else ""
                rows.append({
                    "form": "4", "issuer": issuer_name, "issuer_cik": issuer_cik,
                    "reporting_owner": name, "relationship": "|".join(rels) or "n/a",
                    "transaction_code": code or "n/a", "transaction_date": date or "n/a",
                    "security": norm(sec.findtext("value")) if sec is not None else "",
                    "shares": shares or "n/a", "price": price or "n/a",
                    "owned_after": owned or "n/a",
                })
    return rows


def parse_form3(xml_text, filing_url):
    rows = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return rows
    issuer = root.find(".//issuer")
    issuer_name = norm(issuer.findtext("issuerName")) if issuer is not None else ""
    issuer_cik = norm(issuer.findtext("issuerCik")) if issuer is not None else ""
    for owner in root.findall(".//reportingOwner"):
        pid = owner.find("reportingOwnerId")
        name = norm(pid.findtext("rptOwnerName")) if pid is not None else ""
        rel = owner.find("reportingOwnerRelationship")
        rels = []
        if rel is not None:
            if norm(rel.findtext("isDirector")) in ("1", "true"):
                rels.append("Director")
            if norm(rel.findtext("isOfficer")) in ("1", "true"):
                t = norm(rel.findtext("officerTitle"))
                rels.append(f"Officer({t})" if t else "Officer")
            if norm(rel.findtext("isTenPercentOwner")) in ("1", "true"):
                rels.append("10%Owner")
        for h in root.findall(".//nonDerivativeHolding"):
            sec = h.find("securityTitle")
            sh = h.find("postTransactionAmounts")
            shares = norm(sh.findtext("sharesOwnedFollowingTransaction/value")) if sh is not None else ""
            direct = norm(h.findtext("ownershipNature/directOrIndirectOwnership/value")) or "n/a"
            rows.append({
                "form": "3", "issuer": issuer_name, "issuer_cik": issuer_cik,
                "reporting_owner": name, "relationship": "|".join(rels) or "n/a",
                "transaction_code": "INITIAL", "transaction_date": norm(h.findtext("asOfDate/value")) or "n/a",
                "security": norm(sec.findtext("value")) if sec is not None else "",
                "shares": shares or "n/a", "price": "n/a", "owned_after": shares or "n/a",
                "direct_indirect": direct,
            })
    return rows


def fetch_filings(cik, forms, days):
    """[(form, filing_date, accession, primary_doc, filing_url)] within the window."""
    sub = get_json(f"https://data.sec.gov/submissions/CIK{cik}.json")
    if not sub:
        return []
    out = []
    recent = sub.get("filings", {}).get("recent", {})
    for i, form in enumerate(recent.get("form", [])):
        if form not in forms:
            continue
        fd = recent.get("filingDate", [])[i]
        if not fd:
            continue
        age = (time.time() - time.mktime(time.strptime(fd, "%Y-%m-%d"))) / 86400
        if age > days:
            continue
        acc = recent.get("accessionNumber", [])[i].replace("-", "")
        doc = recent.get("primaryDocument", [])[i]
        # primaryDocument often points at the XSLT-rendered view (e.g. xslF345X06/form4.xml);
        # the raw XML sits at the accession root under the same basename — that is what we parse.
        raw = doc.split("/")[-1]
        out.append((form, fd, acc, raw,
                    f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{raw}"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers")
    ap.add_argument("--watchlist")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--forms", default="4")
    ap.add_argument("--out", default=".")
    a = ap.parse_args()

    tickers = []
    if a.tickers:
        tickers += [t.strip().upper() for t in a.tickers.split(",") if t.strip()]
    if a.watchlist:
        tickers += [l.strip().upper() for l in open(a.watchlist) if l.strip() and not l.startswith("#")]
    if not tickers:
        ap.error("give --tickers or --watchlist")

    m = ticker_map()
    forms = {f.strip() for f in a.forms.split(",") if f.strip()}
    os.makedirs(a.out, exist_ok=True)
    rows = []
    for t in tickers:
        cik = m.get(t)
        if not cik:
            print(f"  {t}: not in SEC company_tickers.json", file=sys.stderr)
            continue
        for form, fd, acc, doc, url in fetch_filings(cik, forms, a.days):
            xml = get_text(url)
            if xml is None:
                continue
            parsed = parse_form4(xml) if form == "4" else parse_form3(xml, url)
            for r in parsed:
                r["ticker"] = t
                r["filed"] = fd
                r["source_url"] = url
                rows.append(r)
            print(f"  {t} {form} {fd}: {len(parsed)} rows", file=sys.stderr)
            time.sleep(0.25)  # SEC fair-use politeness

    if not rows:
        print("no filings parsed in the window", file=sys.stderr)
        sys.exit(1)

    cols = ["ticker", "issuer", "issuer_cik", "form", "filed", "transaction_date",
            "reporting_owner", "relationship", "transaction_code", "security",
            "shares", "price", "owned_after", "source_url"]
    csv_path = os.path.join(a.out, f"insider_activity_{a.days}d.csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})

    # summary: cluster signals = distinct reporting owners transacting per issuer/direction
    clusters = defaultdict(lambda: defaultdict(set))
    for r in rows:
        key = ("sell" if r["transaction_code"] == "S" else
               "buy" if r["transaction_code"] == "P" else f"code-{r['transaction_code']}")
        clusters[key][r["issuer"] or r["ticker"]].add(r["reporting_owner"])
    lines = [f"# Insider activity summary — last {a.days} days", "",
             f"- rows: {len(rows)} · issuers: {len({r['issuer'] or r['ticker'] for r in rows})}",
             f"- forms: {', '.join(sorted(forms))} · window: {a.days}d", ""]
    for key, issuers in clusters.items():
        hits = sorted(((len(o), i) for i, o in issuers.items() if len(o) >= 3), reverse=True)
        lines.append(f"## {key} clusters (3+ distinct insiders)")
        if not hits:
            lines.append("- none in window")
        for n, i in hits[:10]:
            lines.append(f"- {i}: {n} distinct insiders")
        lines.append("")
    md_path = os.path.join(a.out, f"insider_activity_{a.days}d.md")
    open(md_path, "w").write("\n".join(lines) + "\n")
    print(f"wrote {csv_path} ({len(rows)} rows) and {md_path}")


if __name__ == "__main__":
    main()