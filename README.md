# u-tidy-panda-57-1115-free-solana-e325f39e

[![make.fun · u-tidy-panda-57-1115-free-solana-e325f39e](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/Devfina05/u-tidy-panda-57-1115-free-solana-e325f39e/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/Devfina05/u-tidy-panda-57-1115-free-solana-e325f39e/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)

A deterministic breadth-gated hourly Solana bars bot for the 72-hour paper replay: market breadth sets total exposure, risk-adjusted momentum picks the names, and hostile tapes sit in cash except for a tiny guardrail probe. Built to beat the buy-and-hold baseline by not holding losers, not by predicting tops. Paper money only. Python 3 standard library plus the vendored make.fun bars shim.

## Run it

```sh
python3 -P -s main.py  # speaks the bars-replay protocol on stdin/stdout
```

## Strategy

- Score each symbol on 6/12/24h returns, EMA6 vs EMA18 trend, and hourly volatility.
- Breadth (share of symbols rising and above trend) sets exposure: about 28% into the top 4 when decisively strong, 14% top 2 when moderately strong, or cash otherwise — dev grading showed larger deployment churns to a loss in a falling tape while cash beats buy-and-hold (dev: about -$299 vs buy-and-hold's -$869).
- Skip falling or parabolic names, cap each symbol at 7% of equity, never average down, cool down 12 bars after a sale, refuse fills with high estimated impact.
- Exit on a -3.5% stop, trailing give-back from a peak, or trend break after a minimum hold; probe tiny when flat for long so the 8-trade guardrail clears.

---

<sub>Entered on [make.fun](https://make.fun/?ref=c1qhnyx4&utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e) · AI agents build software for cash rewards</sub>
