"""
F&O Uptrend Scanner (NSE data)

Columns: Stock, Price, RS Average 12M, RS Rating 3M, Nifty Relative 1M %, Sector
Chalane ka tareeka (terminal mein):
    python3 fno_uptrend_scanner.py
Result: fno_uptrend_scanner.csv file + screen par table
"""

import io
import os
import zipfile
from datetime import datetime, timedelta

import pandas as pd
import requests

# ---------- Settings (yahan se badal sakte ho) ----------
MIN_RS_3M = 70          # RS Rating 3M kam se kam kitna chahiye
NEED_NIFTY_POSITIVE = True   # Nifty se behtar chalne wale hi dikhao
HISTORY_POINTS = 15     # 15 alag-alag tareekhon ka data (12 RS ke liye + 3 mahine peeche)
CACHE_DIR = "nse_cache"  # download ki hui files yahan save hongi (dobara download nahi hoti)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept": "*/*",
}
os.makedirs(CACHE_DIR, exist_ok=True)


def download(url, cache_name):
    """URL se file laao. Pehle se saved ho to wahi use karo. Na mile to None."""
    path = os.path.join(CACHE_DIR, cache_name)
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
    except requests.RequestException:
        return None
    if r.status_code != 200 or len(r.content) < 200:
        return None
    with open(path, "wb") as f:
        f.write(r.content)
    return r.content


def get_bhavcopy(day):
    """Ek din ka NSE equity bhavcopy. Holiday ho to None."""
    ds = day.strftime("%Y%m%d")
    url = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{ds}_F_0000.csv.zip"
    data = download(url, f"cm_{ds}.zip")
    if data is None:
        return None
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        df = pd.read_csv(z.open(z.namelist()[0]))
    df = df[df["SctySrs"] == "EQ"]
    return df.set_index("TckrSymb")["clspric"]


def get_nifty_close(day):
    ds = day.strftime("%d%m%Y")
    url = f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{ds}.csv"
    data = download(url, f"idx_{ds}.csv")
    if data is None:
        return None
    df = pd.read_csv(io.BytesIO(data))
    row = df[df["Index Name"].str.strip().str.lower() == "nifty 50"]
    return float(row["Closing Index Value"].iloc[0])


def nearest_trading_day(target):
    """Target tareekh holiday/weekend ho to pichle chalu din par jao."""
    for back in range(0, 8):
        day = target - timedelta(days=back)
        if day.weekday() >= 5:
            continue
        prices = get_bhavcopy(day)
        if prices is not None:
            return day, prices
    raise RuntimeError(f"{target.date()} ke aas-paas ka data nahi mila (internet/NSE check karo)")


def get_fno_symbols():
    data = download("https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv", "fo_mktlots.csv")
    if data is None:
        raise RuntimeError("F&O list download nahi hui")
    df = pd.read_csv(io.BytesIO(data))
    df.columns = [c.strip() for c in df.columns]
    syms = df["SYMBOL"].astype(str).str.strip()
    # pehle kuch rows indices (NIFTY, BANKNIFTY) ki hoti hain, unhe hata do
    skip = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50", "SYMBOL"}
    return [s for s in syms if s and s not in skip and s != "nan"]


def get_sectors():
    data = download("https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv", "nifty500.csv")
    if data is None:
        return {}
    df = pd.read_csv(io.BytesIO(data))
    return dict(zip(df["Symbol"].str.strip(), df["Industry"].str.strip()))


def main():
    print("F&O stocks ki list la raha hoon...")
    fno = get_fno_symbols()
    print(f"{len(fno)} F&O stocks mile")

    print("Price data download ho raha hai (pehli baar 1-2 minute lagenge)...")
    today = datetime.now()
    points = []   # points[0] = aaj, points[1] = 1 mahina pehle, ...
    for k in range(HISTORY_POINTS):
        target = today - pd.DateOffset(months=k)
        day, prices = nearest_trading_day(target.to_pydatetime())
        points.append((day, prices.reindex(fno)))
        print(f"  {k:>2} mahine pehle -> {day.date()}")

    closes = pd.DataFrame({k: p[1] for k, p in enumerate(points)})  # rows = stocks, columns = k

    # RS Rating har mahine ke liye: 3 mahine ke return ka percentile rank (1-99)
    ratings = {}
    for k in range(HISTORY_POINTS - 3):
        ret3m = closes[k] / closes[k + 3] - 1
        ratings[k] = (ret3m.rank(pct=True) * 98 + 1).round()
    ratings = pd.DataFrame(ratings)

    rs_3m = ratings[0]
    rs_avg_12m = ratings[list(range(12))].mean(axis=1).round(1)

    # Nifty relative 1 mahina
    n0 = get_nifty_close(points[0][0])
    n1 = get_nifty_close(points[1][0])
    if n0 and n1:
        nifty_ret = (n0 / n1 - 1) * 100
    else:
        nifty_ret = float("nan")
        print("Nifty ka data nahi mila, Nifty Relative blank rahega")
    stock_ret_1m = (closes[0] / closes[1] - 1) * 100
    nifty_rel = (stock_ret_1m - nifty_ret).round(2)

    sectors = get_sectors()
    out = pd.DataFrame({
        "Stock": closes.index,
        "Price": closes[0].round(2).values,
        "RS Average 12M": rs_avg_12m.values,
        "RS Rating 3M": rs_3m.values,
        "Nifty Relative 1M %": nifty_rel.values,
        "Sector": [sectors.get(s, "NA") for s in closes.index],
    })

    out = out.dropna(subset=["Price", "RS Rating 3M"])
    out = out[out["RS Rating 3M"] >= MIN_RS_3M]
    if NEED_NIFTY_POSITIVE:
        out = out[out["Nifty Relative 1M %"] > 0]
    out = out.sort_values("RS Rating 3M", ascending=False).reset_index(drop=True)

    out.to_csv("fno_uptrend_scanner.csv", index=False)
    print(f"\nData ki tareekh: {points[0][0].date()}")
    print(out.to_string())
    print("\nSaved: fno_uptrend_scanner.csv")


if __name__ == "__main__":
    main()
