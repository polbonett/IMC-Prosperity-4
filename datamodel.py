from typing import Dict, List, Optional


class OrderDepth:
    def __init__(self):
        self.buy_orders: Dict[int, int] = {}
        self.sell_orders: Dict[int, int] = {}


class Trade:
    def __init__(self, symbol: str = "", price: int = 0, quantity: int = 0,
                 buyer: str = "", seller: str = "", timestamp: int = 0):
        self.symbol = symbol
        self.price = price
        self.quantity = quantity
        self.buyer = buyer
        self.seller = seller
        self.timestamp = timestamp


class Observation:
    def __init__(self):
        pass


class Order:
    def __init__(self, symbol: str, price: int, quantity: int):
        self.symbol = symbol
        self.price = price
        self.quantity = quantity

    def __repr__(self):
        return f"Order({self.symbol}, {self.price}, {self.quantity})"


UserId = str


class TradingState:
    def __init__(self, timestamp: int = 0,
                 order_depths: Optional[Dict[str, OrderDepth]] = None,
                 position: Optional[Dict[str, int]] = None,
                 own_trades: Optional[Dict[str, List[Trade]]] = None,
                 market_trades: Optional[Dict[str, List[Trade]]] = None,
                 traderData: str = "",
                 observations: Optional[Observation] = None):
        self.timestamp = timestamp
        self.order_depths = order_depths or {}
        self.position = position or {}
        self.own_trades = own_trades or {}
        self.market_trades = market_trades or {}
        self.traderData = traderData
        self.observations = observations
