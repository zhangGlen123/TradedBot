import time
import numpy as np
import talib
import json
import asyncio
import logging
from datetime import datetime
from collections import deque
from binance.cm_futures import CMFutures
from binance.websocket.cm_futures.websocket_client import CMFuturesWebsocketClient

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("4H_RSI_Strategy")


class ProTrailingStrategy:
    def __init__(self, config, trigger_event: asyncio.Event, loop: asyncio.AbstractEventLoop):
        self.conf = config
        self.trigger_event = trigger_event
        self.loop = loop

        # 币安币本位合约客户端
        self.client = CMFutures()

        # 存放已闭合的收盘价 (maxlen 设为 200+ 保证 RSI 计算精度与官网一致)
        self.close_prices = deque(maxlen=self.conf["window_size"])
        self.ws_client = None

        # --- 追踪状态机 ---
        self.min_price = float('inf')
        self.buy_price_active = False  # 价格是否跌破触发线

        self.min_rsi = float('inf')
        self.buy_rsi_active = False  # RSI 是否跌破触发线

    def log(self, msg):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"[{now}] {msg}")

    def fetch_history(self):
        """预热历史数据：获取 4 小时已闭合的 K 线"""
        symbol_upper = self.conf["symbol"].upper()
        self.log(f"[*] 正在从 API 预热 {symbol_upper} {self.conf['interval']} 历史数据...")

        try:
            # 获取最近的 K 线数据
            # 为了保证实时 RSI 准确，我们拉取 200 根已闭合的 K 线
            klines = self.client.klines(
                symbol_upper,
                self.conf["interval"],
                limit=self.conf["window_size"] + 1
            )

            # 过滤掉最后一根（因为最后一根是正在变动的）
            closed_klines = klines[:-1]
            for candle in closed_klines:
                # candle[4] 是收盘价
                self.close_prices.append(float(candle[4]))

            self.close_prices = [
                84.47, 83.73, 84.17, 83.0, 82.91, 83.2, 80.9,
                81.17, 79.61, 79.61, 79.18, 80.52, 80.68, 81.77,
                80.04, 77.52, 78.26, 78.93, 78.89
            ]

            last_close = self.close_prices[-1]
            self.log(f"✅ 预热完成。已缓存 {len(self.close_prices)} 根闭合 K 线。最近收盘价: {last_close}")
        except Exception as e:
            self.log(f"❌ 预热失败 (请检查网络或代理): {e}")

    def on_message(self, *args):
        """WebSocket 实时消息处理"""
        message = args[0] if len(args) == 1 else args[1]

        if isinstance(message, str):
            try:
                message = json.loads(message)
            except:
                return

        if 'k' not in message: return

        k = message['k']
        # cur_price = float(k['c'])  # 实时最新价
        cur_price = float(79.96)  # 实时最新价
        is_closed = k['x']  # 当前 4h K 线是否闭合

        # ==========================================
        # 1. 核心逻辑：实时 RSI 计算 (14+1 模式)
        # ==========================================
        # 这种方式保证了：前 14 根数据是固定的，第 15 根是当前跳动的价格
        temp_prices = list(self.close_prices)
        temp_prices.append(cur_price)

        if len(temp_prices) > self.conf["rsi_period"]:
            # 转为 numpy 计算 RSI
            np_prices = np.array(temp_prices, dtype=np.float64)
            rsi_values = talib.RSI(np_prices, timeperiod=self.conf["rsi_period"])
            live_rsi = rsi_values[-1]  # 得到当前基于 4H 序列的实时 RSI

            # ==========================================
            # 2. 价格 Trailing 逻辑
            # ==========================================
            if cur_price <= self.conf["buy_trigger_price"]:
                if not self.buy_price_active:
                    self.log(f"🚩 [价格触发] 进入警戒区 (当前:{cur_price} <= 触发:{self.conf['buy_trigger_price']})")
                    self.buy_price_active = True

                if cur_price < self.min_price:
                    self.min_price = cur_price

            # ==========================================
            # 3. RSI Trailing 逻辑
            # ==========================================
            if live_rsi <= self.conf["rsi_buy_threshold"]:
                if not self.buy_rsi_active:
                    self.log(
                        f"🚩 [RSI触发] 进入警戒区 (当前RSI:{live_rsi:.2f} <= 阈值:{self.conf['rsi_buy_threshold']})")
                    self.buy_rsi_active = True

                if live_rsi < self.min_rsi:
                    self.min_rsi = live_rsi

            # ==========================================
            # 4. 信号检测：双重反弹
            # ==========================================
            self.check_signals(cur_price, live_rsi)

            # 每隔一段时间打印一次状态（防止刷屏）
            if int(time.time()) % 10 == 0:
                self.log(
                    f"实时状态 | 价格:{cur_price} (最低:{self.min_price}) | RSI:{live_rsi:.2f} (最低:{self.min_rsi:.2f})")

        # ==========================================
        # 5. K 线闭合归档 (每 4 小时发生一次)
        # ==========================================
        if is_closed:
            self.close_prices.append(cur_price)
            self.log(f"🔔 4小时K线正式闭合！新的基准收盘价: {cur_price}")

    def check_signals(self, cur_price, live_rsi):
        # 价格从最低点反弹比例满足
        price_ok = False
        if self.buy_price_active and self.min_price != float('inf'):
            if cur_price > self.min_price * (1 + self.conf["price_callback_rate"]):
                price_ok = True

        # RSI 从最低点反弹比例满足
        rsi_ok = False
        if self.buy_rsi_active and self.min_rsi != float('inf'):
            # 注意：RSI 的反弹建议使用绝对值，这里按你要求的比例逻辑：
            if live_rsi > self.min_rsi * (1 + self.conf["rsi_buy_callback_rate"]):
                rsi_ok = True

        # 最终触发条件
        if price_ok and rsi_ok:
            self.log(f"🚀🚀🚀 [双重信号确认] 🚀🚀🚀")
            self.log(f"价格反弹: {self.min_price} -> {cur_price} (+{((cur_price / self.min_price) - 1) * 100:.2f}%)")
            self.log(f"RSI反弹: {self.min_rsi:.2f} -> {live_rsi:.2f}")

            # 通知异步执行器
            if self.loop and self.trigger_event:
                self.loop.call_soon_threadsafe(self.trigger_event.set)

            # 触发后重置状态机，等待下一次跌破触发价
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
            on_open=lambda _: self.log("✅ WebSocket 连接已开启"),
            on_error=lambda _, e: self.log(f"❌ WebSocket 错误: {e}"),
            on_close=lambda _: self.log("⚠️ WebSocket 连接已关闭")
        )
        # 订阅 4h K线
        self.ws_client.kline(symbol=self.conf["symbol"].lower(), interval=self.conf["interval"])

    def stop(self):
        if self.ws_client:
            self.ws_client.stop()
            self.log("程序已停止")


