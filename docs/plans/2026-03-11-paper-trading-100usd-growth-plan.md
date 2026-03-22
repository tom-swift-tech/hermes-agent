# $100 Crypto Paper-Trading Growth Plan (Risk-Limited)

Goal: Compound a simulated $100 account while minimizing blow-up risk and building repeatable edge.

## 1) Strategy Constraints (non-negotiable)

- Instruments: BTC, ETH only (spot context, no leverage for paper baseline).
- Timeframe: 4H execution, 1H confirmation.
- Max account risk per trade: 1.0% (start = $1.00 risk/trade).
- Max daily loss: 3R (stop trading for day).
- Max weekly loss: 8R (reduce size by 50% for next week).
- Max concurrent positions: 1 (until account > $250 paper equity).

## 2) Setup Selection Logic

Take a trade only if all are true:

1. Regime filter:
   - Use cross-asset / crypto scanners.
   - Long bias only when regime != strong risk-off.
2. Trend filter:
   - Price above 50EMA and 200EMA on 4H for longs.
3. Pullback trigger:
   - Pullback into 20/50EMA zone + bullish reversal candle.
4. Risk/Reward:
   - Minimum target >= 1.8R.

## 3) Position Sizing Formula

- Account equity = E
- Risk per trade = E * 0.01
- Entry = A, Stop = B
- Unit risk = |A - B|
- Position size = (E * 0.01) / |A - B|

If calculated notional exceeds 30% of equity, cap to 30% notional.

## 4) Trade Management Rules

- Initial stop set at order placement.
- At +1R:
  - take 40% partial,
  - move stop to breakeven.
- Final exit:
  - at +2R to +3R OR trailing 20EMA on 1H.
- If setup invalidates before trigger, cancel trade.

## 5) Review Process (daily/weekly)

Daily (10 minutes):
- Log every trade in dashboard.
- Check rule violations.
- Note 1 improvement for tomorrow.

Weekly (30 minutes):
- Metrics: win rate, avg win/loss, expectancy, max drawdown, profit factor.
- If expectancy < 0 for 20+ trades, pause and revise setup criteria.

## 6) Milestones

- Phase 1: $100 -> $110 with strict compliance.
- Phase 2: $110 -> $125 while preserving max DD < 8%.
- Phase 3: $125 -> $150 with same rules; no leverage introduced until 100+ logged trades and positive expectancy.

## 7) Failure Conditions (hard stop)

- 3 rule violations in 1 week.
- Max drawdown > 12%.
- Revenge trading (placing unplanned trades).

On failure: reset to observation-only for 48h and resume at 0.5% risk/trade.

## 8) Operating Cadence

1. Pre-session: run regime + sentiment scanners.
2. Build watchlist (BTC/ETH only).
3. Calculate size with risk calculator.
4. Log plan before paper entry.
5. Execute and manage per R rules.
6. Journal outcome immediately.
