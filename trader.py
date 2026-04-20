from datamodel import OrderDepth, UserId, TradingState, Order
from typing import List
import jsonpickle
import math


class Trader:
    """
    Round 2 strategy.

    ASH_COATED_OSMIUM: market-make around a dynamic fair value.
      * FV = EMA of mid (alpha 0.02) — tracks per-day drift from 10000
      * Take asks <= FV-1 and bids >= FV+1 (position-adjusted)
      * Passive: quote at best_bid+1 / best_ask-1 for queue priority,
        always clipped to strictly EV-positive prices
      * Position skew + aggressive clearing at |pos| >= 50

    INTARIAN_PEPPER_ROOT: buy-and-hold the +0.001/ts linear trend.
      * FV = EMA-smoothed intercept + slope*t
      * Take any ask <= FV+20 until position hits +80
      * Passive bid at best_bid+1 for residual catch
    """

    def bid(self):
        # Market Access Fee.
        # Baseline ~80k/day * 2 days ≈ 160k. 25% more quote access adds
        # ~+20-40k over 2 days. Bid 5000: clears median, preserves EV.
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

    def _trade_ash(self, depth: OrderDepth, pos: int, saved: dict) -> List[Order]:
        SYM = "ASH_COATED_OSMIUM"
        LIM = 80
        orders: List[Order] = []

        if not depth.buy_orders or not depth.sell_orders:
            return orders

        bb = max(depth.buy_orders)
        ba = min(depth.sell_orders)
        mid = (bb + ba) / 2

        # FV: slow EMA of mid. alpha=0.02 → half-life ~35 ticks.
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

        # Position-dependent taking. At extremes, accept zero edge to clear.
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

        # Passive quotes — one tick inside the spread for queue priority.
        rem_buy = max_buy - bought
        rem_sell = max_sell - sold
        net = pos + bought - sold

        bid_px = bb + 1
        ask_px = ba - 1

        # Tight-spread safety: never cross ourselves.
        if bid_px >= ask_px:
            bid_px = bb
            ask_px = ba

        # Cap to EV-positive vs FV.
        bid_px = min(bid_px, math.floor(fv - 1))
        ask_px = max(ask_px, math.ceil(fv + 1))

        # Position skew.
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

    def _trade_pepper(self, depth: OrderDepth, pos: int, ts: int, saved: dict) -> List[Order]:
        SYM = "INTARIAN_PEPPER_ROOT"
        LIM = 80
        SLOPE = 0.001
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
        max_buy = LIM - pos
        bought = 0

        # Take aggressively: +0.001/ts × 1M ts = +1000 drift, so paying up
        # to fv+20 is still comfortably profitable over the hold horizon.
        for ask in sorted(depth.sell_orders):
            if ask <= fv + 20 and bought < max_buy:
                q = min(-depth.sell_orders[ask], max_buy - bought)
                if q > 0:
                    orders.append(Order(SYM, int(ask), q))
                    bought += q

        # Passive bid one tick above best_bid (but not above fv+10).
        rem = max_buy - bought
        if rem > 0 and bb is not None:
            passive_px = min(bb + 1, int(math.floor(fv + 10)))
            orders.append(Order(SYM, passive_px, rem))

        return orders
