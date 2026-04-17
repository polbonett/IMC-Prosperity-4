from datamodel import OrderDepth, UserId, TradingState, Order
from typing import List
import jsonpickle
import math


class Trader:
    """
    Strategy:
    - ASH_COATED_OSMIUM: market-make around fixed FV=10000
      * Aggressive taking when price crosses FV
      * Position-dependent thresholds: at extreme position, accept zero-EV
        or small-loss trades to clear inventory faster
      * Staggered passive quotes for depth
    - INTARIAN_PEPPER_ROOT: buy-and-hold for the linear trend (+1000/day)
      * Buy as aggressively as possible to reach +80 position
      * Hold forever; the trend dominates any spread cost
    """

    def bid(self):
        return 15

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
            )

        if "INTARIAN_PEPPER_ROOT" in state.order_depths:
            result["INTARIAN_PEPPER_ROOT"], saved = self._trade_pepper(
                state.order_depths["INTARIAN_PEPPER_ROOT"],
                state.position.get("INTARIAN_PEPPER_ROOT", 0),
                state.timestamp,
                saved,
            )

        return result, 0, jsonpickle.encode(saved)

    def _trade_ash(self, depth: OrderDepth, pos: int) -> List[Order]:
        FV = 10000
        LIM = 80
        orders: List[Order] = []

        max_buy = LIM - pos
        max_sell = LIM + pos
        bought = 0
        sold = 0

        # Position-dependent taking thresholds
        # At extreme positions, accept lower edge to clear inventory faster
        if pos > 50:
            max_buy_price, min_sell_price = FV - 1, FV - 1
        elif pos > 25:
            max_buy_price, min_sell_price = FV - 1, FV
        elif pos < -50:
            max_buy_price, min_sell_price = FV + 1, FV + 1
        elif pos < -25:
            max_buy_price, min_sell_price = FV, FV + 1
        else:
            max_buy_price, min_sell_price = FV - 1, FV + 1

        for ask in sorted(depth.sell_orders):
            if ask <= max_buy_price and bought < max_buy:
                q = min(-depth.sell_orders[ask], max_buy - bought)
                if q > 0:
                    orders.append(Order("ASH_COATED_OSMIUM", ask, q))
                    bought += q

        for bid in sorted(depth.buy_orders, reverse=True):
            if bid >= min_sell_price and sold < max_sell:
                q = min(depth.buy_orders[bid], max_sell - sold)
                if q > 0:
                    orders.append(Order("ASH_COATED_OSMIUM", bid, -q))
                    sold += q

        # Staggered passive quotes with position skew
        net = pos + bought - sold
        rem_buy = max_buy - bought
        rem_sell = max_sell - sold

        if net > 40:
            buy_levels = [(FV - 5, 0.5), (FV - 6, 0.5)]
            sell_levels = [(FV + 1, 0.6), (FV + 2, 0.4)]
        elif net > 15:
            buy_levels = [(FV - 3, 0.4), (FV - 4, 0.6)]
            sell_levels = [(FV + 1, 0.5), (FV + 2, 0.5)]
        elif net < -40:
            buy_levels = [(FV - 1, 0.6), (FV - 2, 0.4)]
            sell_levels = [(FV + 5, 0.5), (FV + 6, 0.5)]
        elif net < -15:
            buy_levels = [(FV - 1, 0.5), (FV - 2, 0.5)]
            sell_levels = [(FV + 3, 0.4), (FV + 4, 0.6)]
        else:
            buy_levels = [(FV - 1, 0.35), (FV - 2, 0.35), (FV - 3, 0.3)]
            sell_levels = [(FV + 1, 0.35), (FV + 2, 0.35), (FV + 3, 0.3)]

        self._place_levels(orders, "ASH_COATED_OSMIUM", rem_buy, buy_levels, side=1)
        self._place_levels(orders, "ASH_COATED_OSMIUM", rem_sell, sell_levels, side=-1)

        return orders

    @staticmethod
    def _place_levels(orders, symbol, remaining, levels, side):
        if remaining <= 0:
            return
        placed = 0
        first_idx = len(orders)
        for price, frac in levels:
            q = min(max(1, round(remaining * frac)), remaining - placed)
            if q > 0 and placed < remaining:
                orders.append(Order(symbol, price, side * q))
                placed += q
        leftover = remaining - placed
        if leftover > 0 and len(orders) > first_idx:
            orders[first_idx].quantity += side * leftover

    def _trade_pepper(self, depth: OrderDepth, pos: int, ts: int, saved: dict):
        LIM = 80
        SLOPE = 0.001
        orders: List[Order] = []

        bb = max(depth.buy_orders) if depth.buy_orders else None
        ba = min(depth.sell_orders) if depth.sell_orders else None

        if bb is not None and ba is not None:
            mid = (bb + ba) / 2
        elif bb is not None:
            mid = bb + 6
        elif ba is not None:
            mid = ba - 6
        else:
            return orders, saved

        current_intercept = mid - SLOPE * ts
        if "pi" in saved:
            saved["pi"] = 0.05 * current_intercept + 0.95 * saved["pi"]
        else:
            saved["pi"] = current_intercept

        fv = saved["pi"] + SLOPE * ts
        max_buy = LIM - pos
        bought = 0

        for ask in sorted(depth.sell_orders):
            if ask <= fv + 15 and bought < max_buy:
                q = min(-depth.sell_orders[ask], max_buy - bought)
                if q > 0:
                    orders.append(Order("INTARIAN_PEPPER_ROOT", ask, q))
                    bought += q

        rem = max_buy - bought
        if rem > 0:
            orders.append(Order("INTARIAN_PEPPER_ROOT", math.floor(fv - 1), rem))

        return orders, saved