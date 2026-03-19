import os
import glob
import pandas as pd
import numpy as np


# CONFIG

DATA_FOLDER = os.path.dirname(os.path.abspath(__file__))

PRICE_PATTERNS = [
    "prices_round_*.csv",
    "prices_round_*",
]

TRADE_PATTERNS = [
    "trades_round_*.csv",
    "trades_round_*",
]

SEPARATOR = "\n" + "=" * 100 + "\n"
SUBSEPARATOR = "\n" + "-" * 100 + "\n"





# UTILS

def safe_read_csv(path: str) -> pd.DataFrame:
    """
    Tries to read the CSV file robustly.
    """
    try:
        return pd.read_csv(path, sep=";")
    except Exception:
        pass

    try:
        return pd.read_csv(path)
    except Exception:
        pass

    try:
        return pd.read_csv(path, sep=None, engine="python")
    except Exception as e:
        raise RuntimeError(f"Could not read {path}: {e}")


def find_files(folder: str, patterns: list[str]) -> list[str]:
    files = []
    for pattern in patterns:
        files.extend(glob.glob(os.path.join(folder, pattern)))
    files = [f for f in files if os.path.isfile(f)]
    return sorted(list(set(files)))


def to_numeric_if_possible(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="ignore")
    return df


def print_title(title: str):
    print(SEPARATOR)
    print(title)
    print(SEPARATOR)


def print_subtitle(title: str):
    print(SUBSEPARATOR)
    print(title)
    print(SUBSEPARATOR)


def format_num(x):
    if pd.isna(x):
        return "NaN"
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    if isinstance(x, (float, np.floating)):
        if abs(x) >= 1000:
            return f"{x:,.4f}"
        return f"{x:.6f}"
    return str(x)


def describe_series(s: pd.Series, name: str):
    s = pd.to_numeric(s, errors="coerce").dropna()
    print(f"[{name}]")
    if s.empty:
        print("  Empty series.")
        return

    print(f"  count           : {len(s)}")
    print(f"  min             : {format_num(s.min())}")
    print(f"  max             : {format_num(s.max())}")
    print(f"  mean            : {format_num(s.mean())}")
    print(f"  median          : {format_num(s.median())}")
    print(f"  std             : {format_num(s.std())}")
    print(f"  q25             : {format_num(s.quantile(0.25))}")
    print(f"  q75             : {format_num(s.quantile(0.75))}")
    print(f"  unique values   : {s.nunique()}")


def print_top_value_counts(s: pd.Series, name: str, top_n: int = 10):
    print(f"[TOP {top_n} value counts for {name}]")
    if s.empty:
        print("  Empty series.")
        return
    vc = s.value_counts(dropna=False).head(top_n)
    for idx, val in vc.items():
        print(f"  {idx}: {val}")


def detect_constant_fair_value(mid_prices: pd.Series, tolerance_ratio: float = 0.001):
    """
    Simple heuristic:
    if std / mean is very small, we treat the product
    as having a very stable fair value.
    """
    s = pd.to_numeric(mid_prices, errors="coerce").dropna()
    if s.empty:
        return False, None

    mean_val = s.mean()
    std_val = s.std()

    if mean_val == 0 or pd.isna(std_val):
        return False, mean_val

    stable = (std_val / abs(mean_val)) < tolerance_ratio
    return stable, mean_val





# PRICE ANALYSIS