async def main():
    # --- 策略配置 ---
    config = {
        "symbol": "solusd_perp",  # 币安币本位合约代码
        "interval": "4h",  # 4小时周期
        "rsi_period": 14,  # RSI 计算周期
        "window_size": 200,  # 历史数据缓存长度 (为了 RSI 精度，建议至少200)

        "buy_trigger_price": 130.0,  # [价格触发] 跌破此价开始追踪
        "price_callback_rate": 0.005,  # [价格反弹] 最低价回升 0.5%

        "rsi_buy_threshold": 35.0,  # [RSI触发] RSI低于此值开始追踪
        "rsi_buy_callback_rate": 0.05,  # [RSI反弹] RSI从最低点回升 5%
    }

    loop = asyncio.get_running_loop()
    trigger_event = asyncio.Event()

    # 初始化策略
    strategy = ProTrailingStrategy(config, trigger_event, loop)

    # 异步下单执行器
    async def trade_executor():
        print("[System] 交易执行器就绪...")
        while True:
            await trigger_event.wait()
            print("\n" + "!" * 30)
            print(f"信号触发！执行时间: {datetime.now()}")
            print("这里放置你的下单 API 调用: client.new_order(...)")
            print("!" * 30 + "\n")
            trigger_event.clear()

    try:
        strategy.start()
        await trade_executor()
    except KeyboardInterrupt:
        print("\n[System] 用户退出...")
    finally:
        strategy.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass