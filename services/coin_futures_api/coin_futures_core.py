import decimal
import random,time
from decimal import Decimal

from api.context.coin_futures_context import CoinFuturesContext
from repositories.account_asset_dao import AccountAssetDAO
from repositories.grid_prices_dao import GridPricesDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from repositories.trade_records_coin_futures_dao import TradeRecordsCoinFuturesDAO
from services.coin_futures.coin_futures_order_utils import CoinFuturesOrderUtils
from services.coin_futures.coin_futures_sql_handler import CoinFuturesSqlHandler
from services.coin_futures_api.api_client_utils import ApiClientUtils
from services.coin_futures_api.api_general_utils import ApiGeneralUtils
from services.coin_futures_api.api_grid_params import GridParams
from utils.OrderTimeout import OrderTimeout

from utils.async_request_utils import AsyncSafeRequest
from utils.client_utils import ClientUtils

from utils.enums import *
from utils.general_utils import GeneralUtils
from utils.logger import logger


class CoinFuturesCore:
    def __init__(self):
        pass

    def core_process(self):
        # 承接参数或是计算参数，有哪些信息是必须要先传的?

        #假设现在有一个完整的全局实例类，现在怎么用
        strategy_context = CoinFuturesContext()
        api_client_utils = ApiClientUtils()
        api_general_utils = ApiGeneralUtils()
        api_grid_params = GridParams()


        # client = api_client_utils.create_client(account_name="Acct_Zhang",strategy_name="")
        client = strategy_context.client

        # 要先有一个初始化strategy_context的方法，来处理不同方式的参数传递



        # 获取一定时期的历史价格最高点，最低点

        # 获取指标，根据指标进行计算网格最大最小值
        # 这里获取到了价格和数量
        strategy_context.grid_prices
        strategy_context.grid_qtys
        strategy_context.grid_map

        # 计算网格价格点和交易数量，并存储在数据库中

        # 根据预估利润来计算网格数量（这个预估利润率只能是从外面传或者是已经在数据库中算好的）

        # 获取最新的价格
        api_client_utils.get_market_price(client, strategy_context.symbol)
        # 从数据库获取价格点和对应的交易数量

        # 根据最新价格对价格区间进行分流，分成买单数组和卖单数组

        # 根据卖单数组统计所需合约数量，以市价单购买

        # 创建初始止盈止损单，止盈止损价也是根据最大值最小值的盈利亏损+-0.5%来计算
        # TODO　计算回测率，需要一些指标或者是波动率相关进行计算才合适
        callbackl_rate = api_grid_params.cal_callback_rate()
        #

        # 这个开始时间应该是开仓时间，应该加一个获取开仓时间的方法
        # TODO 没有直接获取开仓时间的方法，只能通过订单交易时间来匹配，所以这个需要开仓的市价单记录来获取时间并进行使用
        lately_max_price = api_grid_params.get_history_max_price(
            client,
            strategy_context.symbol,
            strategy_context.start_time
        )

        new_stop_loss_price = lately_max_price * (1-callbackl_rate)
        strategy_context.stop_loss_order_price = new_stop_loss_price
        # 现在获取到了完成订单的信号 有id有价格，有方向
        # 怎么进行补单信号处理，
        # filled_order

        # 核验信号是否挂单 --> 挂卖单，挂买单
            # 校验信号依据来源是数据库，网站和程序变量内存
        #

        pass

    def strategy_prepare(self):
        strategy_context = CoinFuturesContext()
        api_client_utils = ApiClientUtils()
        client = strategy_context.client
        rules = api_client_utils.get_trading_rules(client,strategy_context.symbol)

        strategy_context = self.init_rules_param(strategy_context,rules)
        # 获取账户资产 账户资产是在程序运行前就应该获取的
        account_assets = api_client_utils.get_balances(client, trade_category="", futures_type="")

        strategy_context = self.init_account_assets(strategy_context,account_assets)


    def initialize_context(self):
        strategy_context = CoinFuturesContext()
        api_general_utils = ApiGeneralUtils()
        api_grid_params = GridParams()
        api_client_utils = ApiClientUtils()

        strategy_context.trade_category = "futures"
        strategy_context.futures_type = "cm"
        strategy_context.account_name = "Acct_Zhang"
        strategy_context.strategy_name = "coin_futures_grid_trading"
        strategy_context.strategy_uid = self.generate_strategy_uid
        strategy_context.margin_mode = "isolated"

        strategy_context.position_mode = "oneway"
        strategy_context.position_side = "LONG"

        strategy_context.symbol = "SOLUSD_PERP"

        symbol_info = api_general_utils.parse_symbol(strategy_context.symbol)
        strategy_context.base_asset = symbol_info.get("trade_coin")
        strategy_context.quote_asset = symbol_info.get("quote_coin")

        strategy_context.initial_base = "4"
        strategy_context.initial_quote = "4"

        strategy_context.grid_mode = "Geometric" # Arithmetic 是等差  Geometric 是等比
        strategy_context.quantity_mode = "unified" # 统一数量
        strategy_context.base_quantity = 1
        strategy_context.leverage = 10
        strategy_context.trigger_price = Decimal(0)
        strategy_context.grid_profit_margin= 0.005
        strategy_context.grid_min_price = Decimal("80")
        strategy_context.grid_max_price = Decimal("100")

        client = api_client_utils.new_client(
            strategy_context.account_name,
            strategy_context.trade_category,
            strategy_context.futures_type
        )

        rules = api_client_utils.get_trading_rules(client,strategy_context.symbol)
        strategy_context.tick_size = rules["tick_size"]

        expected_fee_rates = api_general_utils.parse_fee_rates(
            strategy_context.trade_category,
            strategy_context.futures_type
        )
        # 第一步：获取网格数上限
        limit_n = api_grid_params.cal_max_grid_count(
            strategy_context.grid_min_price,
            strategy_context.grid_max_price,
            strategy_context.grid_profit_margin,
            expected_fee_rates
        )
        print(f"为了保证 0.5% 的利润，你最多可以设置 {limit_n} 格")

        # 第二步：决定最终网格数 (用户可以根据习惯在 2 到 limit_n 之间选)
        # 假设我们就用最大的 138 格
        final_n = limit_n

        # 第三步：计算每格张数
        qty = api_grid_params.cal_qty_per_grid(
            strategy_context.initial_base,
            strategy_context.leverage,
            final_n,
            strategy_context.grid_min_price,
            contract_face_value=10
        )
        print(f"在 {final_n} 格下，为了不爆仓，每格建议下单: {qty} 张")

        if strategy_context.grid_mode == "Geometric":
            grid_prices,ratio = api_grid_params.calculate_grid_prices_geometric(
                strategy_context.grid_min_price,
                strategy_context.grid_max_price,
                final_n,
                strategy_context.tick_size
            )
            grid_qtys = api_grid_params.calculate_grid_qty(grid_prices, strategy_context.base_quantity)
            # 注意：这里计算 plan 时，网格挂单通常是 grid_count 个区间，所以取前 grid_count 个
            grid_plan = [{"price": grid_prices[i], "qty": grid_qtys[i]} for i in range(final_n)]
            max_grid_qtys = sum(grid_qtys[:final_n])
            strategy_context.grid_prices = grid_prices
            strategy_context.grid_qtys = grid_qtys
            strategy_context.grid_map = grid_plan
            strategy_context.grid_prices_ratio =ratio


        elif strategy_context.grid_mode == "Arithmetic":

            grid_prices,step = api_grid_params.calculate_grid_prices_arithmetic(
                strategy_context.grid_min_price,
                strategy_context.grid_max_price,
                final_n,
                strategy_context.tick_size
            )

        loss_rate = Decimal("0.005")
        profit_taking_rate = Decimal("0.005")
        stoploss_price = strategy_context.grid_min_price * (Decimal("1")-loss_rate)
        takeprofit_price = strategy_context.grid_max_price * (Decimal("1")+profit_taking_rate)

        strategy_context.stop_loss_order_price = stoploss_price
        strategy_context.takeprofit_order_price = takeprofit_price





    def generate_strategy_uid(self):
        ts = int(time.time() * 1000)
        rand = random.randint(1000, 9999)
        return f"S{ts}{rand}"  # S+毫秒时间戳+4位随机数


    def init_rules_param(self,strategy_context,rules):

        # 数量规则（针对交易币种，如 SOL）
        lot_size = rules['lot_size']
        strategy_context.min_qty = lot_size['min_qty'].normalize()  # 最小交易数量
        strategy_context.max_qty = lot_size['max_qty'].normalize()  # 最大交易数量
        strategy_context.step_size = lot_size['step_size'].normalize()  # 数量步长（精度）

        logger.info(f"针对交易币种数量规则：(比如：CRV)")
        logger.info(f"  min_qty = {strategy_context.min_qty} (最小交易数量)")
        logger.info(f"  max_qty = {strategy_context.max_qty} (最大交易数量)")
        logger.info(f"  step_size = {strategy_context.step_size} (数量步长)")

        # 价格规则（针对计价币种，如 USDT）
        price_filter = rules['price_filter']
        strategy_context.min_price = price_filter['min_price'].normalize()  # 最小单价
        strategy_context.max_price = price_filter['max_price'].normalize()  # 最大单价
        strategy_context.tick_size = price_filter['tick_size'].normalize()  # 价格步长（精度）

        logger.info(f"针对计价币种数量规则：(比如：CSDT)")
        logger.info(f"  min_price = {strategy_context.min_price:f} (最小单价)")
        logger.info(f"  max_price = {strategy_context.max_price} (最大单价)")
        logger.info(f"  tick_size = {strategy_context.tick_size:f} (价格步长)")

        # 最小交易金额（如 10 USDT）
        strategy_context.min_notional = rules['min_notional'].normalize()

        logger.info(f"  min_notional = {strategy_context.min_notional} (最小交易金额)")
        # 合约最小面值
        strategy_context.contract_size = rules['contract_size']

        # 先计算交易币种所需的精度长度
        # strategy_context.quantity_precision = GeneralUtils.get_decimal_places(strategy_context.step_size)
        strategy_context.quantity_precision = 1
        strategy_context.price_precision = GeneralUtils.get_decimal_places(strategy_context.tick_size)
        logger.info(f"  quantity_precision = {strategy_context.quantity_precision} (交易币数量精度)")
        logger.info(f"  price_precision = {strategy_context.price_precision} (交易币价格精度)")

        return  strategy_context



    # def init_account_assets(self, strategy_context, account_assets):
    #     asset_map = {a["asset"]: a for a in account_assets}
    #
    #     base_asset = strategy_context.base_assets
    #     quote_asset = "USD"  # 或 USDT
    #
    #     base_info = asset_map.get(base_asset)
    #     quote_info = asset_map.get(quote_asset)
    #
    #     return base_info, quote_info

    def init_account_assets(self, strategy_context, account_assets):
        asset_map = {a["asset"]: a for a in account_assets}

        base_asset = strategy_context.base_assets
        quote_asset = "USD"  # 或 USDT

        base_available = Decimal(asset_map.get(base_asset, {}).get("available", "0"))
        quote_available = Decimal(asset_map.get(quote_asset, {}).get("available", "0"))

        return base_available, quote_available

