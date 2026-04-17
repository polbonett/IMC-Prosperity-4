# IMC Prosperity 4 — Round 1

## The challenge

You are trading on a fictional exchange on planet Intara using the currency **XIRECs**. The goal is to earn a net profit of **200,000 XIRECs** before the start of day 3. You do this by writing a Python `Trader` class that runs automatically on the exchange.

The two products available in Round 1 are:

- `ASH_COATED_OSMIUM` — position limit: **80**
- `INTARIAN_PEPPER_ROOT` — position limit: **80**

---

## How the exchange works

### Iterations

Your `run()` method is called **10,000 times per trading day**, once every 100ms of simulated time (timestamps 0 to 999,900 in steps of 100). Each call gives you a fresh market snapshot and expects orders back in under 900ms.

### The order book

Each call gives you `state.order_depths[product]`, which is an `OrderDepth` object:

```python
order_depth.buy_orders: Dict[int, int]   # {price: volume} — bots wanting to BUY. Volume is positive.
order_depth.sell_orders: Dict[int, int]  # {price: volume} — bots wanting to SELL. Volume is negative.
```

Up to 3 price levels may be present on each side. Best bid = highest key in `buy_orders`. Best ask = lowest key in `sell_orders`.

### Sending orders

```python
Order(symbol, price, quantity)
# positive quantity = BUY
# negative quantity = SELL
```

- If your buy price >= best ask: executes immediately (you are a "taker")
- If your buy price < best ask: sits as a passive quote visible to bots; cancelled at end of iteration if untouched
- Same logic inverted for sell orders

### Position limits

The absolute position in each product cannot exceed ±80. If your aggregate orders would push you over the limit (either direction), **all orders for that product are cancelled** for that iteration.

### State persistence

The execution environment is stateless between calls. Use `traderData` (a string, max 50,000 characters) to carry state across iterations. Serialize with `jsonpickle`:

```python
import jsonpickle
# Save:
traderData = jsonpickle.encode({"my_var": 42})
# Load next call:
saved = jsonpickle.decode(state.traderData) if state.traderData else {}
```

### Return signature

```python
return result, conversions, traderData
# result: Dict[str, List[Order]]
# conversions: int (not used in round 1, return 0)
# traderData: str
```

---

## The datamodel

```python
from datamodel import OrderDepth, UserId, TradingState, Order
from typing import List, Dict

# TradingState fields:
# state.timestamp: int                          — current timestamp (0-999900)
# state.order_depths: Dict[str, OrderDepth]     — current order book per product
# state.position: Dict[str, int]                — your position per product (absent if 0)
# state.own_trades: Dict[str, List[Trade]]       — your fills since last call
# state.market_trades: Dict[str, List[Trade]]    — bot-to-bot trades since last call
# state.traderData: str                          — your persisted string from last call
# state.observations: Observation                — not needed in round 1
```

### OrderDepth

```python
class OrderDepth:
    buy_orders: Dict[int, int]   # {price: +volume}
    sell_orders: Dict[int, int]  # {price: -volume}
```

### Order

```python
class Order:
    def __init__(self, symbol: str, price: int, quantity: int): ...
    # quantity > 0 = buy, quantity < 0 = sell
```

### Trade

```python
class Trade:
    symbol: str
    price: int
    quantity: int
    buyer: str   # "SUBMISSION" if you are the buyer, else ""
    seller: str  # "SUBMISSION" if you are the seller, else ""
    timestamp: int
```

---

## Required class structure

```python
from datamodel import OrderDepth, UserId, TradingState, Order
from typing import List
import jsonpickle
import math

class Trader:

    def bid(self):
        # Required stub — only used in round 2, ignored here
        return 15

    def run(self, state: TradingState):
        result = {}
        # ... your logic ...
        traderData = ""
        conversions = 0
        return result, conversions, traderData
```

---

## Allowed libraries

All Python 3.12 standard library modules, plus:

- `pandas`
- `numpy`
- `statistics`
- `math`
- `typing`
- `jsonpickle`

No other external libraries are supported.

---

## Sample data files (already uploaded)

You have access to 6 CSV files covering 3 historical trading days (day -2, -1, 0).

### `prices_round_1_day_X.csv` — order book snapshots

Semicolon-separated. Two rows per timestamp (one per product). 10,000 timestamps per day = 20,000 rows.

| Column | Description |
|--------|-------------|
| `day` | Day number (-2, -1, or 0) |
| `timestamp` | 0 to 999,900 in steps of 100 |
| `product` | Product name |
| `bid_price_1/2/3` | Top 3 bot buy prices (best = level 1). May be NaN. |
| `bid_volume_1/2/3` | Volume at each bid level (positive). May be NaN. |
| `ask_price_1/2/3` | Top 3 bot sell prices (cheapest = level 1). May be NaN. |
| `ask_volume_1/2/3` | Volume at each ask level. May be NaN. |
| `mid_price` | (best_bid + best_ask) / 2. May be 0 if only one side present. |
| `profit_and_loss` | Running PnL — always 0 in sample data. |

Both bid and ask level 1 are present ~96% of the time. Level 2 present ~65%. Level 3 present ~2%.

### `trades_round_1_day_X.csv` — executed bot-to-bot trades

Semicolon-separated. Only logged when a trade actually happens (~740-775 rows per day across both products).

| Column | Description |
|--------|-------------|
| `timestamp` | When the trade happened |
| `buyer` / `seller` | Bot identities (NaN in sample — anonymized) |
| `symbol` | Product name |
| `currency` | Always XIRECS |
| `price` | Execution price |
| `quantity` | Units traded |

Average trade size: ~5 units. Total volume per product per day: ~2,150 units for ASH, ~1,740 units for PEPPER.

---

## Prompt for the next chat

You are writing a Python `Trader` class for IMC Prosperity 4 Round 1. The full rules, data format, class structure, and allowed libraries are described above. The two products are `ASH_COATED_OSMIUM` and `INTARIAN_PEPPER_ROOT`, both with a position limit of 80. You have been given all 6 sample data files (prices and trades for days -2, -1, 0).

Your task: analyze the data thoroughly, identify the price dynamics of each product, and implement the best possible trading strategy in a single self-contained Python file ready to upload to the Prosperity platform. The file must define a `Trader` class with a `run(self, state: TradingState)` method and a `bid(self)` method. The code must handle all edge cases (missing order book levels, position at limit, empty books), use `jsonpickle` if state needs to persist across calls, and use only the allowed libraries listed above.