def enrich_prices_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    numeric_cols = [
        "day", "timestamp",
        "bid_price_1", "bid_volume_1",
        "bid_price_2", "bid_volume_2",
        "bid_price_3", "bid_volume_3",
        "ask_price_1", "ask_volume_1",
        "ask_price_2", "ask_volume_2",
        "ask_price_3", "ask_volume_3",
        "mid_price", "profit_and_loss"
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Best-level spread
    if "ask_price_1" in df.columns and "bid_price_1" in df.columns:
        df["spread_1"] = df["ask_price_1"] - df["bid_price_1"]

    # Top-3 visible bid/ask volume
    bid_vol_cols = [c for c in ["bid_volume_1", "bid_volume_2", "bid_volume_3"] if c in df.columns]
    ask_vol_cols = [c for c in ["ask_volume_1", "ask_volume_2", "ask_volume_3"] if c in df.columns]

    if bid_vol_cols:
        df["total_bid_volume_top3"] = df[bid_vol_cols].fillna(0).sum(axis=1)
    if ask_vol_cols:
        df["total_ask_volume_top3"] = df[ask_vol_cols].fillna(0).sum(axis=1)

    # Book imbalance
    if "total_bid_volume_top3" in df.columns and "total_ask_volume_top3" in df.columns:
        denom = df["total_bid_volume_top3"] + df["total_ask_volume_top3"]
        df["book_imbalance"] = np.where(
            denom != 0,
            (df["total_bid_volume_top3"] - df["total_ask_volume_top3"]) / denom,
            np.nan
        )

    # Mid-price changes
    if "mid_price" in df.columns and "product" in df.columns and "day" in df.columns:
        df = df.sort_values(["product", "day", "timestamp"]).reset_index(drop=True)
        df["mid_price_change"] = df.groupby(["product", "day"])["mid_price"].diff()
        df["abs_mid_price_change"] = df["mid_price_change"].abs()

    return df


def analyze_prices_file(df: pd.DataFrame, file_name: str):
    print_title(f"PRICE FILE ANALYSIS: {file_name}")

    print("Shape:", df.shape)
    print("Columns:", list(df.columns))
    print("\nFirst 10 rows:")
    print(df.head(10).to_string(index=False))

    print_subtitle("GENERAL INFO")
    print(df.info())

    print_subtitle("MISSING VALUES")
    print(df.isnull().sum().to_string())

    if "product" in df.columns:
        print_subtitle("PRODUCTS")
        print(df["product"].value_counts().to_string())

    if "day" in df.columns:
        print_subtitle("DAYS")
        print(df["day"].value_counts().sort_index().to_string())

    if "timestamp" in df.columns:
        print_subtitle("TIMESTAMPS")
        print(f"minimum timestamp: {df['timestamp'].min()}")
        print(f"maximum timestamp: {df['timestamp'].max()}")
        print(f"number of unique timestamps: {df['timestamp'].nunique()}")

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    if numeric_cols:
        print_subtitle("GLOBAL NUMERIC DESCRIPTIVES")
        print(df[numeric_cols].describe().to_string())

    if "product" not in df.columns:
        return

    for product, pdf in df.groupby("product"):
        print_title(f"PRODUCT ANALYSIS: {product}")

        print(f"Number of rows: {len(pdf)}")
        if "day" in pdf.columns:
            print("Days present:", sorted(pdf["day"].dropna().unique().tolist()))

        if "mid_price" in pdf.columns:
            describe_series(pdf["mid_price"], "mid_price")
            print_top_value_counts(pdf["mid_price"], "mid_price", top_n=10)

        if "spread_1" in pdf.columns:
            describe_series(pdf["spread_1"], "spread_1")
            print_top_value_counts(pdf["spread_1"], "spread_1", top_n=10)

        if "bid_price_1" in pdf.columns:
            describe_series(pdf["bid_price_1"], "bid_price_1")
        if "ask_price_1" in pdf.columns:
            describe_series(pdf["ask_price_1"], "ask_price_1")

        if "total_bid_volume_top3" in pdf.columns:
            describe_series(pdf["total_bid_volume_top3"], "total_bid_volume_top3")
        if "total_ask_volume_top3" in pdf.columns:
            describe_series(pdf["total_ask_volume_top3"], "total_ask_volume_top3")
        if "book_imbalance" in pdf.columns:
            describe_series(pdf["book_imbalance"], "book_imbalance")

        if "mid_price" in pdf.columns:
            stable, fair_value = detect_constant_fair_value(pdf["mid_price"])
            print_subtitle("FAIR VALUE HEURISTIC")
            print(f"Does fair value look stable?: {stable}")
            print(f"Approximate fair value      : {format_num(fair_value)}")

        if "mid_price_change" in pdf.columns:
            mpc = pdf["mid_price_change"].dropna()
            print_subtitle("MID-PRICE CHANGES")
            if not mpc.empty:
                print(f"Number of observed changes            : {len(mpc)}")
                print(f"Non-zero changes                      : {(mpc != 0).sum()}")
                print(f"% timestamps with mid-price change    : {100 * (mpc != 0).mean():.2f}%")
                print(f"Average change                        : {mpc.mean():.6f}")
                print(f"Average absolute change               : {mpc.abs().mean():.6f}")
                print(f"Maximum positive jump                 : {mpc.max():.6f}")
                print(f"Maximum negative jump                 : {mpc.min():.6f}")
                print_top_value_counts(mpc, "mid_price_change", top_n=15)
            else:
                print("Not enough data for mid-price changes.")

        if "day" in pdf.columns:
            for day, day_df in pdf.groupby("day"):
                print_subtitle(f"PRODUCT {product} | DAY {day}")

                if "timestamp" in day_df.columns:
                    print(f"unique timestamps: {day_df['timestamp'].nunique()}")
                    print(f"min timestamp    : {day_df['timestamp'].min()}")
                    print(f"max timestamp    : {day_df['timestamp'].max()}")

                if "mid_price" in day_df.columns:
                    describe_series(day_df["mid_price"], f"{product} day {day} mid_price")

                if "spread_1" in day_df.columns:
                    describe_series(day_df["spread_1"], f"{product} day {day} spread_1")

                if "mid_price_change" in day_df.columns:
                    day_changes = day_df["mid_price_change"].dropna()
                    if not day_changes.empty:
                        print(f"% of non-zero mid-price changes: {100 * (day_changes != 0).mean():.2f}%")
                        print(f"average abs(change)          : {day_changes.abs().mean():.6f}")

        print_subtitle(f"MOST FREQUENT LEVELS - {product}")
        for col in [
            "bid_price_1", "bid_price_2", "bid_price_3",
            "ask_price_1", "ask_price_2", "ask_price_3"
        ]:
            if col in pdf.columns:
                print_top_value_counts(pdf[col].dropna(), f"{product}::{col}", top_n=10)

        print_subtitle(f"PRELIMINARY AUTOMATIC CONCLUSIONS - {product}")

        if "mid_price" in pdf.columns and not pdf["mid_price"].dropna().empty:
            mean_mid = pdf["mid_price"].mean()
            std_mid = pdf["mid_price"].std()
            if pd.notna(std_mid) and mean_mid != 0:
                ratio = std_mid / abs(mean_mid)
                print(f"- mid-price coefficient of variation: {ratio:.8f}")
                if ratio < 0.0005:
                    print("- The product looks VERY stable. This suggests a fair-value / market-making / mean-reversion style strategy.")
                elif ratio < 0.002:
                    print("- The product looks relatively stable. A fair-value strategy with inventory control may work well.")
                else:
                    print("- The product looks more mobile. It may require a more adaptive strategy.")

        if "spread_1" in pdf.columns and not pdf["spread_1"].dropna().empty:
            mean_spread = pdf["spread_1"].mean()
            print(f"- average top-of-book spread: {mean_spread:.6f}")
            if mean_spread <= 2:
                print("- Small spread: less edge per trade, accuracy matters a lot.")
            elif mean_spread <= 10:
                print("- Medium spread: reasonable room for market making.")
            else:
                print("- Wide spread: potentially attractive for market making if inventory risk is controlled.")

        if "book_imbalance" in pdf.columns and not pdf["book_imbalance"].dropna().empty:
            imbalance_mean = pdf["book_imbalance"].mean()
            print(f"- average book imbalance: {imbalance_mean:.6f}")
            if abs(imbalance_mean) < 0.05:
                print("- The book looks fairly balanced on average.")
            elif imbalance_mean > 0:
                print("- Slightly more visible buying pressure on average.")
            else:
                print("- Slightly more visible selling pressure on average.")





# TRADE ANALYSIS

def enrich_trades_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    numeric_cols = ["timestamp", "price", "quantity"]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    if "price" in df.columns and "quantity" in df.columns:
        df["notional"] = df["price"] * df["quantity"]

    return df


def analyze_trades_file(df: pd.DataFrame, file_name: str):
    print_title(f"TRADE FILE ANALYSIS: {file_name}")

    print("Shape:", df.shape)
    print("Columns:", list(df.columns))
    print("\nFirst 10 rows:")
    print(df.head(10).to_string(index=False))

    print_subtitle("GENERAL INFO")
    print(df.info())

    print_subtitle("MISSING VALUES")
    print(df.isnull().sum().to_string())

    if "symbol" in df.columns:
        print_subtitle("SYMBOLS / PRODUCTS")
        print(df["symbol"].value_counts().to_string())

    if "currency" in df.columns:
        print_subtitle("CURRENCIES")
        print(df["currency"].value_counts(dropna=False).to_string())

    if "timestamp" in df.columns:
        print_subtitle("TIMESTAMPS")
        print(f"minimum timestamp: {df['timestamp'].min()}")
        print(f"maximum timestamp: {df['timestamp'].max()}")
        print(f"number of unique timestamps: {df['timestamp'].nunique()}")

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    if numeric_cols:
        print_subtitle("GLOBAL NUMERIC DESCRIPTIVES")
        print(df[numeric_cols].describe().to_string())

    if "symbol" not in df.columns:
        return

    for symbol, sdf in df.groupby("symbol"):
        print_title(f"SYMBOL ANALYSIS: {symbol}")

        print(f"Number of trades: {len(sdf)}")

        if "price" in sdf.columns:
            describe_series(sdf["price"], f"{symbol} trade price")
            print_top_value_counts(sdf["price"], f"{symbol} trade price", top_n=15)

        if "quantity" in sdf.columns:
            describe_series(sdf["quantity"], f"{symbol} trade quantity")
            print_top_value_counts(sdf["quantity"], f"{symbol} trade quantity", top_n=15)

        if "notional" in sdf.columns:
            describe_series(sdf["notional"], f"{symbol} trade notional")

        if "buyer" in sdf.columns:
            print_subtitle(f"MOST ACTIVE BUYERS - {symbol}")
            print(sdf["buyer"].value_counts(dropna=False).head(15).to_string())

        if "seller" in sdf.columns:
            print_subtitle(f"MOST ACTIVE SELLERS - {symbol}")
            print(sdf["seller"].value_counts(dropna=False).head(15).to_string())

        if "timestamp" in sdf.columns:
            counts = sdf["timestamp"].value_counts().sort_index()
            print_subtitle(f"TEMPORAL ACTIVITY - {symbol}")
            print(f"Number of timestamps with at least one trade: {counts.shape[0]}")
            print(f"Average trades per active timestamp         : {counts.mean():.4f}")
            print(f"Maximum trades in a single timestamp        : {counts.max()}")
            print("Most active timestamps:")
            print(counts.sort_values(ascending=False).head(10).to_string())

        print_subtitle(f"PRELIMINARY CONCLUSIONS - {symbol}")
        if "price" in sdf.columns and not sdf["price"].dropna().empty:
            std_price = sdf["price"].std()
            mean_price = sdf["price"].mean()
            ratio = std_price / abs(mean_price) if mean_price != 0 else np.nan
            print(f"- trade-price coefficient of variation: {ratio:.8f}")
            if pd.notna(ratio):
                if ratio < 0.0005:
                    print("- Trades are concentrated around a very narrow price range.")
                elif ratio < 0.002:
                    print("- Trades show some stability.")
                else:
                    print("- Trades show noticeable variation, which may create tactical opportunities.")

        if "quantity" in sdf.columns and not sdf["quantity"].dropna().empty:
            mean_q = sdf["quantity"].mean()
            print(f"- average quantity per trade: {mean_q:.4f}")
            if mean_q <= 2:
                print("- Small average trade size.")
            elif mean_q <= 8:
                print("- Medium average trade size.")
            else:
                print("- Large average trade size.")





# CROSS ANALYSIS PRICES + TRADES

def infer_day_from_filename(file_name: str):
    """
    Tries to extract the day from filenames such as:
    prices_round_0_day_-2.csv
    trades_round_0_day_-1.csv
    """
    base = os.path.basename(file_name)
    if "_day_" in base:
        part = base.split("_day_")[-1]
        part = part.replace(".csv", "").replace(".txt", "").strip()
        try:
            return int(part)
        except Exception:
            return part
    return None


def cross_analyze(prices_dfs, trades_dfs):
    print_title("CROSS ANALYSIS BETWEEN PRICES AND TRADES")

    if not prices_dfs or not trades_dfs:
        print("Not enough files of both types to perform cross analysis.")
        return

    all_prices = []
    for fname, df in prices_dfs:
        temp = df.copy()
        temp["source_file"] = os.path.basename(fname)
        if "day" not in temp.columns:
            temp["day"] = infer_day_from_filename(fname)
        all_prices.append(temp)

    all_trades = []
    for fname, df in trades_dfs:
        temp = df.copy()
        temp["source_file"] = os.path.basename(fname)
        if "day" not in temp.columns:
            temp["day"] = infer_day_from_filename(fname)
        all_trades.append(temp)

    prices = pd.concat(all_prices, ignore_index=True)
    trades = pd.concat(all_trades, ignore_index=True)

    if "symbol" in trades.columns and "product" not in trades.columns:
        trades = trades.rename(columns={"symbol": "product"})

    needed_price_cols = ["day", "timestamp", "product", "mid_price", "bid_price_1", "ask_price_1", "spread_1"]
    needed_trade_cols = ["day", "timestamp", "product", "price", "quantity"]

    missing_price = [c for c in ["timestamp", "product"] if c not in prices.columns]
    missing_trade = [c for c in ["timestamp", "product", "price"] if c not in trades.columns]

    if missing_price or missing_trade:
        print("Useful merge cannot be performed.")
        print("Missing in prices:", missing_price)
        print("Missing in trades:", missing_trade)
        return

    price_subset = prices[[c for c in needed_price_cols if c in prices.columns]].copy()
    trade_subset = trades[[c for c in needed_trade_cols if c in trades.columns]].copy()

    merge_keys = [c for c in ["day", "timestamp", "product"] if c in trade_subset.columns and c in price_subset.columns]

    merged = trade_subset.merge(
        price_subset,
        on=merge_keys,
        how="left"
    )

    print("Merged shape:", merged.shape)
    print("\nFirst 20 rows of the merged dataset:")
    print(merged.head(20).to_string(index=False))

    if "mid_price" in merged.columns and "price" in merged.columns:
        merged["trade_minus_mid"] = merged["price"] - merged["mid_price"]

        print_subtitle("DISTANCE BETWEEN TRADE PRICE AND MID PRICE")
        describe_series(merged["trade_minus_mid"], "trade_minus_mid")
        print_top_value_counts(merged["trade_minus_mid"], "trade_minus_mid", top_n=20)

    if "bid_price_1" in merged.columns and "ask_price_1" in merged.columns and "price" in merged.columns:
        merged["trade_vs_best_bid"] = merged["price"] - merged["bid_price_1"]
        merged["trade_vs_best_ask"] = merged["price"] - merged["ask_price_1"]

        print_subtitle("TRADE VS BEST BID")
        describe_series(merged["trade_vs_best_bid"], "trade_vs_best_bid")

        print_subtitle("TRADE VS BEST ASK")
        describe_series(merged["trade_vs_best_ask"], "trade_vs_best_ask")

    if "product" in merged.columns:
        for product, mdf in merged.groupby("product"):
            print_title(f"CROSS ANALYSIS FOR PRODUCT: {product}")

            if "trade_minus_mid" in mdf.columns:
                describe_series(mdf["trade_minus_mid"], f"{product} trade_minus_mid")
                mean_abs = mdf["trade_minus_mid"].abs().mean()
                print(f"Average abs(trade-mid): {mean_abs:.6f}")

            if "spread_1" in mdf.columns:
                describe_series(mdf["spread_1"], f"{product} spread at trade times")

            print_subtitle(f"CROSS CONCLUSIONS - {product}")
            if "trade_minus_mid" in mdf.columns and not mdf["trade_minus_mid"].dropna().empty:
                mean_abs = mdf["trade_minus_mid"].abs().mean()
                if mean_abs < 0.5:
                    print("- Trades happen very close to the mid price.")
                elif mean_abs < 2:
                    print("- Trades usually happen reasonably close to the mid price.")
                else:
                    print("- Trades are relatively far from the mid price. There may be interesting friction or asymmetry.")

            if "spread_1" in mdf.columns and not mdf["spread_1"].dropna().empty:
                spread_mean = mdf["spread_1"].mean()
                if spread_mean > 0:
                    print(f"- Average spread at timestamps with trades: {spread_mean:.6f}")



# GLOBAL SUMMARY FOR BOT DESIGN

def global_bot_summary(prices_dfs, trades_dfs):
    print_title("FINAL SUMMARY FOR BOT DESIGN")

    if prices_dfs:
        all_prices = pd.concat(
            [df.assign(source_file=os.path.basename(f)) for f, df in prices_dfs],
            ignore_index=True
        )

        if "product" in all_prices.columns:
            for product, pdf in all_prices.groupby("product"):
                print_subtitle(f"BOT SUMMARY - PRODUCT {product}")

                if "mid_price" in pdf.columns and not pdf["mid_price"].dropna().empty:
                    fair = pdf["mid_price"].mean()
                    std = pdf["mid_price"].std()
                    print(f"Approximate average fair value       : {fair:.6f}")
                    print(f"Mid-price standard deviation         : {std:.6f}")
                    print(f"Coefficient of variation             : {(std / abs(fair)) if fair != 0 else np.nan:.8f}")

                if "spread_1" in pdf.columns and not pdf["spread_1"].dropna().empty:
                    print(f"Average top-of-book spread           : {pdf['spread_1'].mean():.6f}")
                    print(f"Median spread                        : {pdf['spread_1'].median():.6f}")
                    print(f"Minimum / maximum spread             : {pdf['spread_1'].min():.6f} / {pdf['spread_1'].max():.6f}")

                if "mid_price_change" in pdf.columns and not pdf["mid_price_change"].dropna().empty:
                    change_rate = (pdf["mid_price_change"].dropna() != 0).mean()
                    print(f"% timestamps with mid-price change   : {100 * change_rate:.2f}%")
                    print(f"Average absolute mid-price change    : {pdf['mid_price_change'].dropna().abs().mean():.6f}")

                print("\nPreliminary suggestion:")
                if "mid_price" in pdf.columns and not pdf["mid_price"].dropna().empty:
                    fair = pdf["mid_price"].mean()
                    std = pdf["mid_price"].std()
                    ratio = (std / abs(fair)) if fair != 0 else np.nan

                    if pd.notna(ratio):
                        if ratio < 0.0005:
                            print(f"- {product}: looks ideal for a fixed fair-value strategy around {fair:.2f}.")
                            print("- Buying below fair value and selling above fair value may work well.")
                        elif ratio < 0.002:
                            print(f"- {product}: looks suitable for market making with slight dynamic adaptation.")
                        else:
                            print(f"- {product}: looks more variable; book signals and inventory control may matter more.")

    if trades_dfs:
        all_trades = pd.concat(
            [df.assign(source_file=os.path.basename(f)) for f, df in trades_dfs],
            ignore_index=True
        )
        if "symbol" in all_trades.columns:
            print_subtitle("TRADE ACTIVITY SUMMARY")
            print(all_trades["symbol"].value_counts().to_string())





# MAIN

def main():
    print_title("LOOKING FOR FILES")

    price_files = find_files(DATA_FOLDER, PRICE_PATTERNS)
    trade_files = find_files(DATA_FOLDER, TRADE_PATTERNS)

    print("Price files found:")
    for f in price_files:
        print("  -", f)

    print("\nTrade files found:")
    for f in trade_files:
        print("  -", f)

    if not price_files and not trade_files:
        print("\nNo files were found.")
        print("Make sure data_inspection.py is in the correct folder.")
        return

    prices_loaded = []
    trades_loaded = []

    for f in price_files:
        print_title(f"LOADING PRICE FILE: {f}")
        df = safe_read_csv(f)
        df = to_numeric_if_possible(df)
        df = enrich_prices_df(df)
        prices_loaded.append((f, df))
        analyze_prices_file(df, os.path.basename(f))

    for f in trade_files:
        print_title(f"LOADING TRADE FILE: {f}")
        df = safe_read_csv(f)
        df = to_numeric_if_possible(df)
        df = enrich_trades_df(df)
        trades_loaded.append((f, df))
        analyze_trades_file(df, os.path.basename(f))

    cross_analyze(prices_loaded, trades_loaded)
    global_bot_summary(prices_loaded, trades_loaded)




if __name__ == "__main__":
    pd.set_option("display.max_columns", 200)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_rows", 300)
    main()