import json
import websocket
import threading
import time
from datetime import datetime

class FundingRateSubscriber:
    def __init__(self, symbol="SOLUSDT"):
        self.symbol = symbol.lower()
        self.ws = None
        self.on_update = None
        self._stop = False
        self._reconnect_delay = 1   # 初始重连等待秒数

    def _on_message(self, ws, message):
        try:
            data = json.loads(message)
        except Exception:
            return

        if data.get("e") != "markPriceUpdate":
            return

        funding_rate = float(data["r"])
        mark_price = float(data["p"])
        next_funding_time = int(data["T"])

        info = {
            "symbol": data["s"],
            "funding_rate": funding_rate,
            "mark_price": mark_price,
            "next_funding_time": datetime.fromtimestamp(next_funding_time / 1000),
            "event_time": datetime.fromtimestamp(data["E"] / 1000),
        }

        # 回调保护
        if self.on_update:
            try:
                self.on_update(info)
            except Exception as e:
                print("[Callback Error]:", e)

    def _on_open(self, ws):
        print(f"[WebSocket] 已连接，订阅资金费率: {self.symbol.upper()}")
        self._reconnect_delay = 1  # 成功连接后重置重连延迟

    def _on_close(self, ws, *args):
        print("[WebSocket] 连接已断开")

        if not self._stop:
            # 自动重连
            delay = self._reconnect_delay
            print(f"[WebSocket] {delay} 秒后尝试重连...")
            time.sleep(delay)

            # 增加指数退避，但限制最大 60s
            self._reconnect_delay = min(self._reconnect_delay * 2, 60)

            self._connect()

    def _on_error(self, ws, error):
        print("[WebSocket Error]:", error)

    def _connect(self):
        url = f"wss://fstream.binance.com/ws/{self.symbol}@markPrice"

        self.ws = websocket.WebSocketApp(
            url,
            on_message=self._on_message,
            on_open=self._on_open,
            on_close=self._on_close,
            on_error=self._on_error,
        )

        # 使用心跳保持连接（避免币安 30 分钟断开）
        self.ws.run_forever(
            ping_interval=20,
            ping_timeout=10,
            reconnect=False  # 我们自己实现自动重连
        )

    def start(self, on_update=None):
        """启动订阅资金费率"""
        self.on_update = on_update
        self._stop = False

        print("[WebSocket] 正在连接...")

        thread = threading.Thread(target=self._connect, daemon=True)
        thread.start()

    def stop(self):
        print("[WebSocket] 正在关闭...")
        self._stop = True
        if self.ws:
            try:
                self.ws.close()
            except:
                pass


# ==============================
# 示例使用
# ==============================
if __name__ == "__main__":

    def print_info(info):
        print(f"[{info['event_time']}] {info['symbol']} 资金费率: {info['funding_rate']}  标记价格: {info['mark_price']}")

    sub = FundingRateSubscriber("SOLUSDT")
    sub.start(on_update=print_info)

    print("运行中，按 Ctrl+C 退出\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        sub.stop()
        print("已退出")
