#!/usr/bin/env python3
"""Day Trader Desk data updater.

Reads free daily bars from Yahoo Finance's public chart endpoint (no key, no signup),
ranks US, Hong Kong (.HK) and Australian (.AX) stocks and writes desk-data.json. Load that file in the Day Trader
Desk page with the "Load data file" button.

    python3 desk_update.py                      # built-in list of liquid US stocks
    python3 desk_update.py --tickers TSLA NVDA AMD
    python3 desk_update.py --file mylist.txt    # one ticker per line
    python3 desk_update.py --extra tickers.txt  # built-in list plus your own tickers
    python3 desk_update.py --top 10 --out desk-data.json

Standard library only, Python 3.8 or newer. Free Yahoo data is unofficial, delayed and
can lag: use it to find names to look at, not to time an order. Not financial advice.
"""
import argparse, json, os, re, sys, time, urllib.request, urllib.error, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, timezone

UNIVERSE = """AAPL MSFT NVDA AMZN GOOGL META TSLA AVGO ORCL AMD NFLX CRM ADBE INTC CSCO QCOM TXN MU AMAT
PLTR UBER SHOP SNOW PANW CRWD FTNT NOW DDOG ZS NET DOCU S TEAM WDAY INTU
JPM BAC WFC C GS MS V MA PYPL SQ COIN HOOD SCHW AXP
UNH JNJ LLY PFE MRK ABBV TMO ISRG VRTX GILD MRNA
XOM CVX COP OXY SLB HAL
WMT COST TGT HD LOW NKE SBUX MCD DIS KO PEP
BA CAT DE GE LMT RTX F GM RIVN LCID
SOFI AFRM RBLX SNAP PINS ROKU ABNB DASH""".split()

HK_UNIVERSE = """0700.HK 9988.HK 3690.HK 1810.HK 9999.HK 1211.HK 0005.HK 0939.HK 1398.HK 2318.HK 0388.HK 0941.HK
0883.HK 1299.HK 2020.HK 0027.HK 0981.HK 1024.HK 9618.HK 9888.HK 2015.HK 9961.HK 0175.HK 2269.HK 6690.HK 0066.HK
0016.HK 0011.HK 0001.HK 0002.HK 0003.HK 0012.HK 0267.HK 0857.HK 0386.HK 0914.HK 1088.HK 2688.HK 1109.HK 1928.HK
0288.HK 0669.HK 0992.HK 1093.HK 2382.HK 3968.HK 9633.HK 9866.HK""".split()

AU_UNIVERSE = """BHP.AX CBA.AX CSL.AX NAB.AX WBC.AX ANZ.AX WES.AX MQG.AX FMG.AX TLS.AX WOW.AX GMG.AX RIO.AX TCL.AX ALL.AX
WDS.AX STO.AX COL.AX XRO.AX REA.AX QBE.AX SUN.AX IAG.AX NST.AX EVN.AX PLS.AX LYC.AX MIN.AX IGO.AX S32.AX ORG.AX
APA.AX BXB.AX SGP.AX GPT.AX ASX.AX COH.AX RMD.AX SHL.AX PME.AX WTC.AX NXT.AX CPU.AX TNE.AX ALQ.AX JBH.AX HVN.AX
QAN.AX FLT.AX TPG.AX AGL.AX ILU.AX""".split()

MARKETS = ("US", "HK", "AU")
CUR = {"US": "$", "HK": "HK$", "AU": "A$"}


def market_of(sym):
    return "HK" if sym.endswith(".HK") else "AU" if sym.endswith(".AX") else "US"


UA = "Mozilla/5.0 (compatible; DayTraderDesk/1.0)"


