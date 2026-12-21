"""Optional historical sanity check with backtesting.py (free, AGPL-3.0, fine for
personal use). Tests the CM Slingshot entry (38/62 EMA cross, close above 62 EMA)
with the guide's exits: 9% stop or first red smoothed Heiken Ashi candle.
A good backtest is not a guarantee. Costs are included, slippage is not."""
import warnings

from indicators import ema, smoothed_heiken_ashi


def run(df, cfg, cash=1_000_000, commission=0.002):
    from backtesting import Backtest, Strategy

    c = cfg["heiken"]
    ha_green = smoothed_heiken_ashi(df, c["smooth_length"])["green"].astype(float).values
    fast = ema(df["Close"], c["ema_fast"]).values
    slow = ema(df["Close"], c["ema_slow"]).values
    stop_pct = c["stop_pct"] / 100

    class Slingshot(Strategy):
        def init(self):
            self.f = self.I(lambda: fast)
            self.s = self.I(lambda: slow)
            self.g = self.I(lambda: ha_green)

        def next(self):
            if not self.position:
                if self.f[-2] <= self.s[-2] and self.f[-1] > self.s[-1] and self.data.Close[-1] > self.s[-1]:
                    px = self.data.Close[-1]
                    self.buy(size=0.95, sl=px * (1 - stop_pct))
            elif self.g[-1] == 0:
                self.position.close()

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        stats = Backtest(df, Slingshot, cash=cash, commission=commission, exclusive_orders=True).run()
    return {
        "Trades": int(stats["# Trades"]),
        "Win rate %": None if stats["Win Rate [%]"] != stats["Win Rate [%]"] else round(float(stats["Win Rate [%]"]), 1),
        "Return %": round(float(stats["Return [%]"]), 1),
        "Buy & hold %": round(float(stats["Buy & Hold Return [%]"]), 1),
        "Max drawdown %": round(float(stats["Max. Drawdown [%]"]), 1),
    }
