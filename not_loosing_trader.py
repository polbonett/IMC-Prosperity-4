from datamodel import OrderDepth, UserId, TradingState, Order
from typing import List
import jsonpickle
import math


class Trader:
    """
    Round 2 strategy — patient-entry variant of trader.py.

    Root cause of the initial PnL dip in trader.py
    ----------------------------------------------
    The pepper strategy lifts the ask up to FV+20 from tick 0.  At t=0
    FV≈mid≈11001 while the best ask is 11006-11009, so the bot pays ~7
    above mid on all 80 units in the first ~500 ticks — an instant
    ~$560 mark-to-market hit.  The 0.001/tick trend only recovers
    ~$0.08/unit per tick, so the dip lasts several thousand ticks
    before it amortises, producing the visible "dig" at the start of
    the PnL curve.

    Fixes in this variant
    ---------------------
    * ASH_COATED_OSMIUM: unchanged (already profitable, market-making).
    * INTARIAN_PEPPER_ROOT:
        - A short passive-only warm-up: for the first WARMUP ticks of
          each day we do NOT cross the spread.  We only post a passive
          bid one tick inside the spread, so any seller flow fills us
          cheaply.  This avoids the spread cost at t=0.
        - After the warm-up, the original aggressive take threshold
          (FV+20) kicks back in so we still complete the buy-and-hold
          position and ride the trend for the rest of the day.
        - While warming up we *do* still take any ask that's at/below
          fair value (free money — won't happen often).
    """

    def bid(self):
        # Unchanged from trader.py (market access fee).
        return 5000

    def run(self, state: TradingState):
        result = {}

        saved = {}
        if state.traderData:
            try:
                saved = jsonpickle.decode(state.traderData)
            except Exception:
                saved = {}

        if "ASH_COATED_OSMIUM" in state.order_depths:
            result["ASH_COATED_OSMIUM"] = self._trade_ash(
                state.order_depths["ASH_COATED_OSMIUM"],
                state.position.get("ASH_COATED_OSMIUM", 0),
                saved,
            )

        if "INTARIAN_PEPPER_ROOT" in state.order_depths:
            result["INTARIAN_PEPPER_ROOT"] = self._trade_pepper(
                state.order_depths["INTARIAN_PEPPER_ROOT"],
                state.position.get("INTARIAN_PEPPER_ROOT", 0),
                state.timestamp,
                saved,
            )

        return result, 0, jsonpickle.encode(saved)

    # ---------- ASH (unchanged from trader.py) -------------------------------
    def _trade_ash(self, depth: OrderDepth, pos: int, saved: dict) -> List[Order]:
        SYM = "ASH_COATED_OSMIUM"
        LIM = 80
        orders: List[Order] = []

        if not depth.buy_orders or not depth.sell_orders:
            return orders

        bb = max(depth.buy_orders)
        ba = min(depth.sell_orders)
        mid = (bb + ba) / 2

        alpha = 0.02
        if "ash_fv" in saved:
            saved["ash_fv"] = alpha * mid + (1 - alpha) * saved["ash_fv"]
        else:
            saved["ash_fv"] = mid
        fv = saved["ash_fv"]

        max_buy = LIM - pos
        max_sell = LIM + pos
        bought = 0
        sold = 0

        if pos >= 60:
            buy_take, sell_take = fv - 3, fv - 1
        elif pos >= 30:
            buy_take, sell_take = fv - 2, fv
        elif pos <= -60:
            buy_take, sell_take = fv + 1, fv + 3
        elif pos <= -30:
            buy_take, sell_take = fv, fv + 2
        else:
            buy_take, sell_take = fv - 1, fv + 1

        for ask in sorted(depth.sell_orders):
            if ask <= buy_take and bought < max_buy:
                q = min(-depth.sell_orders[ask], max_buy - bought)
                if q > 0:
                    orders.append(Order(SYM, int(ask), q))
                    bought += q

        for bid in sorted(depth.buy_orders, reverse=True):
            if bid >= sell_take and sold < max_sell:
                q = min(depth.buy_orders[bid], max_sell - sold)
                if q > 0:
                    orders.append(Order(SYM, int(bid), -q))
                    sold += q

        rem_buy = max_buy - bought
        rem_sell = max_sell - sold
        net = pos + bought - sold

        bid_px = bb + 1
        ask_px = ba - 1

        if bid_px >= ask_px:
            bid_px = bb
            ask_px = ba

        bid_px = min(bid_px, math.floor(fv - 1))
        ask_px = max(ask_px, math.ceil(fv + 1))

        if net >= 50:
            bid_px -= 2
            ask_px -= 1
        elif net >= 20:
            bid_px -= 1
        elif net <= -50:
            ask_px += 2
            bid_px += 1
        elif net <= -20:
            ask_px += 1

        if rem_buy > 0 and bid_px < fv:
            orders.append(Order(SYM, int(bid_px), rem_buy))
        if rem_sell > 0 and ask_px > fv:
            orders.append(Order(SYM, int(ask_px), -rem_sell))

        return orders

    # ---------- PEPPER (patient entry) ---------------------------------------
    def _trade_pepper(self, depth: OrderDepth, pos: int, ts: int, saved: dict) -> List[Order]:
        SYM = "INTARIAN_PEPPER_ROOT"
        LIM = 80
        SLOPE = 0.001
        # Passive-only window at the start of each day.  Day is 1_000_000 ts
        # long; 3_000 ts is just 0.3% of it — small enough to barely dent
        # total upside, large enough to let seller flow fill us inside the
        # spread instead of us paying the full 7-tick spread to the ask.
        WARMUP = 3_000

        orders: List[Order] = []

        bb = max(depth.buy_orders) if depth.buy_orders else None
        ba = min(depth.sell_orders) if depth.sell_orders else None

        if bb is not None and ba is not None:
            mid = (bb + ba) / 2
        elif bb is not None:
            mid = bb + 7
        elif ba is not None:
            mid = ba - 7
        else:
            return orders

        current_intercept = mid - SLOPE * ts
        if "pi" in saved:
            saved["pi"] = 0.05 * current_intercept + 0.95 * saved["pi"]
        else:
            saved["pi"] = current_intercept

        fv = saved["pi"] + SLOPE * ts

        day_ts = ts % 1_000_000
        in_warmup = day_ts < WARMUP

        max_buy = LIM - pos
        bought = 0

        # Take threshold:
        #   - warmup: only truly free asks (ask <= fv).  We basically won't
        #     cross the spread, which is what avoids the initial MTM dip.
        #   - normal: original aggressive threshold (fv + 20).
        take_threshold = fv if in_warmup else fv + 20

        for ask in sorted(depth.sell_orders):
            if ask <= take_threshold and bought < max_buy:
                q = min(-depth.sell_orders[ask], max_buy - bought)
                if q > 0:
                    orders.append(Order(SYM, int(ask), q))
                    bought += q

        rem = max_buy - bought
        if rem > 0 and bb is not None:
            # Passive bid: one tick inside the spread.  During warmup we
            # insist on staying at or below fair value (no overpay); after
            # warmup we use the original wider cap (floor(fv+10)) so we
            # reliably finish scaling in.
            if in_warmup:
                cap = int(math.floor(fv))
            else:
                cap = int(math.floor(fv + 10))
            passive_px = min(bb + 1, cap)
            if ba is not None and passive_px >= ba:
                passive_px = ba - 1
            if passive_px > 0:
                orders.append(Order(SYM, passive_px, rem))

        return orders
