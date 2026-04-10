import asyncio
import time
from decimal import Decimal

from utils.json_utils import JsonUtils
from utils.logger import logger

class TaskRegistry:
    def __init__(self):
        self.tasks = {}  # 任务信息字典
        self.restart_limit = 3  # 每个任务最大重启次数

    def create_task(self, coro, name=None, *args, **kwargs):
        """
        创建异步任务
        :param coro: 协程函数
        :param name: 任务名称
        :param args: 协程函数位置参数
        :param kwargs: 协程函数关键字参数
        """
        task = asyncio.create_task(coro(*args, **kwargs))
        task_name = name or coro.__name__ + "_" + str(id(task))
        self.tasks[task_name] = {
            "task": task,
            "coro": coro,
            "args": args,
            "kwargs": kwargs,
            "start_time": time.time(),
            "restart_count": 0
        }
        logger.info(f"✅ 已启动异步任务: {task_name}")
        return task

    async def monitor(self, interval=10):
        """循环检查所有任务状态"""
        while True:
            await asyncio.sleep(interval)
            for name, info in list(self.tasks.items()):
                task = info["task"]
                if task.done():
                    exc = task.exception()
                    if exc:
                        logger.error(f"❌ 任务 {name} 崩溃: {exc}")
                        await self.restart_task(name)
                    else:
                        logger.warning(f"⚠️ 任务 {name} 已结束")
                        self.tasks.pop(name)
            logger.debug(f"任务监控中: {list(self.tasks.keys())}")


    async def restart_task(self, name):
        """重启指定任务"""
        info = self.tasks.get(name)
        if not info:
            logger.warning(f"无法重启任务 {name}: 信息不存在")
            return

        # 检查重启次数
        if info["restart_count"] >= self.restart_limit:
            logger.error(f"任务 {name} 达到最大重启次数，不再重启")
            self.tasks.pop(name)
            return

        # 增加重启次数
        info["restart_count"] += 1

        # 重新创建任务
        new_task = asyncio.create_task(info["coro"](*info["args"], **info["kwargs"]))
        info["task"] = new_task
        info["start_time"] = time.time()

        logger.info(f"🔄 已重启任务 {name} (重启次数: {info['restart_count']})")




    def restore_state(self,current_strategy_record):

        # 第三步 从数据库获取最新的参数，并设置为全局变量，方便后面程序使用,这里的数据要先筛选出是最新的网格数据
        grid_json = current_strategy_record.grid_parameters
        grid_parameters = JsonUtils.json_to_grid_params(grid_json)
        # 获取单个值
        globals.grid_min_price = grid_parameters.get("grid_min_price")
        globals.grid_max_price = grid_parameters.get("grid_max_price")
        globals.grid_prices = grid_parameters.get("grid_prices")
        globals.grid_count = grid_parameters.get("grid_count")
        globals.grid_prices_ratio = grid_parameters.get("grid_prices_ratio")

        globals.each_buy_amount = current_strategy_record.each_buy_amount
        globals.base_coin = current_strategy_record.base_coin
        globals.trade_coin = current_strategy_record.trade_coin
        globals.symbol = current_strategy_record.symbol
        globals.fee_rate = Decimal(current_strategy_record.fee_rate)

        symbol_order_rules = current_strategy_record.symbol_order_rules
        rules = JsonUtils.json_to_rules(symbol_order_rules)

        globals.min_qty = rules["lot_size"]["min_qty"]
        globals.max_qty = rules["lot_size"]["max_qty"]
        globals.step_size = rules["lot_size"]["step_size"]

        globals.min_price = rules["price_filter"]["min_price"]
        globals.max_price = rules["price_filter"]["max_price"]
        globals.tick_size = rules["price_filter"]["tick_size"]

        # 最小交易金额
        globals.min_notional = rules["min_notional"]
        globals.max_notional = rules["max_notional"]