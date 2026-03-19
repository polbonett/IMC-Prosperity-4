from datamodel import OrderDepth, TradingState, Order
from typing import Dict, List, Tuple
import math


class Trader:
    POSITION_LIMITS = {
        "EMERALDS": 20,
        "TOMATOES": 20,
    }

    def get_position(self, state: TradingState, product: str) -> int:
        return state.position.get(product, 0)

    def get_best_bid_ask(self, order_depth: OrderDepth):
        best_bid = None
        best_bid_volume = 0
        best_ask = None
        best_ask_volume = 0

        if len(order_depth.buy_orders) > 0:
            best_bid = max(order_depth.buy_orders.keys())
            best_bid_volume = order_depth.buy_orders[best_bid]

        if len(order_depth.sell_orders) > 0:
            best_ask = min(order_depth.sell_orders.keys())
            # sell volumes are negative in Prosperity
            best_ask_volume = -order_depth.sell_orders[best_ask]

        return best_bid, best_bid_volume, best_ask, best_ask_volume

    def compute_mid_price(self, best_bid, best_ask):
        if best_bid is not None and best_ask is not None:
            return (best_bid + best_ask) / 2.0
        return None

    def compute_microprice(self, best_bid, bid_volume, best_ask, ask_volume):
        if best_bid is None or best_ask is None:
            return None
        if bid_volume + ask_volume == 0:
            return (best_bid + best_ask) / 2.0
        return (best_bid * ask_volume + best_ask * bid_volume) / (bid_volume + ask_volume)

    def take_asks_below_price(
        self,
        product: str,
        order_depth: OrderDepth,
        max_buy_price: int,
        current_position: int
    ) -> Tuple[List[Order], int]:
        orders = []
        limit = self.POSITION_LIMITS[product]
        position = current_position

        for ask_price in sorted(order_depth.sell_orders.keys()):
            ask_volume = -order_depth.sell_orders[ask_price]

            if ask_price <= max_buy_price and position < limit:
                buy_qty = min(ask_volume, limit - position)
                if buy_qty > 0:
                    orders.append(Order(product, ask_price, buy_qty))
                    position += buy_qty

        return orders, position

    def hit_bids_above_price(
        self,
        product: str,
        order_depth: OrderDepth,
        min_sell_price: int,
        current_position: int
    ) -> Tuple[List[Order], int]:
        orders = []
        limit = self.POSITION_LIMITS[product]
        position = current_position

        for bid_price in sorted(order_depth.buy_orders.keys(), reverse=True):
            bid_volume = order_depth.buy_orders[bid_price]

            if bid_price >= min_sell_price and position > -limit:
                sell_qty = min(bid_volume, position + limit)
                if sell_qty > 0:
                    orders.append(Order(product, bid_price, -sell_qty))
                    position -= sell_qty

        return orders, position

    def place_passive_orders(
        self,
        product: str,
        buy_price: int,
        sell_price: int,
        current_position: int,
        buy_size: int,
        sell_size: int
    ) -> List[Order]:
        orders = []
        limit = self.POSITION_LIMITS[product]

        remaining_buy_capacity = limit - current_position
        remaining_sell_capacity = current_position + limit

        if remaining_buy_capacity > 0 and buy_size > 0:
            qty = min(buy_size, remaining_buy_capacity)
            orders.append(Order(product, buy_price, qty))

        if remaining_sell_capacity > 0 and sell_size > 0:
            qty = min(sell_size, remaining_sell_capacity)
            orders.append(Order(product, sell_price, -qty))

        return orders

    def trade_emeralds(self, state: TradingState, order_depth: OrderDepth) -> List[Order]:
        product = "EMERALDS"
        orders: List[Order] = []

        position = self.get_position(state, product)
        best_bid, bid_vol, best_ask, ask_vol = self.get_best_bid_ask(order_depth)

        FAIR_VALUE = 10000
        adjusted_fair = FAIR_VALUE - 0.5 * position

        # Aggressive trades
        buy_threshold = math.floor(adjusted_fair)
        new_orders, position = self.take_asks_below_price(
            product,
            order_depth,
            buy_threshold,
            position
        )
        orders.extend(new_orders)

        sell_threshold = math.ceil(adjusted_fair)
        new_orders, position = self.hit_bids_above_price(
            product,
            order_depth,
            sell_threshold,
            position
        )
        orders.extend(new_orders)

        # Passive quotes
        passive_buy = math.floor(adjusted_fair - 1)
        passive_sell = math.ceil(adjusted_fair + 1)

        if passive_buy >= passive_sell:
            passive_buy = passive_sell - 1

        buy_size = 8 if position <= 0 else 5
        sell_size = 8 if position >= 0 else 5

        orders.extend(
            self.place_passive_orders(
                product=product,
                buy_price=passive_buy,
                sell_price=passive_sell,
                current_position=position,
                buy_size=buy_size,
                sell_size=sell_size,
            )
        )

        return orders

    def trade_tomatoes(self, state: TradingState, order_depth: OrderDepth) -> List[Order]:
        product = "TOMATOES"
        orders: List[Order] = []

        position = self.get_position(state, product)
        best_bid, bid_vol, best_ask, ask_vol = self.get_best_bid_ask(order_depth)

        if best_bid is None or best_ask is None:
            return orders

        mid = self.compute_mid_price(best_bid, best_ask)
        micro = self.compute_microprice(best_bid, bid_vol, best_ask, ask_vol)

        fair_value = micro if micro is not None else mid
        adjusted_fair = fair_value - 0.2 * position

        # Aggressive trades
        buy_threshold = math.floor(adjusted_fair - 3)
        sell_threshold = math.ceil(adjusted_fair + 3)

        new_orders, position = self.take_asks_below_price(
            product,
            order_depth,
            buy_threshold,
            position
        )
        orders.extend(new_orders)

        new_orders, position = self.hit_bids_above_price(
            product,
            order_depth,
            sell_threshold,
            position
        )
        orders.extend(new_orders)

        # Passive quotes
        passive_buy = math.floor(adjusted_fair - 2)
        passive_sell = math.ceil(adjusted_fair + 2)

        if passive_buy >= passive_sell:
            passive_buy = passive_sell - 1

        if position > 10:
            buy_size = 2
            sell_size = 6
        elif position < -10:
            buy_size = 6
            sell_size = 2
        else:
            buy_size = 4
            sell_size = 4

        orders.extend(
            self.place_passive_orders(
                product=product,
                buy_price=passive_buy,
                sell_price=passive_sell,
                current_position=position,
                buy_size=buy_size,
                sell_size=sell_size,
            )
        )

        return orders

    def run(self, state: TradingState):
        result = {}

        if "EMERALDS" in state.order_depths:
            result["EMERALDS"] = self.trade_emeralds(state, state.order_depths["EMERALDS"])

        if "TOMATOES" in state.order_depths:
            result["TOMATOES"] = self.trade_tomatoes(state, state.order_depths["TOMATOES"])

        conversions = 0
        traderData = ""

        return result, conversions, traderData