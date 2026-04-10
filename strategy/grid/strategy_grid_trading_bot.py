import asyncio

from decimal import getcontext, Decimal

from repositories.strategy_parameter_dao import StrategyParameterDAO
from services.account_manager import AccountManager
from services.investment_manager import InvestmentManager
from services.spot.spot_check_params import SpotCheckParams
from services.spot.spot_loop_trading import SpotLoopTrade
from services.spot.spot_trading_order import TradingOrder

from strategy.strategy_factory import StrategyFactory
from strategy.base_strategy import TradingStrategy
from utils.logger import logger

from utils.general_utils import GeneralUtils
from config import spot_globals

# 设置Decimal精度
getcontext().prec = 8

@StrategyFactory.register("grid_trading")
class GridTradingBot(TradingStrategy):
    def __init__(self):

        # 初始化组件
        self.account_manager = AccountManager()
        self.spot_check_params = SpotCheckParams()

        self.investment_manager = InvestmentManager()

        self.spot_loop_trade = SpotLoopTrade()

        self.trade_order = TradingOrder()

        self.strategy_parameter_dao = StrategyParameterDAO()


    async def check_strategy_params(self,strategy_params):
        return await self.spot_check_params.check_params(strategy_params)
        

    async def init_strategy(self,strategy_params):
        # 策略第一步，获取策略对象
        current_strategy_record = await asyncio.to_thread(
            self.strategy_parameter_dao.get_latest_running_strategy, strategy_params.get("strategy_name")
        )
        # 第二步 输入账号名，初始化客户端
        spot_globals.client = self.account_manager.init_client(current_strategy_record.account_name,
                                                          current_strategy_record.strategy_name)

        spot_globals.current_strategy_uid = current_strategy_record.strategy_uid
        spot_globals.current_strategy_record = current_strategy_record

        # TODO 策略启动时间 还有存在的必要吗？
        # spot_globals.start_time = GeneralUtils.get_current_time()
        # logger.info(f"网格交易系统启动时间为：{spot_globals.start_time}")

        # 获取进场价格
        trigger_price = strategy_params.get("trigger_price", Decimal(0))
        logger.info(f"进场价格设置为{trigger_price}")
        # 达到限价开始，当市场价格低于设置的入场价格打印时间
        self.investment_manager.wait_for_trigger_price(trigger_price, spot_globals.symbol)

        logger.info("\n=== 开始初始化网格挂单 ===")
        await self.trade_order.initial_setup()

        # 往数据库里插入时间字段不能是字符串格式的
        strategy_current_time = GeneralUtils.get_strategy_current_time()
        # 更新策略启动时间（同步方法用 to_thread 包装）
        await asyncio.to_thread(
            self.strategy_parameter_dao.update_by_uid,
            spot_globals.current_strategy_uid,
            strategy_start_time=strategy_current_time,
            initialized=True
        )

    async def run_strategy(self,strategy_params):

        spot_globals.task_registry.create_task(
            self.spot_loop_trade .print_to_client,
            name="print_to_client"
        )

        spot_globals.task_registry.create_task(spot_globals.task_registry.monitor, name="task_monitor")

