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
        # 存放已闭合的收盘价 (不包含当前正在跑的这根)
        self.close_prices = deque(maxlen=self.conf["window_size"])
        self.ws_client = None
        self.last_closed_time = None  # 记录最后一根闭合K线的开始时间

        # --- 追踪状态机 ---
        self.min_price = float('inf')
        self.buy_price_active = False  # 价格是否跌破触发线

        self.min_rsi = float('inf')
        self.buy_rsi_active = False  # RSI是否跌破触发线

    def log(self, msg):
        now = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        print(f"[{now}] {msg}")

    def fetch_history(self):
        """预热历史数据，确保计算精度"""
        logger.info(f"[*] 开始高精度预热 ({self.conf['symbol']})...")
        try:
            # 拉取历史K线
            klines = self.client.klines(
                self.conf["symbol"].upper(),
                self.conf["interval"],
                limit=self.conf["window_size"]
            )

            # 这里的逻辑很关键：
            # 最后一根 klines[-1] 如果没闭合，我们只存入前 N-1 根
            # 但为了简化且保证一致性，我们存入所有已闭合的部分
            for i in range(len(klines) - 1):
                self.close_prices.append(float(klines[i][4]))

            # 记录最后一根闭合K线的时间
            self.last_closed_time = klines[-2][0]

            # 拿到最近的一个价格作为初始参考
            last_price = float(klines[-1][4])

            logger.info(f"✅ 预热完成。已存入 {len(self.close_prices)} 条历史闭合数据。")
        except Exception as e:
            logger.info(f"❌ 预热失败: {e}")

    def on_message(self, *args):
        # 兼容处理回调参数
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
        k_start_ts = k['t']  # 柱子的起始时间

        # ==========================================
        # 1. 实时 RSI 计算逻辑 (核心改进)
        # ==========================================
        # 永远用 [历史闭合序列] + [当前最新价格] 来计算
        temp_prices = list(self.close_prices)

        temp_prices.append(cur_price)

        # 确保数据量足够计算 RSI
        if len(temp_prices) <= self.conf["rsi_period"]:
            return

        # 使用 float64 保证与官网精度一致
        np_prices = np.array(temp_prices, dtype=np.float64)
        rsi_values = talib.RSI(np_prices, timeperiod=self.conf["rsi_period"])
        live_rsi = rsi_values[-1]

        # ==========================================
        # 2. 价格 Trailing 逻辑 (实时)
        # ==========================================
        if cur_price <= self.conf["buy_trigger_price"]:
            if not self.buy_price_active:
                logger.info(f"🚩 [价格区] 进入警戒 (当前:{cur_price} <= 触发:{self.conf['buy_trigger_price']})")
                self.buy_price_active = True

            if cur_price < self.min_price:
                self.min_price = cur_price
        else:
            # 如果价格回升到触发价以上，且从未触发信号，则重置价格极值（可选逻辑，根据策略定）
            if self.buy_price_active and not is_closed:
                # 这里保持 active，直到 K 线确收或者满足反弹条件
                pass

        # ==========================================
        # 3. RSI Trailing 逻辑 (实时)
        # ==========================================
        if live_rsi <= self.conf["rsi_buy_threshold"]:
            if not self.buy_rsi_active:
                logger.info(f"🚩 [RSI区] 进入警戒 (当前:{live_rsi:.2f} <= 触发:{self.conf['rsi_buy_threshold']})")
                self.buy_rsi_active = True

            if live_rsi < self.min_rsi:
                self.min_rsi = live_rsi

        # ==========================================
        # 4. 信号检测
        # ==========================================
        self.check_signals(cur_price, live_rsi, is_closed)

        # ==========================================
        # 5. K线闭合持久化 (最后处理)
        # ==========================================
        if is_closed:
            # 只有在闭合时，才把价格放入 deque，供下一分钟使用
            self.close_prices.append(cur_price)
            self.last_closed_time = k_start_ts
            logger.info(
                f"✨ K线确收 | 时间:{datetime.fromtimestamp(k_start_ts / 1000).strftime('%H:%M')} | 价格:{cur_price} | RSI:{live_rsi:.2f}")

    def check_signals(self, cur_price, live_rsi, is_closed):
        # 价格反弹判断
        price_ok = False
        if self.buy_price_active and self.min_price != float('inf'):
            if cur_price > self.min_price * (1 + self.conf["price_callback_rate"]):
                price_ok = True

        # RSI 反弹判断
        rsi_ok = False
        if self.buy_rsi_active and self.min_rsi != float('inf'):
            # 条件：1. 从最低点回调 2. 依然处于低位（或者根据需求设定）
            if live_rsi > self.min_rsi * (1 + self.conf["rsi_buy_callback_rate"]):
                rsi_ok = True

        # 最终触发
        if price_ok and rsi_ok:
            logger.info(f"🚀🚀🚀 [双重信号满足] 🚀🚀🚀")
            logger.info(f"价格反弹: {self.min_price} -> {cur_price} (+{((cur_price / self.min_price) - 1) * 100:.2f}%)")
            logger.info(f"RSI反弹: {self.min_rsi:.2f} -> {live_rsi:.2f}")

            # 通知异步 Event
            if self.loop and self.trigger_event:
                self.loop.call_soon_threadsafe(self.trigger_event.set)

            # 触发后重置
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
            on_open=lambda _: logger.info("✅ WebSocket 连接成功"),
            on_error=lambda _, e: logger.info(f"❌ WebSocket 错误: {e}"),
            on_close=lambda _: logger.info("⚠️ WebSocket 连接关闭")
        )
        self.ws_client.kline(symbol=self.conf["symbol"].lower(), interval=self.conf["interval"])

    def stop(self):
        if self.ws_client:
            self.ws_client.stop()
            logger.info("停止信号监控")


