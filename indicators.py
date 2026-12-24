"""Indicators implemented with pandas/numpy only (no TA library needed)."""
import numpy as np
import pandas as pd


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def macd_hist(close, fast=12, slow=26, sig=9):
    line = ema(close, fast) - ema(close, slow)
    return line - ema(line, sig)


def atr(df, n=14):
    pc = df["Close"].shift()
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - pc).abs(), (df["Low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def force_index(df, n=2):
    return ema(df["Close"].diff() * df["Volume"], n)


def smoothed_heiken_ashi(df, n=10):
    """Approximation of 'Smoothed Heiken Ashi Candles V1': smooth OHLC, build
    Heiken Ashi candles, smooth them again. The original TradingView script
    is not reproduced in the PDF, so treat this as an approximation and
    confirm on a chart."""
    o, h, l, c = (ema(df[k], n) for k in ("Open", "High", "Low", "Close"))
    ha_c = (o + h + l + c) / 4
    ha_o = np.empty(len(df))
    ha_o[0] = (o.iloc[0] + c.iloc[0]) / 2
    for i in range(1, len(df)):
        ha_o[i] = (ha_o[i - 1] + ha_c.iloc[i - 1]) / 2
    ha_o = pd.Series(ha_o, index=df.index)
    ha_h = pd.concat([h, ha_o, ha_c], axis=1).max(axis=1)
    ha_l = pd.concat([l, ha_o, ha_c], axis=1).min(axis=1)
    out = pd.DataFrame({"open": ha_o, "high": ha_h, "low": ha_l, "close": ha_c})
    out = out.apply(lambda s: ema(s, n))
    out["green"] = out["close"] > out["open"]
    return out


def impulse(close, n=13):
    """Elder's Impulse system: 'green', 'red' or 'blue' per bar."""
    e = ema(close, n).diff()
    m = macd_hist(close).diff()
    color = np.where((e > 0) & (m > 0), "green", np.where((e < 0) & (m < 0), "red", "blue"))
    return pd.Series(color, index=close.index)


def weekly(df):
    return df.resample("W-FRI").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    ).dropna()


def channel(df, n=22, lookback=100, coverage=0.95):
    """Elder channel: EMA +/- a fixed % holding ~95% of recent bars."""
    e = ema(df["Close"], n)
    dev = ((df["Close"] - e).abs() / e).tail(lookback).quantile(coverage)
    return e * (1 - dev), e * (1 + dev)


def supertrend(df, n=10, mult=3.0):
    """Supertrend (ATR bands that flip with the trend). Returns (line, bullish) series.
    Uses only data up to each bar, so it is safe to use in a backtest."""
    hl2 = (df["High"] + df["Low"]) / 2
    a = atr(df, n)
    up, dn = (hl2 + mult * a).values, (hl2 - mult * a).values
    c = df["Close"].values
    m = len(c)
    fu, fd = up.copy(), dn.copy()
    line = np.full(m, np.nan)
    bull = np.zeros(m, dtype=bool)
    for i in range(1, m):
        if not np.isfinite(up[i]) or not np.isfinite(fu[i - 1]):
            continue
        fu[i] = up[i] if (up[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fd[i] = dn[i] if (dn[i] > fd[i - 1] or c[i - 1] < fd[i - 1]) else fd[i - 1]
        if line[i - 1] == fu[i - 1] or np.isnan(line[i - 1]):
            bull[i] = c[i] > fu[i]
        else:
            bull[i] = not (c[i] < fd[i])
        line[i] = fd[i] if bull[i] else fu[i]
    return pd.Series(line, df.index), pd.Series(bull, df.index)
