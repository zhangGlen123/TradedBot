import traceback
from repositories.strategy_parameter_dao import StrategyParameterDAO
from services.futures.futures_restart_handler import FuturesRestartHandler

from strategy.strategy_factory import StrategyFactory
from utils.logger import logger
import time,random

class TradeBotManager:
    """交易机器人管理器"""

    def __init__(self):

        self.strategies = {}  # strategy_uid -> 实例
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.futures_restart_handler = FuturesRestartHandler()

    async def check_non_run_record(self,strategy_params_by_futures):
        current_strategy_record = self.strategy_parameter_dao.get_latest_active_running_strategy_uid()
        if current_strategy_record is None:
            await self.initialize_strategy(strategy_params_by_futures)
        else:
            await self.futures_restart_handler.recover_strategy(current_strategy_record)


    def generate_strategy_uid(self):
        ts = int(time.time() * 1000)
        rand = random.randint(1000, 9999)
        return f"S{ts}{rand}"  # S+毫秒时间戳+4位随机数

    async def initialize_strategy(self, strategy_params):
        """运行指定策略"""
        try:
            # 策略名称
            strategy_name = strategy_params.get("strategy_name")
            # 创建策略实例
            strategy_instance = StrategyFactory.create(strategy_name)

            # 检查策略参数
            strategy_uid = await strategy_instance.check_strategy_params(strategy_params)

            # 保存实例到字典
            self.strategies[strategy_uid] = strategy_instance

            logger.info(f"=== 异步启动策略 {strategy_name} [{strategy_uid}] ===")
            await strategy_instance.init_strategy(strategy_params)
            # 核心策略
            await strategy_instance.run_strategy(strategy_params)

        except Exception as e:
            logger.error(f"策略执行失败: {e}")
            logger.error(traceback.format_exc())
            raise


    def stop_all_strategies(self):
        """停止所有运行中的策略"""
        for uid, strategy in self.strategies.items():
            try:
                strategy.stop()
                logger.info(f"已停止策略 [{uid}]")
            except Exception as e:
                logger.error(f"停止策略 [{uid}] 出错: {e}")