async def main():
    # 1. 策略配置
    # 注意：为了测试能触发，buy_trigger_price 建议设置为当前价格上方，或者先观察 log 输出
    strategy_config = {
        "symbol": "solusd_perp",  # 币安币本位合约代码 (例如 solusd_perp)
        "interval": "1m",  # K线周期
        "rsi_period": 14,  # RSI 周期
        "window_size": 200,  # 历史数据缓存长度
        "buy_trigger_price": 250.0,  # 触发价格 (测试时请根据当前市价修改)
        "price_callback_rate": 0.001,  # 价格反弹比例 (0.1% 为了测试方便触发)
        "rsi_buy_threshold": 40.0,  # RSI 触发阈值 (测试建议设高点，如40-50)
        "rsi_buy_callback_rate": 0.01,  # RSI 反弹比例 (1%)
    }

    # 2. 获取事件循环和触发事件
    loop = asyncio.get_running_loop()
    trigger_event = asyncio.Event()

    # 3. 实例化策略
    strategy = ProTrailingStrategy(strategy_config, trigger_event, loop)

    # 4. 模拟交易执行器
    async def trade_executor():
        print("[System] 交易执行器已启动，等待信号...")
        while True:
            # 等待策略设置信号
            await trigger_event.wait()

            print("\n" + "=" * 50)
            print(f"[{datetime.now()}] 💰 收到买入信号！执行模拟下单操作...")
            print("=" * 50 + "\n")

            # 这里可以调用真正的下单 API
            # self.client.new_order(...)

            # 清除信号，准备接收下一个
            trigger_event.clear()

    # 5. 启动策略和执行器
    try:
        # 启动策略（内部会开启 WebSoket 线程）
        strategy.start()

        # 运行交易执行器任务
        await trade_executor()

    except asyncio.CancelledError:
        pass
    except KeyboardInterrupt:
        print("\n[System] 正在停止程序...")
    finally:
        strategy.stop()
        print("[System] 已安全退出")


if __name__ == "__main__":
    # 使用 asyncio.run 启动异步主函数
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
