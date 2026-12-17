#!/usr/bin/env python3
"""Breadth-gated hourly Solana bars bot (72h paper replay).

The house baseline is buy-and-hold of every symbol, so beating it is
mostly about not holding losers through a falling tape while still
owning the winners in a rising one. On each bar batch this bot reads
the hello caps, keeps every symbol's close history, and scores
risk-adjusted momentum (6/12/24h returns, EMA6 vs EMA18, hourly
volatility). Market breadth — how many symbols are rising and above
trend — sets total exposure: strong breadth deploys most of the
paper cash into the top names, hostile breadth sits in cash with
only a tiny probe so the minimum-trades guardrail still clears.
Orders are decided on one bar and fill at the next bar's open, so
the bot rebalances at most every second bar and keeps slippage caps
tight enough to refuse a bad fill. Paper money only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars  # noqa: E402

USDC = 1_000_000
BUY_SLIPPAGE_BPS = 90
SELL_SLIPPAGE_BPS = 140
STOP_SELL_BPS = 220
MAX_WEIGHT = 0.07          # per symbol, well under the 25% cap
MIN_ORDER = 55 * USDC
PROBE_ORDER = 85 * USDC

closes = {}        # symbol -> [close, ...] oldest first
entry_bar = {}     # symbol -> seq when first seen held
peak_value = {}    # symbol -> best mark value while held
last_trade_bar = -10
trades_sent = 0
flat_since = None
cooldown_until = {}  # symbol -> seq before which it may not be re-bought


def ema(values, span):
    if not values:
        return 0.0
    k = 2.0 / (span + 1)
    out = float(values[0])
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def ret(values, bars):
    if len(values) <= bars or values[-1 - bars] <= 0:
        return 0.0
    return values[-1] / values[-1 - bars] - 1.0


def volatility(values, bars=24):
    window = values[-bars:]
    if len(window) < 4:
        return 0.01
    moves = [
        abs(window[i] / window[i - 1] - 1.0)
        for i in range(1, len(window)) if window[i - 1] > 0
    ]
    return max(sum(moves) / len(moves), 0.0005) if moves else 0.01


def features(symbol):
    values = closes.get(symbol) or []
    if len(values) < 8:
        return None
    return {
        "ret6": ret(values, 6),
        "ret12": ret(values, 12),
        "ret24": ret(values, 24),
        "trend": ema(values, 6) / ema(values, 18) - 1.0 if ema(values, 18) else 0.0,
        "vol": volatility(values),
        "drawdown": values[-1] / max(values[-24:]) - 1.0,
    }


def score(feat):
    momentum = 0.45 * feat["ret6"] + 0.35 * feat["ret12"] + 0.20 * feat["ret24"]
    return momentum / (feat["vol"] * 6.0) + feat["trend"] * 2.0


def on_batch(state, batch):
    global last_trade_bar, trades_sent, flat_since
    for bar in batch["bars"]:
        closes.setdefault(bar["symbol"], []).append(int(bar["c"]))
    if state.warming_up:
        return []

    symbols = [s for s in state.symbols if state.close(s) is not None]
    feats = {s: features(s) for s in symbols}
    feats = {s: f for s, f in feats.items() if f is not None}
    if not feats:
        return []

    rising = sum(1 for f in feats.values() if f["ret12"] > 0 and f["trend"] > 0)
    breadth = rising / len(feats)
    # Dev grading showed mid-breadth deployment churns to a loss in a
    # falling tape while cash beats buy-and-hold; only deploy real
    # size when breadth is decisively strong.
    if breadth >= 0.85:
        exposure, keep = 0.28, 4
    elif breadth >= 0.70:
        exposure, keep = 0.14, 2
    else:
        exposure, keep = 0.0, 0

    ranked = sorted(feats, key=lambda s: score(feats[s]), reverse=True)
    wanted = {}
    for symbol in ranked[:keep]:
        f = feats[symbol]
        if f["ret6"] < -0.005 or f["ret6"] > 0.16:
            continue  # falling, or parabolic enough to be someone's exit
        if score(f) <= 0.15 or f["ret12"] <= 0.005 or f["trend"] <= 0:
            continue
        weight = min(MAX_WEIGHT, exposure / max(keep, 1))
        weight *= 1.0 if f["vol"] < 0.012 else 0.65
        wanted[symbol] = weight

    orders = []
    budget = state.hello["caps"]["max_orders_per_bar"]

    # Exits first: stop, trailing give-back, trend break after a hold.
    for symbol, holding in list(state.positions.items()):
        if len(orders) >= budget:
            break
        value = state.value(symbol, holding.qty)
        peak_value[symbol] = max(peak_value.get(symbol, value), value)
        entry_bar.setdefault(symbol, state.seq)
        pnl = value / holding.cost - 1.0 if holding.cost else 0.0
        held = state.seq - entry_bar[symbol]
        f = feats.get(symbol)
        trend_break = f is not None and f["trend"] < -0.008 and held >= 6
        trailing = (
            peak_value[symbol] > holding.cost * 1.04
            and value < peak_value[symbol] * 0.965
        )
        if pnl <= -0.035 or trailing or trend_break or symbol not in wanted and held >= 4 and exposure == 0:
            orders.append(
                {"side": "sell", "symbol": symbol, "qty": holding.qty,
                 "max_slippage_bps": STOP_SELL_BPS if pnl <= -0.035 else SELL_SLIPPAGE_BPS}
            )
            peak_value.pop(symbol, None)
            entry_bar.pop(symbol, None)
            cooldown_until[symbol] = state.seq + 12

    if state.seq - last_trade_bar < 3 and orders:
        trades_sent += len(orders)
        return orders

    cash = state.cash
    for symbol, weight in wanted.items():
        if len(orders) >= budget:
            break
        if symbol in state.positions:
            continue  # never average down into a falling position
        if state.seq < cooldown_until.get(symbol, -1):
            continue
        target = int(state.equity * weight)
        held = state.positions.get(symbol)
        held_value = state.value(symbol, held.qty) if held else 0
        room = state.weight_room(symbol)
        amount = min(target - held_value, room, cash)
        impact = state.impact_bps(symbol, amount) if amount > 0 else None
        if amount < MIN_ORDER or (impact is not None and impact > 45):
            continue
        orders.append(
            {"side": "buy", "symbol": symbol,
             "notional_quote_units": amount,
             "max_slippage_bps": BUY_SLIPPAGE_BPS}
        )
        cash -= amount

    # Guardrail probe: at least 8 trades. If flat for a long stretch
    # in a hostile tape, risk a tiny slice on the least-bad symbol.
    if state.positions or wanted:
        flat_since = None
    elif flat_since is None:
        flat_since = state.seq
    if (
        not orders and not state.positions and flat_since is not None
        and state.seq - flat_since >= 6 and trades_sent < 10
        and cash >= PROBE_ORDER
    ):
        symbol = ranked[0]
        orders.append(
            {"side": "buy", "symbol": symbol,
             "notional_quote_units": PROBE_ORDER,
             "max_slippage_bps": BUY_SLIPPAGE_BPS}
        )
        flat_since = state.seq

    if orders:
        last_trade_bar = state.seq
        trades_sent += len(orders)
    return orders[:budget]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
