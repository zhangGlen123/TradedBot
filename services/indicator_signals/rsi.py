from decimal import Decimal

from binance.cm_futures import CMFutures

from utils.client_utils import ClientUtils
import pandas as pd
# import pandas_ta as ta
from ta.momentum import RSIIndicator


client = CMFutures(key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H",
                   secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")

class Rsi:
    def get_rsi_data(self,symbol,interval):
        # client = ClientUtils.create_client()
        klines_data = client.klines(symbol,interval)

        print(klines_data)
        return klines_data


    def save_klines_to_csv(self,klines_data, file_path):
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

        # 类型转换（非常重要）
        float_cols = [
            "open", "high", "low", "close",
            "volume", "base_asset_volume",
            "taker_buy_volume", "taker_buy_base_asset_volume"
        ]
        # # 需要 Decimal 的字段 不需要这么高的精度，float已经够用了，而且通用库里都是用float
        # decimal_cols = [
        #     "open", "high", "low", "close",
        #     "volume", "base_asset_volume",
        #     "taker_buy_volume", "taker_buy_base_asset_volume"
        # ]
        # 字符串 → Decimal（保留原始有效小数位）
        # for col in decimal_cols:
        #     df[col] = df[col].apply(lambda x: Decimal(x))

        df[float_cols] = df[float_cols].astype(float)

        df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
        df["close_time"] = pd.to_datetime(df["close_time"], unit="ms")

        df.to_csv(file_path, index=False)
        return df  # 🔥 关键：返回 DataFrame