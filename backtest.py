"""
Backtester for IMC Prosperity 4 Round 1.

Three fill models:
  1. taker-only  — orders that cross the spread fill immediately
  2. trade-flow  — passive orders fill when historical bot trades
                   would have hit our price (most realistic)
  3. rate-based  — passive orders fill at a fixed % per tick (upper bound)
"""

import pandas as pd
import numpy as np
from collections import defaultdict
from datamodel import OrderDepth, TradingState
from trader import Trader


def load_data(days=(-1, 0, 1)):
    pframes, tframes = [], []
    for d in days:
        p = pd.read_csv(f"round_2/prices_round_2_day_{d}.csv", sep=";")
        pframes.append(p)
        t = pd.read_csv(f"round_2/trades_round_2_day_{d}.csv", sep=";")
        t["day"] = d
        tframes.append(t)
    return pd.concat(pframes, ignore_index=True), pd.concat(tframes, ignore_index=True)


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
    """Match taker fills — orders that cross the spread."""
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
    """Estimate passive fills using historical trade flow at this timestamp.

    If a bot sold at price P ≤ our buy price, our order — being the best bid
    inside the spread — would intercept that flow.  Volume capped by our order
    size and the historical trade volume.
    """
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
                continue  # already a taker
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


def run_backtest(passive_mode="flow"):
    prices, trades = load_data()
    trader = Trader()

    positions = defaultdict(int)
    cash = defaultdict(float)  # per-product cash
    trader_data = ""

    products = ["ASH_COATED_OSMIUM", "INTARIAN_PEPPER_ROOT"]

    for day in sorted(prices["day"].unique()):
        day_prices = prices[prices["day"] == day]
        day_trades = trades[trades["day"] == day]
        timestamps = sorted(day_prices["timestamp"].unique())

        for ts in timestamps:
            ts_rows = day_prices[day_prices["timestamp"] == ts]
            order_depths = {}
            for _, row in ts_rows.iterrows():
                order_depths[row["product"]] = build_depth(row)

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
                for sym, price, qty in taker_fills:
                    cash[prod] -= price * qty
                    positions[prod] += qty

                if passive_mode == "flow":
                    ts_t = day_trades[day_trades["timestamp"] == ts]
                    pos = positions[prod]
                    pf = match_passive_flow(orders, order_depths[prod], ts_t, pos)
                    for sym, price, qty in pf:
                        cash[prod] -= price * qty
                        positions[prod] += qty

        # End-of-day report
        last_ts = max(timestamps)
        last_rows = day_prices[day_prices["timestamp"] == last_ts]
        mid_prices = {}
        for _, row in last_rows.iterrows():
            mid_prices[row["product"]] = row["mid_price"]

        print(f"\n=== Day {day} ===")
        total_pnl = 0
        for prod in products:
            pos = positions[prod]
            mid = mid_prices.get(prod, 0)
            mtm = pos * mid if mid > 0 else 0
            pnl = cash[prod] + mtm
            total_pnl += pnl
            print(f"  {prod:30s}  pos={pos:+4d}  cash={cash[prod]:>12,.0f}  mtm={mtm:>12,.0f}  pnl={pnl:>10,.0f}")
        print(f"  {'TOTAL':30s}  {'':4s}  cash={sum(cash.values()):>12,.0f}  {'':12s}  pnl={total_pnl:>10,.0f}")

    print("\n" + "=" * 100)
    total = 0
    for prod in products:
        pos = positions[prod]
        mid = mid_prices.get(prod, 0)
        mtm = pos * mid if mid > 0 else 0
        pnl = cash[prod] + mtm
        total += pnl
        print(f"  {prod:30s}  pos={pos:+4d}  pnl={pnl:>10,.0f}")
    print(f"\n  FINAL TOTAL PnL: {total:,.0f}")
    return total


if __name__ == "__main__":
    print("=" * 100)
    print("BACKTEST: Taker fills only")
    print("=" * 100)
    t1 = run_backtest(passive_mode="none")

    print("\n\n")
    print("=" * 100)
    print("BACKTEST: Taker + historical trade-flow passive fills")
    print("=" * 100)
    t2 = run_backtest(passive_mode="flow")
