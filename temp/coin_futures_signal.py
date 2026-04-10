import time
import numpy as np
import talib
import json
from datetime import datetime
from collections import deque
from binance.cm_futures import CMFutures
from binance.websocket.cm_futures.websocket_client import CMFuturesWebsocketClient

# ==========================================================
# 策略配置字典
# ==========================================================
STRATEGY_CONFIG = {
    "symbol": "solusd_perp",  # 交易对
    "interval": "1m",  # K线周期
    "rsi_period": 14,  # RSI周期
    "window_size": 500,  # 预热K线数量

    # 买入触发逻辑参数
    "buy_trigger_price": 80,  # 初始价格触发门限
    "price_callback_rate": 0.02,  # 价格从最低点回调比例 (2%)

    "rsi_buy_threshold": 30.0,  # RSI 进入超卖的门限
    "rsi_buy_callback_rate": 0.10,  # RSI 从最低点回调比例 (10%)

    # 策略开关
    "limit_rsi_max": True,  # 是否限定 RSI 必须在触发值(30)以下才有信号
    "order_qty": 1  # 下单张数
}


class ProTrailingStrategy_old:
    def __init__(self, config):
        self.conf = config
        self.client = CMFutures()
        self.close_prices = deque(maxlen=self.conf["window_size"])
        self.last_time = None
        self.has_position = False

        # --- 策略实时状态机 ---
        self.min_price = float('inf')
        self.buy_price_active = False  # 价格是否已进入警戒区

        self.last_confirmed_rsi = None
        self.min_rsi = float('inf')
        self.buy_rsi_active = False  # RSI 是否已进入警戒区

    def log(self, msg):
        now = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        print(f"[{now}] {msg}")

    def fetch_history(self):
        self.log(f"[*] 正在预热历史数据 ({self.conf['symbol']})...")
        try:
            klines = self.client.klines(self.conf["symbol"].upper(), self.conf["interval"],
                                        limit=self.conf["window_size"])
            for k in klines:
                self.close_prices.append(float(k[4]))
            self.last_time = klines[-1][0]
            # 计算初始收盘 RSI
            self.last_confirmed_rsi = talib.RSI(np.array(self.close_prices, dtype=np.float64), self.conf["rsi_period"])[
                -1]
            self.log(f"✅ 预热完成。当前价格: {self.close_prices[-1]} | 初始确收RSI: {self.last_confirmed_rsi:.2f}")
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
        is_closed = k['x']
        k_start_ts = k['t']

        # 1. 实时价格追踪 (每秒)
        if cur_price <= self.conf["buy_trigger_price"]:
            if not self.buy_price_active:
                self.log(f"🚩 价格跌破 {self.conf['buy_trigger_price']}，开启最低价追踪")
                self.buy_price_active = True
            if cur_price < self.min_price:
                self.min_price = cur_price

        # 2. RSI 追踪 (仅收盘)
        if is_closed:
            self.close_prices.append(cur_price)
            self.last_time = k_start_ts
            # 计算确收 RSI
            self.last_confirmed_rsi = talib.RSI(np.array(self.close_prices, dtype=np.float64), self.conf["rsi_period"])[
                -1]

            self.log(f"✨ K线收盘确认 | 价格: {cur_price} | RSI: {self.last_confirmed_rsi:.2f}")

            if self.last_confirmed_rsi <= self.conf["rsi_buy_threshold"]:
                if not self.buy_rsi_active:
                    self.log(f"🚩 RSI进入超卖 ({self.conf['rsi_buy_threshold']})，开始追踪最低RSI")
                    self.buy_rsi_active = True
                if self.last_confirmed_rsi < self.min_rsi:
                    self.min_rsi = self.last_confirmed_rsi

        # 3. 信号检测
        self.check_signals(cur_price)

    def check_signals(self, cur_price):
        if self.has_position: return

        # --- 价格条件判断 ---
        price_condition = False
        if self.buy_price_active and self.min_price != float('inf'):
            if cur_price > self.min_price * (1 + self.conf["price_callback_rate"]):
                price_condition = True

        # --- RSI 条件判断 ---
        rsi_condition = False
        if self.buy_rsi_active and self.min_rsi != float('inf'):
            # 条件 A: 必须超过回调比例
            callback_ok = self.last_confirmed_rsi > self.min_rsi * (1 + self.conf["rsi_buy_callback_rate"])

            # 条件 B: 是否限定在触发值(30)以下
            if self.conf["limit_rsi_max"]:
                range_ok = self.last_confirmed_rsi < self.conf["rsi_buy_threshold"]
            else:
                range_ok = True  # 不限定上限

            if callback_ok and range_ok:
                rsi_condition = True

        # --- 最终执行 ---
        if price_condition and rsi_condition:
            self.log(f"🚀🚀🚀 [策略触发买入] 🚀🚀🚀")
            self.log(f"原因: 价格从 {self.min_price} 反弹至 {cur_price}")
            self.log(f"原因: RSI 从 {self.min_rsi:.2f} 反弹至 {self.last_confirmed_rsi:.2f}")
            self.execute_order("BUY")
            self.reset_strategy_state()

    def execute_order(self, side):
        # 实际下单代码接入处
        self.log(f"🛒 发送 {side} 订单，数量: {self.conf['order_qty']}")
        self.has_position = (side == "BUY")

    def reset_strategy_state(self):
        self.min_price = float('inf')
        self.buy_price_active = False
        self.min_rsi = float('inf')
        self.buy_rsi_active = False

    def start(self):
        self.fetch_history()
        ws_client = CMFuturesWebsocketClient(
            on_message=self.on_message,
            on_open=lambda _: self.log("✅ WebSocket 连接成功")
        )
        ws_client.kline(symbol=self.conf["symbol"], interval=self.conf["interval"])


# if __name__ == "__main__":
#     strategy = ProTrailingStrategy(STRATEGY_CONFIG)
#     try:
#         strategy.start()
#         while True: time.sleep(1)
#     except KeyboardInterrupt:
#         print("\n停止")