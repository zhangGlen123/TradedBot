import time
import numpy as np
import talib
import json
from datetime import datetime
from collections import deque
from binance.cm_futures import CMFutures
from binance.websocket.cm_futures.websocket_client import CMFuturesWebsocketClient

# --- 配置参数 ---
SYMBOL = "solusd_perp"
INTERVAL = "1m"  # 验证精度建议用 1m，对比最快
RSI_PERIOD = 14
WINDOW_SIZE = 500  # 增加到500条，以消除RSI算法的初始化误差
RSI_OVERSOLD = 30
RSI_OVERBOUGHT = 70


class CoinMHighPrecisionStrategy:
    def __init__(self):
        # 初始化客户端 (如需下单请填入 Key)
        self.client = CMFutures()
        # 存放已闭合的收盘价
        self.close_prices = deque(maxlen=WINDOW_SIZE)
        self.last_time = None  # 上一根闭合K线的开盘时间
        self.has_position = False

    def get_time_str(self, ts=None):
        """格式化时间输出"""
        dt = datetime.fromtimestamp(ts / 1000) if ts else datetime.now()
        return dt.strftime('%H:%M:%S.%f')[:-3]

    def fetch_history(self):
        """从 REST API 获取 500 条数据进行极致预热"""
        now = self.get_time_str()
        print(f"[{now}] [*] 正在拉取 500 条历史数据进行高精度预热...")
        try:
            # 获取最近的 500 条 K 线
            klines = self.client.klines(SYMBOL.upper(), INTERVAL, limit=WINDOW_SIZE)
            for k in klines:
                self.close_prices.append(float(k[4]))  # 存入收盘价

            self.last_time = klines[-1][0]
            print(f"[{self.get_time_str()}] ✅ 预热完成。当前最新K线时间点: {self.get_time_str(self.last_time)}")
        except Exception as e:
            print(f"[{self.get_time_str()}] ❌ 预热获取失败: {e}")

    def calculate_rsi(self, price_list):
        """使用 float64 确保计算精度"""
        if len(price_list) < RSI_PERIOD + 1:
            return None
        # 转换为 numpy 高精度数组
        np_prices = np.array(price_list, dtype=np.float64)
        rsi_values = talib.RSI(np_prices, timeperiod=RSI_PERIOD)
        return rsi_values[-1]

    def on_message(self, *args):
        # 兼容处理回调参数
        message = args[0] if len(args) == 1 else args[1]

        # 过滤非K线数据
        if isinstance(message, str):
            try:
                message = json.loads(message)
            except:
                return
        if 'k' not in message: return

        k = message['k']
        is_closed = k['x']
        current_close = float(k['c'])
        kline_start_ts = k['t']  # 毫秒时间戳

        # --- 精度对齐核心逻辑 ---
        # 构造临时序列用于计算实时 RSI
        temp_prices = list(self.close_prices)

        if kline_start_ts == self.last_time:
            # 还在当前的这根K线里，更新最后一个值（实时价）
            temp_prices[-1] = current_close
        elif kline_start_ts > self.last_time:
            # 新的一根K线开始了（由于还没闭合，所以 append 进去算实时 RSI）
            temp_prices.append(current_close)

        # 计算当前 RSI
        rsi = self.calculate_rsi(temp_prices)

        # 打印验证信息
        local_now = self.get_time_str()
        k_time = self.get_time_str(kline_start_ts)
        status = "[已收盘]" if is_closed else "[未收盘]"

        # 打印：本地时间 | K线时间 | 价格 | RSI(保留4位) | 状态
        print(f"[{local_now}] K线:{k_time} | 价:{current_close:<9} | RSI:{rsi if rsi else 0:.4f} {status}")

        # --- K线闭合时的处理 ---
        if is_closed:
            # 只有在真正收盘时，才把价格永久存入 deque
            if kline_start_ts == self.last_time:
                # 这种情况通常是重复收到了最后一次推送
                self.close_prices[-1] = current_close
            else:
                # 检查是否存在数据跳变（比如中间丢了K线）
                interval_ms = 60000 if INTERVAL == "1m" else 900000  # 15m = 900000ms
                if self.last_time and (kline_start_ts - self.last_time) > interval_ms:
                    print(f"⚠️ 检测到时间不连续！缺口: {(kline_start_ts - self.last_time) / 1000}秒")

                self.close_prices.append(current_close)
                self.last_time = kline_start_ts

            # 收盘后执行信号检查
            self.check_signal(rsi, current_close)

    def check_signal(self, rsi, price):
        if rsi is None: return
        if rsi < RSI_OVERSOLD and not self.has_position:
            print(f">>> 🚀 信号触发: BUY @ {price} (RSI: {rsi:.4f})")
            self.has_position = True
        elif rsi > RSI_OVERBOUGHT and self.has_position:
            print(f">>> 💰 信号触发: SELL @ {price} (RSI: {rsi:.4f})")
            self.has_position = False

    def start(self):
        self.fetch_history()
        print(f"[{self.get_time_str()}] [*] 启动 WebSocket 监听 {SYMBOL}...")

        ws_client = CMFuturesWebsocketClient(
            on_message=self.on_message,
            on_open=lambda _: print(f"[{self.get_time_str()}] ✅ [WebSocket] 连接成功"),
            on_error=lambda _, e: print(f"[{self.get_time_str()}] ❌ [Error] {e}"),
            on_close=lambda _: print(f"[{self.get_time_str()}] ⚠️ [Closed] 连接关闭")
        )
        # 订阅
        ws_client.kline(symbol=SYMBOL.lower(), interval=INTERVAL)


if __name__ == "__main__":
    strategy = CoinMHighPrecisionStrategy()
    try:
        strategy.start()
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[!] 程序已由用户手动停止")