def fetch(sym, offline=None):
    if offline:
        with open(os.path.join(offline, "yahoo-%s.json" % sym)) as f:
            return json.load(f)
    url = "https://query2.finance.yahoo.com/v8/finance/chart/%s?range=3mo&interval=1d" % sym
    for host in ("query2", "query1"):
        req = urllib.request.Request(url.replace("query2", host), headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(3)
            continue
        except Exception:
            continue
    return None


TAGS = [("earnings", r"earnings|revenue|guidance|quarter|eps\b|outlook|results"),
        ("analyst", r"upgrade|downgrade|price target|initiates|analyst|rating"),
        ("deal", r"acqui|merger|buyout|takeover|deal\b|partnership|contract"),
        ("halt", r"halt|suspend|delist"),
        ("regulatory", r"sec\b|fda|lawsuit|probe|investigat|antitrust|fine\b|approval|recall"),
        ("macro", r"fed\b|inflation|tariff|rates?\b|jobs report|cpi\b|oil prices")]


def tag_of(title):
    for name, pat in TAGS:
        if re.search(pat, title, re.I):
            return name
    return "news"


def fetch_news(sym, hours, offline=None):
    """Free Yahoo Finance headline RSS for one ticker; returns items from the last `hours` hours, newest first."""
    try:
        if offline:
            p = os.path.join(offline, "news-%s.xml" % sym)
            if not os.path.exists(p):
                return []
            raw = open(p, "rb").read()
        else:
            url = "https://feeds.finance.yahoo.com/rss/2.0/headline?s=%s&region=US&lang=en-US" % urllib.parse.quote(sym)
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
        root = ET.fromstring(raw)
    except Exception:
        return []
    cut = datetime.now(timezone.utc) - timedelta(hours=hours)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        try:
            when = parsedate_to_datetime(it.findtext("pubDate"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if title and link.startswith("http") and when >= cut:
            out.append({"h": title[:200], "u": link, "t": when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "g": tag_of(title)})
    out.sort(key=lambda x: x["t"], reverse=True)
    return out[:6]


def bars(doc):
    """Return (name, rows) where rows are complete daily bars (close, high, low, volume)."""
    try:
        res = doc["chart"]["result"][0]
        q = res["indicators"]["quote"][0]
        meta = res.get("meta", {})
    except Exception:
        return None, []
    rows = []
    for c, h, l, v in zip(q.get("close", []), q.get("high", []), q.get("low", []), q.get("volume", [])):
        if None in (c, h, l, v):
            continue
        rows.append((float(c), float(h), float(l), float(v)))
    return meta.get("longName") or meta.get("shortName") or "", rows


def is_partial(doc):
    """True while the exchange is in its regular session, so the last daily bar is today's unfinished bar."""
    try:
        res = doc["chart"]["result"][0]
        reg = res["meta"]["currentTradingPeriod"]["regular"]
        return reg["start"] <= time.time() < reg["end"] and res["timestamp"][-1] >= reg["start"]
    except Exception:
        return False


def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0); losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def atr(rows, n=14):
    if len(rows) <= n:
        return None
    trs = []
    for i in range(1, len(rows)):
        c0 = rows[i - 1][0]
        _, h, l, _ = rows[i]
        trs.append(max(h - l, abs(h - c0), abs(l - c0)))
    return sum(trs[-n:]) / n


def analyse(sym, name, rows, partial=False):
    """partial=True: the last bar is today's unfinished session. Price and day move use it, but volume is
    judged on the last full session so a half-done day is not compared with full days."""
    if len(rows) < 32:
        return None
    closes = [r[0] for r in rows]
    vols = [r[3] for r in rows]
    last, prev = closes[-1], closes[-2]
    vref = vols[-2] if partial else vols[-1]
    base = vols[-22:-2] if partial else vols[-21:-1]
    if not base or sum(base) == 0:
        return None
    sma20 = sum(closes[-20:]) / 20
    hi20 = max(r[1] for r in rows[-21:-1])
    return {
        "t": sym, "n": name, "p": round(last, 2), "c": round((last / prev - 1) * 100, 2),
        "rv": round(vref / (sum(base) / len(base)), 2), "live": bool(partial), "atr": round(atr(rows) or 0, 2) or None,
        "rsi": round(rsi(closes) or 0, 1), "above20": last > sma20, "near_high": last >= hi20 * 0.99,
        "vol": int(vref),
    }


def build_rows(stats, top, mkt="US"):
    ok = [s for s in stats if s["rv"] >= 1.2 and 50 <= s["rsi"] <= 75 and s["above20"]]
    ok.sort(key=lambda s: s["rv"], reverse=True)
    out = []
    for s in ok[:top]:
        bits = ["Above its 20-day average", "RSI %.0f" % s["rsi"],
                "volume %.1fx its 20-day average%s" % (s["rv"], " (last full session, market open now)" if s.get("live") else "")]
        if s["near_high"]:
            bits.append("within 1% of its 20-day high")
        if s["atr"]:
            bits.append("ATR %.2f" % s["atr"])
        out.append({"t": s["t"], "n": s["n"], "m": mkt, "cur": CUR[mkt], "p": s["p"], "c": s["c"], "rv": s["rv"], "atr": s["atr"],
                    "tier": "vol" if s["rv"] >= 2 else "tech", "w": ", ".join(bits) + "."})
    return out


def main():
    ap = argparse.ArgumentParser(description="Write desk-data.json for Day Trader Desk")
    ap.add_argument("--tickers", nargs="+")
    ap.add_argument("--file")
    ap.add_argument("--extra", help="file of extra tickers (one per line) added to whatever list is used")
    ap.add_argument("--top", type=int, default=10, help="names kept per market (US, HK, AU)")
    ap.add_argument("--out", default="desk-data.json")
    ap.add_argument("--news-hours", type=int, default=24, help="keep headlines from this many hours back (the page shows the last 12 by default)")
    ap.add_argument("--offline", help="folder of saved yahoo-<TICKER>.json files (for testing)")
    a = ap.parse_args()
    if a.tickers:
        syms = [s.upper() for s in a.tickers]
    elif a.file:
        syms = [l.split()[0].upper() for l in open(a.file) if l.strip() and not l.startswith("#")]
    else:
        syms = UNIVERSE + HK_UNIVERSE + AU_UNIVERSE
    if a.extra and os.path.exists(a.extra):
        syms += [l.split()[0].upper() for l in open(a.extra) if l.strip() and not l.lstrip().startswith("#")]
    syms = list(dict.fromkeys(syms))
    stats, failed = [], []
    for i, sym in enumerate(syms, 1):
        try:
            doc = fetch(sym, a.offline)
        except Exception:
            doc = None
        name, rows = bars(doc) if doc else (None, [])
        s = analyse(sym, name or "", rows, is_partial(doc) if doc else False) if rows else None
        (stats.append(s) if s else failed.append(sym))
        print("\r%d/%d %s   " % (i, len(syms), sym), end="", file=sys.stderr)
        if not a.offline:
            time.sleep(0.4)
    print(file=sys.stderr)
    if not stats:
        print("No data came back. Check your internet connection; Yahoo Finance may also be rate limiting. Try again in a few minutes.", file=sys.stderr)
        return 1
    rows, mk = [], {}
    for m in MARKETS:
        sub = [x for x in stats if market_of(x["t"]) == m]
        got = build_rows(sub, a.top, m)
        rows += got
        mk[m] = {"universe": len(sub), "passed": len(got)}
    news = {}
    for r in rows:
        items = fetch_news(r["t"], a.news_hours, a.offline)
        if items:
            news[r["t"]] = items
        if not a.offline:
            time.sleep(0.3)
    now = datetime.now(timezone.utc)
    quotes = {x["t"]: {"p": x["p"], "c": x["c"], "rv": x["rv"], "atr": x["atr"]} for x in stats}
    doc = {"asof": now.strftime("%Y-%m-%d %H:%M UTC"), "asof_iso": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": "Yahoo Finance daily bars (free, unofficial, delayed)",
           "universe": len(stats), "screen": "Close above 20-day average, RSI 50 to 75, volume at least 1.2x its 20-day average, ranked by relative volume",
           "markets": mk, "news": news, "rows": rows, "quotes": quotes}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(doc, f, indent=1)
    print("Screened %d stocks (%d failed). Wrote %d names to %s" % (len(stats), len(failed), len(rows), a.out))
    for r in rows:
        print("  %-5s %9.2f %+6.2f%%  vol %.1fx" % (r["t"], r["p"], r["c"], r["rv"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
