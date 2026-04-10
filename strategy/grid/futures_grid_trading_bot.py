# 设置Decimal精度
import asyncio
from decimal import getcontext
from config import futures_globals
from repositories.strategy_parameter_dao import StrategyParameterDAO
from services.account_manager import AccountManager
from services.futures.futures_check_params import FuturesCheckParams
from services.futures.futures_funding_rate import FundingRate
from services.futures.futures_initialize import FuturesTradingOrder
from services.futures.futures_loop_trade import FuturesLoopTrading

from strategy.strategy_factory import StrategyFactory
from strategy.base_strategy import TradingStrategy
from utils.enums import *
from utils.general_utils import GeneralUtils
from utils.logger import logger


getcontext().prec = 8

@StrategyFactory.register("futures_grid_trading")
class FuturesGridTradingBot(TradingStrategy):

    def __init__(self):

        # 初始化组件
        self.account_manager = AccountManager()
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.futures_initialize = FuturesTradingOrder()
        self.futures_check_params = FuturesCheckParams()
        self.futures_loop_trading = FuturesLoopTrading()
        self.funding_rate = FundingRate()

    async def check_strategy_params(self, strategy_params):
       return await self.futures_check_params.check_params(strategy_params)


    async def init_strategy(self, strategy_params):
        # 策略第一步，获取策略对象
        current_strategy_record = await asyncio.to_thread(
            self.strategy_parameter_dao.get_latest_running_strategy, strategy_params.get("strategy_name")
        )

        # 第二步 输入账号名，初始化客户端
        futures_globals.client = self.account_manager.init_client(current_strategy_record.account_name,
                                                          current_strategy_record.strategy_name)

        futures_globals.current_strategy_uid = current_strategy_record.strategy_uid
        futures_globals.current_strategy_record = current_strategy_record

        # 策略启动时间
        # futures_globals.start_time = GeneralUtils.get_current_time()
        # logger.info(f"网格交易系统启动时间为：{futures_globals.start_time}")

        # 获取进场价格,这里可以先不要
        # trigger_price = strategy_params.get("trigger_price", Decimal(0))
        # logger.info(f"进场价格设置为{trigger_price}")
        # 达到限价开始，当市场价格低于设置的入场价格打印时间
        # self.investment_manager.wait_for_trigger_price(trigger_price, futures_globals.client, futures_globals.symbol)

        logger.info("\n=== 开始初始化网格挂单 ===")
        await self.futures_initialize.initial_setup()

        # 往数据库里插入时间字段不能是字符串格式的
        strategy_current_time = GeneralUtils.get_strategy_current_time()
        # 更新策略启动时间（同步方法用 to_thread 包装）
        await asyncio.to_thread(
            self.strategy_parameter_dao.update_by_uid,
            futures_globals.current_strategy_uid,
            strategy_start_time=strategy_current_time,
            initialized=True
        )

    async def run_strategy(self, strategy_params):

        position_mode = strategy_params.get("position_mode")
        position_side = strategy_params.get("position_side")
        if position_mode in POSITION_MODE_HEDGE:
            futures_globals.task_registry.create_task(
                self.futures_loop_trading.loop_long,
                name="loop_long"
            )
            futures_globals.task_registry.create_task(
                self.futures_loop_trading.loop_short,
                name="loop_short"
            )

        elif position_mode in POSITION_MODE_SINGLE and position_side == POSITION_SIDE_LONG:
            futures_globals.task_registry.create_task(
                self.futures_loop_trading.loop_long,
                name="loop_long"
            )
        elif position_mode in POSITION_MODE_SINGLE and position_side == POSITION_SIDE_SHORT:
            futures_globals.task_registry.create_task(
                self.futures_loop_trading.loop_short,
                name="loop_short"
            )

        futures_globals.task_registry.create_task(self.funding_rate.loop_short, name="loop_funding")
        futures_globals.task_registry.create_task(futures_globals.task_registry.monitor, name="task_monitor")


    def funding_rate_sub_scriber(self):
        pass
