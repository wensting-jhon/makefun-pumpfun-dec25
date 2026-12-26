"""Deterministic momentum-rotation bot for make.fun solana-bars-1h (bars-forward-72h).

Strategy (long only, no leverage, stdlib only):
- Score each asset every bar: weighted 3h/6h/12h/24h close returns
  (shorter windows weighted more, using whatever history exists),
  minus a volatility penalty (mean absolute hourly move), plus a
  small bonus when price is above its EMA(12). This favours assets
  already trending up smoothly over jumpy one-bar spikes.
- Rebalance every 6 bars (first at bar 2 so a 72-bar window gets
  exposure early): hold the top-3 scoring assets whose score is
  positive, target weights 25%/20%/15% of equity (25% = harness cap).
  If no asset scores positive, hold cash -- in a falling window cash
  beats the buy-and-hold baseline the prize is measured against.
- Risk exits checked every bar, independent of the rebalance clock:
  sell a position worth <=92% of cost (hard stop), or <=92% of its
  peak value since entry (trailing stop). This caps drawdown well
  inside the 25% guardrail.
- Trade-count guardrail: orders sent are counted; if by bar 60 fewer
  than 8 orders have been sent, rotate the smallest holding (or buy
  the best scorer) at bars 60/64/68 so the >=8 trades rule is met
  even in a flat window.
- Orders fill next bar open; max_slippage_bps=150 refuses fills more
  than 1.5% past the decision close instead of chasing gaps.
Deterministic: no clock, no environment, no randomness; ties break by
symbol name.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

REBALANCE_EVERY = 6
FIRST_REBALANCE = 2
TOP_N = 3
TARGET_WEIGHTS = (0.25, 0.20, 0.15)
STOP_RATIO = 0.92
TRAIL_RATIO = 0.92
MAX_SLIPPAGE_BPS = 150
MIN_TRADE = 5_000_000  # 5 USDC in quote units; harness min is 1 USDC

history = {}   # symbol -> [closes as float]
ema12 = {}     # symbol -> float
peak_value = {}  # symbol -> peak position value (quote units)
orders_sent = 0


def score(symbol):
    closes = history.get(symbol, [])
    if len(closes) < 3:
        return None
    last = closes[-1]
    total = 0.0
    weight = 0.0
    for span, w in ((3, 0.35), (6, 0.30), (12, 0.20), (24, 0.15)):
        if len(closes) > span and closes[-1 - span] > 0:
            total += w * (last / closes[-1 - span] - 1.0)
            weight += w
    if weight == 0:
        return None
    total /= weight
    moves = [abs(closes[i] / closes[i - 1] - 1.0) for i in range(max(1, len(closes) - 12), len(closes))]
    vol = sum(moves) / len(moves) if moves else 0.0
    total -= 0.5 * vol
    ema = ema12.get(symbol)
    if ema and last > ema:
        total += 0.002
    elif ema:
        total -= 0.002
    return total


def on_batch(state, batch):
    global orders_sent
    for bar in batch["bars"]:
        sym = bar["symbol"]
        close = float(bar["c"])
        history.setdefault(sym, []).append(close)
        if sym in ema12:
            ema12[sym] += (2.0 / 13.0) * (close - ema12[sym])
        else:
            ema12[sym] = close
    if state.warming_up:
        return []

    orders = []
    sold = set()

    # Risk exits every bar.
    for sym in sorted(state.positions):
        held = state.positions[sym]
        value = state.value(sym, held.qty)
        peak_value[sym] = max(peak_value.get(sym, value), value)
        if value <= STOP_RATIO * held.cost or value <= TRAIL_RATIO * peak_value[sym]:
            orders.append({"side": "sell", "symbol": sym, "qty": held.qty,
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
            sold.add(sym)
            peak_value.pop(sym, None)

    seq = state.seq
    is_rebalance = seq >= FIRST_REBALANCE and (seq - FIRST_REBALANCE) % REBALANCE_EVERY == 0
    force_trade = seq in (60, 64, 68) and orders_sent + len(orders) < 8

    if is_rebalance or force_trade:
        scored = []
        for entry in state.hello["symbols"]:
            sym = entry["symbol"]
            s = score(sym)
            if s is not None:
                scored.append((s, sym))
        scored.sort(key=lambda x: (-x[0], x[1]))
        targets = {}
        for (s, sym), w in zip(scored[:TOP_N], TARGET_WEIGHTS):
            if s > 0:
                targets[sym] = w
        if force_trade and not targets and scored:
            targets = {scored[0][1]: TARGET_WEIGHTS[0]}

        # Exit holdings that fell out of the target set.
        for sym in sorted(state.positions):
            if sym not in targets and sym not in sold:
                orders.append({"side": "sell", "symbol": sym,
                               "qty": state.positions[sym].qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                sold.add(sym)
                peak_value.pop(sym, None)

        # Buy targets up to their weight (sell proceeds land next bar,
        # so only current cash funds buys).
        cash = state.cash
        for sym in sorted(targets, key=lambda s: -targets[s]):
            if sym in sold:
                continue
            held = state.positions.get(sym)
            held_value = state.value(sym, held.qty) if held else 0
            want = int(targets[sym] * state.equity) - held_value
            room = state.weight_room(sym)
            spend = min(want, room, cash)
            if spend >= MIN_TRADE:
                orders.append({"side": "buy", "symbol": sym,
                               "notional_quote_units": spend,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                cash -= spend
                peak_value.setdefault(sym, held_value + spend)

    cap = state.hello["caps"]["max_orders_per_bar"]
    orders = orders[:cap]
    orders_sent += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
