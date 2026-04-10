import time
from decimal import Decimal

from binance.cm_futures import CMFutures

from services.indicator_signals.fetcher_candlestick_data import CandlestickData
from utils.client_utils import ClientUtils
import pandas as pd
# import pandas_ta as ta
from ta.momentum import RSIIndicator
from datetime import datetime
import pytz
from dateutil import parser

client = CMFutures(key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H",
                   secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")

class RsiBatchData:
    def calculate_rsi(self,df,periods):
        pass

    def fetch_klines_all(self,symbol, interval, start_time, end_time):

        # 解析北京时间
        start_bj = self.parse_bj_time(start_time)
        end_bj = self.parse_bj_time(end_time)
        # 转 UTC
        start_utc = start_bj.astimezone(pytz.UTC)
        end_utc = end_bj.astimezone(pytz.UTC)

        # 转毫秒时间戳
        start_ms = int(start_utc.timestamp() * 1000)
        end_ms = int(end_utc.timestamp() * 1000)

        all_klines = []
        curr_start = start_ms
        while True:
            klines = client.klines(
                symbol,
                interval,
                limit=1000,
                startTime=start_ms,
                endTime=end_ms
            )
            # 没数据直接结束
            if not klines:
                break

            all_klines.extend(klines)
            # Binance K线结构：第 7 位是 close_time
            last_close_time = klines[-1][6]
            # 下一页从上一根 K 线 close_time + 1ms 开始
            curr_start = last_close_time + 1

            # 已经超过结束时间
            if curr_start >= end_ms:
                break

            # 防止触发限频（非常重要）
            time.sleep(0.1)

        return all_klines


    def parse_bj_time(self,time_input):
        bj_tz = pytz.timezone("Asia/Shanghai")
        # 1️⃣ 字符串 → datetime
        if isinstance(time_input, str):
            dt = parser.parse(time_input)
        elif isinstance(time_input, datetime):
            dt = time_input
        else:
            raise ValueError("start_time / end_time 必须是 str 或 datetime")

        # 2️⃣ 如果没有时区信息，当作北京时间
        if dt.tzinfo is None:
            dt = bj_tz.localize(dt)

        return dt


if __name__ == '__main__':

    symbol = "SOLUSD_PERP"
    interval = "1h"
    file_path = "klines.csv"

    rsi_batch_data = RsiBatchData()
    start_time = "2026-1-10:12:00:00"
    end_time = "2026-1-14:12:00:00"

    rsi_batch_data.fetch_klines_all(symbol, interval, start_time, end_time)

    candlestick_data = CandlestickData(client)
    kline_params = {
        'symbol': "SOLUSD_PERP",
        'interval': "1h",
        'start': "2026/01/01",
        'end': "2026/01/13"
    }

    candlestick_data.get_k_line_historical_data(kline_params)