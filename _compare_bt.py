"""Compare original trader.py vs not_loosing_trader.py on ROUND_2 data.

Uses the same match model as backtest.py (taker + flow passive).  Prints
per-day PnL and the minimum PnL along the way (the "how deep did we dig" metric).
"""

import importlib
import pandas as pd
from collections import defaultdict
from datamodel import OrderDepth, TradingState


def load_data(days=(-1, 0, 1)):
    pframes, tframes = [], []
    for d in days:
        p = pd.read_csv(f"ROUND_2/prices_round_2_day_{d}.csv", sep=";")
        pframes.append(p)
        t = pd.read_csv(f"ROUND_2/trades_round_2_day_{d}.csv", sep=";")
        t["day"] = d
        tframes.append(t)
    return (
        pd.concat(pframes, ignore_index=True),
        pd.concat(tframes, ignore_index=True),
    )


def build_depth(row):
    od = OrderDepth()
    for lvl in (1, 2, 3):
        bp, bv = row.get(f"bid_price_{lvl}"), row.get(f"bid_volume_{lvl}")
        if pd.notna(bp) and pd.notna(bv):
            od.buy_orders[int(bp)] = int(bv)
        ap, av = row.get(f"ask_price_{lvl}"), row.get(f"ask_volume_{lvl}")
        if pd.notna(ap) and pd.notna(av):
            od.sell_orders[int(ap)] = -abs(int(av))
    return od


def match_taker(orders, depth, pos, limit=80):
    total_b = sum(o.quantity for o in orders if o.quantity > 0)
    total_s = sum(-o.quantity for o in orders if o.quantity < 0)
    if total_b > limit - pos or total_s > limit + pos:
        return []
    fills = []
    asks = dict(depth.sell_orders)
    bids = dict(depth.buy_orders)
    for o in orders:
        if o.quantity > 0:
            rem = o.quantity
            for ask in sorted(asks):
                if o.price >= ask and rem > 0:
                    f = min(rem, -asks[ask])
                    if f > 0:
                        fills.append((o.symbol, ask, f))
                        rem -= f
                        asks[ask] += f
                        if asks[ask] == 0:
                            del asks[ask]
        elif o.quantity < 0:
            rem = -o.quantity
            for bid in sorted(bids, reverse=True):
                if o.price <= bid and rem > 0:
                    f = min(rem, bids[bid])
                    if f > 0:
                        fills.append((o.symbol, bid, -f))
                        rem -= f
                        bids[bid] -= f
                        if bids[bid] == 0:
                            del bids[bid]
    return fills


def match_passive_flow(orders, depth, ts_trades, pos, limit=80):
    total_b = sum(o.quantity for o in orders if o.quantity > 0)
    total_s = sum(-o.quantity for o in orders if o.quantity < 0)
    if total_b > limit - pos or total_s > limit + pos:
        return []
    fills = []
    best_ask = min(depth.sell_orders) if depth.sell_orders else None
    best_bid = max(depth.buy_orders) if depth.buy_orders else None
    for o in orders:
        sym_trades = ts_trades[ts_trades["symbol"] == o.symbol] if not ts_trades.empty else ts_trades
        if o.quantity > 0:
            if best_ask is not None and o.price >= best_ask:
                continue
            sell_flow = sym_trades[sym_trades["price"] <= o.price]
            if not sell_flow.empty:
                v = min(o.quantity, int(sell_flow["quantity"].sum()))
                if v > 0:
                    fills.append((o.symbol, o.price, v))
        elif o.quantity < 0:
            if best_bid is not None and o.price <= best_bid:
                continue
            buy_flow = sym_trades[sym_trades["price"] >= o.price]
            if not buy_flow.empty:
                v = min(-o.quantity, int(buy_flow["quantity"].sum()))
                if v > 0:
                    fills.append((o.symbol, o.price, -v))
    return fills


def run(trader_module_name: str):
    mod = importlib.import_module(trader_module_name)
    trader = mod.Trader()
    prices, trades = load_data()
    positions = defaultdict(int)
    cash = defaultdict(float)
    trader_data = ""
    products = ["ASH_COATED_OSMIUM", "INTARIAN_PEPPER_ROOT"]

    pnl_curve = []  # list of (global_ts, total_pnl_using_current_mid)
    min_pnl = 0.0
    min_ts = 0

    global_offset = 0
    per_day_results = []

    for day in sorted(prices["day"].unique()):
        day_prices = prices[prices["day"] == day]
        day_trades = trades[trades["day"] == day]
        timestamps = sorted(day_prices["timestamp"].unique())

        last_mid = {}
        for ts in timestamps:
            ts_rows = day_prices[day_prices["timestamp"] == ts]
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
                taker_fills = match_taker(orders, order_depths[prod], pos)
                for _, price, qty in taker_fills:
                    cash[prod] -= price * qty
                    positions[prod] += qty
                ts_t = day_trades[day_trades["timestamp"] == ts]
                pos = positions[prod]
                pf = match_passive_flow(orders, order_depths[prod], ts_t, pos)
                for _, price, qty in pf:
                    cash[prod] -= price * qty
                    positions[prod] += qty

            total = 0.0
            for prod in products:
                mtm = positions[prod] * last_mid.get(prod, 0)
                total += cash[prod] + mtm
            g_ts = global_offset + ts
            pnl_curve.append((g_ts, total))
            if total < min_pnl:
                min_pnl = total
                min_ts = g_ts

        last_ts = max(timestamps)
        last_rows = day_prices[day_prices["timestamp"] == last_ts]
        mid_prices = {r["product"]: r["mid_price"] for _, r in last_rows.iterrows()}
        day_total = 0.0
        for prod in products:
            mtm = positions[prod] * mid_prices.get(prod, 0)
            day_total += cash[prod] + mtm
        per_day_results.append((day, day_total, dict(positions), dict(cash)))
        global_offset += 1_000_000

    return pnl_curve, min_pnl, min_ts, per_day_results


def main():
    print("=" * 80)
    print("Running ORIGINAL trader.py ...")
    print("=" * 80)
    curve_a, min_a, min_ts_a, per_day_a = run("trader")

    print("\n" + "=" * 80)
    print("Running FIXED not_loosing_trader.py ...")
    print("=" * 80)
    curve_b, min_b, min_ts_b, per_day_b = run("not_loosing_trader")

    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"{'':20s}  {'original':>12s}  {'fixed':>12s}  {'delta':>10s}")
    for (day, t_a, _, _), (_, t_b, _, _) in zip(per_day_a, per_day_b):
        print(f"Day {day:>3d} cumul pnl  {t_a:>12,.0f}  {t_b:>12,.0f}  {t_b - t_a:>+10,.0f}")
    print(f"{'MIN PNL (drawdown)':20s}  {min_a:>12,.0f}  {min_b:>12,.0f}  {min_b - min_a:>+10,.0f}")
    print(f"{'  @ global ts':20s}  {min_ts_a:>12d}  {min_ts_b:>12d}")

    print("\nFirst 30 PnL points (every ~1000 ticks):")
    print(f"{'ts':>8s}  {'original':>12s}  {'fixed':>12s}")
    step = max(1, len(curve_a) // 300)
    for i in range(0, min(len(curve_a), 30 * step), step):
        g_ts, a = curve_a[i]
        _, b = curve_b[i]
        print(f"{g_ts:>8d}  {a:>12,.0f}  {b:>12,.0f}")


if __name__ == "__main__":
    main()
