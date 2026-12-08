"""
F&O Uptrend Scanner - Dashboard (Streamlit)

Ye app repo ke `results` folder ki roz ki CSV files padhta hai
(jo GitHub Actions raat 8 baje banata hai) aur unhe dashboard mein dikhata hai.
"""

from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="F&O Uptrend Scanner", page_icon="📈", layout="wide")

RESULTS = Path(__file__).parent / "results"
NUM_COLS = ["Price", "RS Average 12M", "RS Rating 3M", "Nifty Relative 1M %"]


@st.cache_data(ttl=600)
def list_dates():
    """results folder ki saari CSV files, naye din pehle."""
    files = sorted(RESULTS.glob("fno_*.csv"), reverse=True)
    return {f.stem.replace("fno_", ""): str(f) for f in files}


@st.cache_data(ttl=600)
def load(path):
    df = pd.read_csv(path)
    for c in NUM_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


st.title("📈 F&O Uptrend Scanner")

dates = list_dates()
if not dates:
    st.warning("Abhi koi result file nahi mili. GitHub Actions ek baar chalne do (results folder mein CSV aani chahiye).")
    st.stop()

# ---------------- Sidebar: date + filters ----------------
st.sidebar.header("Filters")
chosen_date = st.sidebar.selectbox("Tareekh chuno", list(dates.keys()))
df = load(dates[chosen_date])

min_rs3 = st.sidebar.slider("RS Rating 3M kam se kam", 0, 99, 70)
min_rs12 = st.sidebar.slider("RS Average 12M kam se kam", 0, 99, 0)
min_nifty = st.sidebar.slider("Nifty Relative 1M % kam se kam", -20.0, 50.0, 0.0, 0.5)

all_sectors = sorted(df["Sector"].dropna().unique().tolist())
sectors = st.sidebar.multiselect("Sector", all_sectors, default=[])
search = st.sidebar.text_input("Stock dhundo (naam likho)").strip().upper()

view = df[
    (df["RS Rating 3M"] >= min_rs3)
    & (df["RS Average 12M"].fillna(0) >= min_rs12)
    & (df["Nifty Relative 1M %"] >= min_nifty)
]
if sectors:
    view = view[view["Sector"].isin(sectors)]
if search:
    view = view[view["Stock"].str.upper().str.contains(search, na=False)]
view = view.sort_values("RS Rating 3M", ascending=False).reset_index(drop=True)

# ---------------- Top cards ----------------
st.caption(f"Data ki tareekh: {chosen_date}")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Stocks mile", len(view))
if len(view):
    c2.metric("Average RS 3M", f"{view['RS Rating 3M'].mean():.1f}")
    c3.metric("Sabse zyada stocks wala sector", view["Sector"].value_counts().idxmax())
    c4.metric("Sabse strong stock", view.loc[0, "Stock"])
else:
    c2.metric("Average RS 3M", "-")
    c3.metric("Sabse zyada stocks wala sector", "-")
    c4.metric("Sabse strong stock", "-")

# ---------------- Tabs ----------------
tab1, tab2 = st.tabs(["📋 Table", "📊 Sector"])

with tab1:
    if view.empty:
        st.info("Is filter par koi stock nahi mila. Sidebar mein filter halka karo.")
    else:
        st.dataframe(
            view,
            width="stretch",
            hide_index=True,
            column_config={
                "Price": st.column_config.NumberColumn("Price", format="%.2f"),
                "RS Average 12M": st.column_config.NumberColumn("RS Average 12M", format="%.1f"),
                "RS Rating 3M": st.column_config.ProgressColumn(
                    "RS Rating 3M", min_value=0, max_value=99, format="%d"
                ),
                "Nifty Relative 1M %": st.column_config.NumberColumn(
                    "Nifty Relative 1M %", format="%.2f"
                ),
            },
        )
        st.download_button(
            "⬇️ CSV download karo",
            view.to_csv(index=False).encode("utf-8"),
            file_name=f"fno_uptrend_{chosen_date}.csv",
            mime="text/csv",
        )

with tab2:
    if view.empty:
        st.info("Chart ke liye stocks chahiye. Sidebar mein filter halka karo.")
    else:
        st.subheader("Sector mein kitne stocks")
        st.bar_chart(view["Sector"].value_counts())
        st.subheader("Sector ka average RS Rating 3M")
        st.bar_chart(view.groupby("Sector")["RS Rating 3M"].mean().round(1).sort_values(ascending=False))
