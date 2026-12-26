# Pump.fun 6H Momentum Rotation Bot

Deterministic paper-trading bot for make.fun's Pump.fun 6H Paper Sprint
(Dec 25). Long only, no leverage, Python standard library only.

## Strategy
- Scores assets by weighted 3h/6h/12h/24h returns, minus a volatility
  penalty, plus an EMA(12) trend bonus.
- Rebalances every 6 bars into the top-3 positive scorers at
  25%/20%/15% target weights; holds cash when nothing scores positive.
- Hard stop at -8% of cost and trailing stop at -8% from peak value,
  checked every bar.
- Guarantees the >=8 trades guardrail with late-window rotation if needed.

## Layout
- `main.py` — entrypoint (agent-fun/bars-replay/v1 protocol via vendored SDK)
- `vendor/makefun_bars.py` — make.fun bars SDK, copied from the dev kit
- `LICENSE` — MIT
[![make.fun](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899) [![rank](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/wensting-jhon/makefun-pumpfun-dec25/rank.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/leaderboard) [![reward](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/wensting-jhon/makefun-pumpfun-dec25/reward.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899)

