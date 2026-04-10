import time
import numpy as np
import talib
import json
from datetime import datetime
from collections import deque
from binance.cm_futures import CMFutures
from binance.websocket.cm_futures.websocket_client import CMFuturesWebsocketClient
import asyncio
from utils.logger import logger
# import logging
#
# # 配置日志
# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger("Strategy")


class ProTrailingStrategy:
    def __init__(self, config, trigger_event: asyncio.Event, loop: asyncio.AbstractEventLoop):
        self.conf = config
        self.trigger_event = trigger_event
        self.loop = loop

        self.client = CMFutures()
        # 初始长度由 window_size 决定
        self.close_prices = deque(maxlen=self.conf["window_size"])
        self.ws_client = None

        # --- 追踪状态机 ---
        self.min_price = float('inf')
        self.buy_price_active = False
        self.min_rsi = float('inf')
        self.buy_rsi_active = False

    def log(self, msg):
        now = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        print(f"[{now}] {msg}")

    def fetch_history(self):
        """预热历史数据：包含最后一根实时K线"""
        self.log(f"[*] 开始高精度预热 ({self.conf['symbol']})...")
        try:
            # 拉取历史K线，包含最后一根正在跑的
            klines = self.client.klines(
                self.conf["symbol"].upper(),
                self.conf["interval"],
                limit=self.conf["window_size"]
            )

            # 全部存入 deque，此时 len(self.close_prices) == window_size
            for candle in klines:
                self.close_prices.append(float(candle[4]))

            self.log(f"✅ 预热完成。已存入 {len(self.close_prices)} 条数据（含当前实时价占位）。")
        except Exception as e:
            self.log(f"❌ 预热失败: {e}")

    def on_message(self, *args):
        message = args[0] if len(args) == 1 else args[1]
        if isinstance(message, str):
            try:
                message = json.loads(message)
            except:
                return
        if 'k' not in message: return

        k = message['k']
        cur_price = float(k['c'])
        # cur_price = float(79.96)
        is_closed = k['x']

        # ==========================================
        # 1. 实时 RSI 计算逻辑 (替换末尾元素)
        # ==========================================
        # 复制当前的 deque 序列
        temp_prices = list(self.close_prices)

        # 核心修改：替换最后一位，而不是 append
        # 这样数组长度始终保持 window_size，且最后一位随现价波动
        temp_prices[-1] = cur_price

        # 计算 RSI
        np_prices = np.array(temp_prices, dtype=np.float64)
        rsi_values = talib.RSI(np_prices, timeperiod=self.conf["rsi_period"])
        live_rsi = rsi_values[-1]

        # ==========================================
        # 2. 价格 & RSI Trailing 逻辑 (实时)
        # ==========================================
        # 价格追踪
        if cur_price <= self.conf["buy_trigger_price"]:
            self.buy_price_active = True
            # if not self.buy_price_active:
            #     self.log(f"🚩 [价格区] 进入警戒 (当前:{cur_price} <= 触发:{self.conf['buy_trigger_price']})")
            #     self.buy_price_active = True
            # if cur_price < self.min_price:
            #     self.min_price = cur_price

        # RSI 追踪
        if live_rsi <= self.conf["rsi_buy_threshold"]:
            if not self.buy_rsi_active:
                self.log(f"🚩 [RSI区] 进入警戒 (当前:{live_rsi:.2f} <= 触发:{self.conf['rsi_buy_threshold']})")
                self.buy_rsi_active = True
            if live_rsi < self.min_rsi:
                self.min_rsi = live_rsi

        # 信号检测
        self.check_signals(cur_price, live_rsi)

        # ==========================================
        # 3. K线闭合持久化逻辑
        # ==========================================
        if is_closed:
            # 第一步：把当前价格作为本根K线的最终结果存入最后一位
            self.close_prices[-1] = cur_price

            # 第二步：新增一个元素作为“下一根K线”的占位符（由于有 maxlen，它会挤掉最老的一个）
            # 下一个 tick 进来时，会通过 temp_prices[-1] = cur_price 再次更新这个位置
            self.close_prices.append(cur_price)

            self.log(f"✨ 4H K线确收 | 最终收盘价:{cur_price} | RSI:{live_rsi:.2f}")

    def check_signals(self, cur_price, live_rsi):
        # price_ok = (self.buy_price_active and
        #             cur_price > self.min_price * (1 + self.conf["price_callback_rate"]))
        price_ok = self.buy_price_active

        rsi_ok = (self.buy_rsi_active and
                  live_rsi > self.min_rsi * (1 + self.conf["rsi_buy_callback_rate"]))

        if price_ok and rsi_ok:
            self.log(f"🚀🚀🚀 [双重信号满足] 🚀🚀🚀")
            self.log(f"价格反弹: {self.min_price} -> {cur_price} | RSI反弹: {self.min_rsi:.2f} -> {live_rsi:.2f}")

            if self.loop and self.trigger_event:
                self.loop.call_soon_threadsafe(self.trigger_event.set)

            self.reset_all_state()

    def reset_all_state(self):
        self.min_price = float('inf')
        self.buy_price_active = False
        self.min_rsi = float('inf')
        self.buy_rsi_active = False

    def start(self):
        self.fetch_history()
        self.ws_client = CMFuturesWebsocketClient(
            on_message=self.on_message,
            on_open=lambda _: self.log("✅ WebSocket 连接成功"),
            on_error=lambda _, e: self.log(f"❌ WebSocket 错误: {e}"),
            on_close=lambda _: self.log("⚠️ WebSocket 连接关闭")
        )
        self.ws_client.kline(symbol=self.conf["symbol"].lower(), interval=self.conf["interval"])

    def stop(self):
        if self.ws_client:
            self.ws_client.stop()


# async def main():
#     strategy_config = {
#         "symbol": "solusd_perp",
#         "interval": "4h",  # 设置为4小时
#         "rsi_period": 14,
#         "window_size": 200,
#         "buy_trigger_price": 150.0,
#         "price_callback_rate": 0.005,
#         "rsi_buy_threshold": 35.0,
#         "rsi_buy_callback_rate": 0.02,
#     }
#
#     loop = asyncio.get_running_loop()
#     trigger_event = asyncio.Event()
#     strategy = ProTrailingStrategy(strategy_config, trigger_event, loop)
#
#     async def trade_executor():
#         print("[System] 交易执行器已启动...")
#         while True:
#             await trigger_event.wait()
#             print(f"\n[{datetime.now()}] 💰 模拟下单操作成功！")
#             trigger_event.clear()
#
#     try:
#         strategy.start()
#         await trade_executor()
#     except KeyboardInterrupt:
#         pass
#     finally:
#         strategy.stop()
#
#
# if __name__ == "__main__":
#     asyncio.run(main())