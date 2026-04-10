import asyncio
from decimal import getcontext

from repositories.strategy_parameter_dao import StrategyParameterDAO
from services.account_manager import AccountManager
from services.coin_futures.coin_futures_check_params import CoinFuturesCheckParams
from services.coin_futures.coin_futures_initialize import CoinFuturesTradingOrder
from services.coin_futures.coin_futures_loop_trade import CoinFuturesLoopTrading

from strategy.strategy_factory import StrategyFactory
from strategy.base_strategy import TradingStrategy
from config import coin_futures_globals
from utils.general_utils import GeneralUtils
from utils.logger import logger
from utils.enums import *

getcontext().prec = 8

@StrategyFactory.register("coin_futures_grid_trading")
class CoinFuturesGridTradingBot(TradingStrategy):
    def __init__(self):

        # 初始化组件
        self.account_manager = AccountManager()
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.coin_futures_initialize = CoinFuturesTradingOrder()
        self.coin_futures_check_params = CoinFuturesCheckParams()
        self.coin_futures_loop_trading = CoinFuturesLoopTrading()

    async def check_strategy_params(self, strategy_params):
       return await self.coin_futures_check_params.check_params(strategy_params)

    async def init_strategy(self, strategy_params):
        # 策略第一步，获取策略对象
        current_strategy_record = await asyncio.to_thread(
            self.strategy_parameter_dao.get_latest_running_strategy, strategy_params.get("strategy_name")
        )

        # 第二步 输入账号名，初始化客户端
        coin_futures_globals.client = self.account_manager.init_client(current_strategy_record.account_name,
                                                                  current_strategy_record.strategy_name)

        coin_futures_globals.current_strategy_uid = current_strategy_record.strategy_uid
        coin_futures_globals.current_strategy_record = current_strategy_record


        logger.info("\n=== 开始初始化网格挂单 ===")
        await self.coin_futures_initialize.initial_setup()

        # 往数据库里插入时间字段不能是字符串格式的
        strategy_current_time = GeneralUtils.get_strategy_current_time()
        # 更新策略启动时间（同步方法用 to_thread 包装）
        await asyncio.to_thread(
            self.strategy_parameter_dao.update_by_uid,
            coin_futures_globals.current_strategy_uid,
            strategy_start_time=strategy_current_time,
            initialized=True
        )

    async def run_strategy(self, strategy_params):

        position_mode = strategy_params.get("position_mode")
        position_side = strategy_params.get("position_side")
        if position_mode in POSITION_MODE_HEDGE:
            coin_futures_globals.task_registry.create_task(
                self.coin_futures_loop_trading.loop_long,
                name="loop_long"
            )
            coin_futures_globals.task_registry.create_task(
                self.coin_futures_loop_trading.loop_short,
                name="loop_short"
            )
            coin_futures_globals.task_registry.create_task(
                self.coin_futures_loop_trading.loop_short,
                name="loop_short"
            )

        elif position_mode in POSITION_MODE_SINGLE and position_side == POSITION_SIDE_LONG:
            coin_futures_globals.task_registry.create_task(
                self.coin_futures_loop_trading.loop_long,
                name="loop_long"
            )
        elif position_mode in POSITION_MODE_SINGLE and position_side == POSITION_SIDE_SHORT:
            coin_futures_globals.task_registry.create_task(
                self.coin_futures_loop_trading.loop_short,
                name="loop_short"
            )
        coin_futures_globals.task_registry.create_task(coin_futures_globals.task_registry.monitor, name="task_monitor")

