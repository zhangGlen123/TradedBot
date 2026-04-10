from decimal import Decimal

from binance.cm_futures import CMFutures


from utils.client_utils import ClientUtils
import pandas as pd
# import pandas_ta as ta
from ta.momentum import RSIIndicator
from datetime import datetime
import pytz
from dateutil import parser


client = CMFutures(key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H",
                   secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")

class RsiSignal:



    def fetch_klines_df(self, symbol, interval, limit=1000):
        """
        获取 K 线并直接返回 DataFrame（Decimal 价格）
        """
        klines_data = client.klines(symbol, interval, limit=limit)

        columns = [
            "open_time",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "close_time",
            "base_asset_volume",
            "trade_count",
            "taker_buy_volume",
            "taker_buy_base_asset_volume",
            "ignore"
        ]

        df = pd.DataFrame(klines_data, columns=columns)

        decimal_cols = [
            "open", "high", "low", "close",
            "volume", "base_asset_volume",
            "taker_buy_volume", "taker_buy_base_asset_volume"
        ]

        for col in decimal_cols:
            df[col] = df[col].apply(lambda x: Decimal(x))

        df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
        df["close_time"] = pd.to_datetime(df["close_time"], unit="ms")

        df["open_time_utc"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
        df["open_time_local"] = (df["open_time_utc"].dt.tz_convert("Asia/Shanghai"))

        df["close_time_utc"] = pd.to_datetime(df["close_time"], unit="ms", utc=True)
        df["close_time_local"] = (df["close_time_utc"].dt.tz_convert("Asia/Shanghai"))

        return df

    def calculate_rsi(self, df, periods=None):
        """
        直接在 df 上计算 RSI
        """
        if periods is None:
            periods = [7, 14, 21]

        close_float = df["close"].apply(float)

        for period in periods:
            # df[f"rsi_{period}"] = ta.rsi(close_float, length=period)
            df[f"rsi_{period}"] = RSIIndicator(close=close_float, window=period).rsi()
        return df

    def cal_rsi_signal(self,df):
        pass

    def save_df_to_csv(self, df, file_path):
        """
        统一出口：任何指标算完都从这里写
        """
        df.to_csv(file_path, index=False)

    def fetch_calc_and_save(
            self,
            symbol,
            interval,
            file_path,
            periods=None,
            limit=1000
    ):
        """
        🔥 一步完成：获取 → 算 RSI → 保存
        """
        df = self.fetch_klines_df(symbol, interval, limit)
        df = self.calculate_rsi(df, periods)
        self.save_df_to_csv(df,file_path)
        return df


if __name__ == '__main__':
    rsi_signal = RsiSignal()
    symbol = "SOLUSD_PERP"
    interval = "1h"
    file_path="data/klines.csv"
    rsi_signal.fetch_calc_and_save(
        symbol,
        interval,
        file_path,
        periods=[7, 14, 21],
        limit=1000
    )



