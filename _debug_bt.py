"""Compare trader.py vs not_loosing_trader.py on day -1 only, with
per-100-tick logging of pepper position/cash and total pnl."""
import importlib
import pandas as pd
from collections import defaultdict
from datamodel import OrderDepth, TradingState
from _compare_bt import build_depth, match_taker, match_passive_flow


def run_day(trader_module_name, day=-1, log_until_ts=20000):
    mod = importlib.import_module(trader_module_name)
    trader = mod.Trader()
    prices = pd.read_csv(f"ROUND_2/prices_round_2_day_{day}.csv", sep=";")
    trades = pd.read_csv(f"ROUND_2/trades_round_2_day_{day}.csv", sep=";")
    positions = defaultdict(int)
    cash = defaultdict(float)
    trader_data = ""
    timestamps = sorted(prices["timestamp"].unique())
    last_mid = {}
    snapshots = []
    for ts in timestamps:
        ts_rows = prices[prices["timestamp"] == ts]
        order_depths = {}
        for _, row in ts_rows.iterrows():
            order_depths[row["product"]] = build_depth(row)
            if pd.notna(row["mid_price"]):
                last_mid[row["product"]] = row["mid_price"]
        state = TradingState(
            timestamp=ts,
            order_depths=order_depths,
            position=dict(positions),
            traderData=trader_data,
        )
        result, _, trader_data = trader.run(state)
        for prod, orders in result.items():
            if prod not in order_depths:
                continue
            pos = positions[prod]
            tf = match_taker(orders, order_depths[prod], pos)
            for _, price, qty in tf:
                cash[prod] -= price * qty
                positions[prod] += qty
            ts_t = trades[trades["timestamp"] == ts]
            pos = positions[prod]
            pf = match_passive_flow(orders, order_depths[prod], ts_t, pos)
            for _, price, qty in pf:
                cash[prod] -= price * qty
                positions[prod] += qty
        if ts <= log_until_ts and ts % 500 == 0:
            pep_pnl = cash["INTARIAN_PEPPER_ROOT"] + positions["INTARIAN_PEPPER_ROOT"] * last_mid.get("INTARIAN_PEPPER_ROOT", 0)
            snapshots.append((ts, positions["INTARIAN_PEPPER_ROOT"], cash["INTARIAN_PEPPER_ROOT"], pep_pnl))
    return snapshots, positions["INTARIAN_PEPPER_ROOT"], cash["INTARIAN_PEPPER_ROOT"]


def run_day_full(trader_module_name, day=-1):
    mod = importlib.import_module(trader_module_name)
    trader = mod.Trader()
    prices = pd.read_csv(f"ROUND_2/prices_round_2_day_{day}.csv", sep=";")
    trades = pd.read_csv(f"ROUND_2/trades_round_2_day_{day}.csv", sep=";")
    positions = defaultdict(int)
    cash = defaultdict(float)
    trader_data = ""
    timestamps = sorted(prices["timestamp"].unique())
    last_mid = {}
    for ts in timestamps:
        ts_rows = prices[prices["timestamp"] == ts]
        order_depths = {}
        for _, row in ts_rows.iterrows():
            order_depths[row["product"]] = build_depth(row)
            if pd.notna(row["mid_price"]):
                last_mid[row["product"]] = row["mid_price"]
        state = TradingState(
            timestamp=ts,
            order_depths=order_depths,
            position=dict(positions),
            traderData=trader_data,
        )
        result, _, trader_data = trader.run(state)
        for prod, orders in result.items():
            if prod not in order_depths:
                continue
            pos = positions[prod]
            tf = match_taker(orders, order_depths[prod], pos)
            for _, price, qty in tf:
                cash[prod] -= price * qty
                positions[prod] += qty
            ts_t = trades[trades["timestamp"] == ts]
            pos = positions[prod]
            pf = match_passive_flow(orders, order_depths[prod], ts_t, pos)
            for _, price, qty in pf:
                cash[prod] -= price * qty
                positions[prod] += qty
    return dict(positions), dict(cash), last_mid


if __name__ == "__main__":
    for day in [-1, 0, 1]:
        print(f"\n=== Day {day} (full) ===")
        pa, ca, mid_a = run_day_full("trader", day=day)
        pb, cb, mid_b = run_day_full("not_loosing_trader", day=day)
        for prod in ["ASH_COATED_OSMIUM", "INTARIAN_PEPPER_ROOT"]:
            pn_a = ca.get(prod, 0) + pa.get(prod, 0) * mid_a.get(prod, 0)
            pn_b = cb.get(prod, 0) + pb.get(prod, 0) * mid_b.get(prod, 0)
            print(f"  {prod:25s} orig: pos={pa.get(prod,0):+4d} cash={ca.get(prod,0):>12,.0f} pnl={pn_a:>9,.0f} | fix: pos={pb.get(prod,0):+4d} cash={cb.get(prod,0):>12,.0f} pnl={pn_b:>9,.0f}")
