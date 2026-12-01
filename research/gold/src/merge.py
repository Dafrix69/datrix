"""Merge weekly chunks into one parquet, drop duplicates, print a summary."""
import glob
import os
import pandas as pd

D = os.path.expanduser("~/Data/tws_gold/XAUUSD_1min_MIDPOINT")
df = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{D}/chunks/*.parquet"))], ignore_index=True)
df = df.drop_duplicates("ts").sort_values("ts").reset_index(drop=True)
df.to_parquet(f"{D}/XAUUSD_1min.parquet", index=False)
days = df.ts.dt.date.nunique()
print(len(df), "bars,", days, "days,", df.ts.min(), "->", df.ts.max())
print("bars/day median", df.groupby(df.ts.dt.date).size().median())
print("bad OHLC", ((df.high < df[["open", "close"]].max(axis=1)) | (df.low > df[["open", "close"]].min(axis=1))).sum())
