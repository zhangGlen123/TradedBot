from decimal import Decimal

from repositories.account_dao import AccountDAO
from repositories.futures_positions_dao import FuturesPositionsDAO
from repositories.grid_prices_dao import GridPricesDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from config import futures_globals
from repositories.trade_records_futures_dao import TradeRecordsFuturesDAO
from services.futures.futures_order_utils import FuturesOrderUtils

from utils.client_utils import ClientUtils
from utils.enums import *
from utils.general_utils import GeneralUtils
from utils.json_utils import JsonUtils
from utils.logger import logger


class FuturesRestartHandler:

    def __init__(self):
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.account_dao = AccountDAO()
        self.futures_positions = FuturesPositionsDAO()
        self.grid_prices_dao = GridPricesDAO()
        self.trade_records_futures_dao = TradeRecordsFuturesDAO()

    async def recover_strategy(self,current_strategy_record):
        self.recover_futures_globals_parameter(current_strategy_record)



    def recover_futures_globals_parameter(self,current_strategy_record):

        futures_globals.current_strategy_record = current_strategy_record
        futures_globals.account_name = getattr(current_strategy_record, "account_name", None)
        # 保证能够初始化客户端
        account_record = self.account_dao.get_account_by_name(futures_globals.account_name)
        futures_globals.account_api_key = getattr(account_record, "api_key", None)
        futures_globals.account_api_secret = getattr(account_record, "api_secret", None)

        futures_globals.current_strategy_name = getattr(current_strategy_record, "strategy_name", None)
        futures_globals.current_strategy_uid = getattr(current_strategy_record, "strategy_uid", None)
        futures_globals.base_coin = getattr(current_strategy_record, "base_coin", None)
        futures_globals.trade_coin = getattr(current_strategy_record, "trade_coin", None)
        futures_globals.symbol = getattr(current_strategy_record, "symbol", None)
        futures_globals.each_buy_amount = getattr(current_strategy_record, "each_buy_amount", None)
        futures_globals.each_trade_quantity = getattr(current_strategy_record, "each_trade_quantity", None)
        futures_globals.trigger_price = getattr(current_strategy_record, "trigger_price", None)
        futures_globals.grid_parameters = getattr(current_strategy_record, "grid_parameters", None)
        futures_globals.long_grid_parameters = getattr(current_strategy_record, "long_grid_parameters", None)
        futures_globals.short_grid_parameters = getattr(current_strategy_record, "short_grid_parameters", None)
        futures_globals.base_coin_investment = getattr(current_strategy_record, "base_coin_investment", None)
        futures_globals.trade_coin_investment = getattr(current_strategy_record, "trade_coin_investment", None)
        futures_globals.init_base_coin_investment = getattr(current_strategy_record, "init_base_coin_investment", None)
        futures_globals.init_trade_coin_investment = getattr(current_strategy_record, "init_trade_coin_investment", None)
        futures_globals.margin_type = getattr(current_strategy_record, "margin_type", None)
        futures_globals.leverage = getattr(current_strategy_record, "leverage", None)
        futures_globals.position_mode = getattr(current_strategy_record, "position_mode", None)
        futures_globals.position_side = getattr(current_strategy_record, "position_side", None)
        symbol_order_rules = getattr(current_strategy_record, "symbol_order_rules", None)

        rules = JsonUtils.json_to_rules(symbol_order_rules)
        # 初始化交易规则的全局变量
        self.init_rules_param(rules)

        # 恢复网格价格相关记录
        grid_prices_records = self.grid_prices_dao.get_prices_by_strategy_position(
            futures_globals.current_strategy_uid, futures_globals.long_position_id)
        self.cal_grid_price(grid_prices_records)

        # 获取仓位信息，网站上的信息和数据库保存的信息校对
        client = ClientUtils.create_client()
        online_position_info = client.get_position_risk(symbol = futures_globals.symbol)
        current_positions = self.futures_positions.get_by_strategy_uid(futures_globals.current_strategy_uid)

        # 网站上的挂单信息和数据库保存的信息校对
        long_db_order_records = self.trade_records_futures_dao.get_records_by_strategy_position_status(
            futures_globals.current_strategy_uid,
            futures_globals.long_position_id,
            "ACTIVE"
        )
        online_limit_orders = FuturesOrderUtils.get_symbol_open_orders(futures_globals.symbol)



        self.check_position_info(online_position_info,current_positions,long_db_order_records,online_limit_orders)






    def place_limit_order(self,long_db_order_records,online_limit_orders):

        online_map = {
            o["order_id"]: o
            for o in online_limit_orders
        }

        db_map = {
            r.order_id: r
            for r in long_db_order_records
        }

        online_ids = set(online_map.keys())
        db_ids = set(db_map.keys())

        # 两边都有的
        common_ids = online_ids & db_ids

        # 只在交易所存在（数据库没有）
        only_online_ids = online_ids - db_ids

        # 只在数据库存在（交易所没有）
        only_db_ids = db_ids - online_ids

        # 1. 两边都有 → 正常同步 / 更新状态
        for order_id in common_ids:
            online_order = online_map[order_id]
            db_record = db_map[order_id]

            # 示例：更新成交状态
            # sync_order_status(online_order, db_record)
        # 2. 只在 online 有（可能是：新下单 / 数据库未写入）
        for order_id in only_online_ids:
            online_order = online_map[order_id]

            # 示例：
            # 1. 插入数据库
            # 2. 或忽略
            # 3. 或记录异常

        # 3. 只在 repositories 有（可能是：订单被撤 / 网络异常）
        for order_id in only_db_ids:
            db_record = db_map[order_id]

            # 示例：
            # 1. 主动 query_order 二次确认
            # 2. 或标记为异常订单
            # 3. 或补偿逻辑

    def check_position_info(self,online_position_info,current_positions,long_db_order_records,online_limit_orders):
        for online_position in online_position_info:
            onnline_position_side = online_position.get("positionSide")
            onnline_position_symbol = online_position.get("symbol")

            for current_position in current_positions:
                current_position_side = current_position.position_side
                current_position_symbol = current_position.symbol

                if (onnline_position_side =="LONG" and
                        onnline_position_side == current_position_side and
                        onnline_position_symbol == current_position_symbol):

                    self.place_limit_order(long_db_order_records,online_limit_orders)
                    # 这里应该有对挂单的检测补单逻辑
                    continue

                else:

                    # 仓位决定网格，不是网格决定仓位？？？？？不，只要在预期投资额内就以网格来决定仓位，不然那样只会限制网格交易
                    # 如果仓位不在，怎么补仓？？？？？？？需要先去判断挂单吗？
                    pass

                if (onnline_position_side == "SHORT" and
                        onnline_position_side == current_position_side and
                        onnline_position_symbol == current_position_symbol):

                    continue
                else:

                    pass

        for postion in current_positions:
            # 仓位的校验
            if (futures_globals.position_mode in POSITION_MODE_SINGLE and
                    futures_globals.position_side == "LONG" and
                    postion.position_side == "LONG"):
                current_long_position = postion
                futures_globals.long_position_id = postion.position_uid

            elif (futures_globals.position_mode in POSITION_MODE_SINGLE and
                  futures_globals.position_side == "SHORT" and
                  postion.position_side == "SHORT"):
                current_short_position = postion
                futures_globals.short_position_id = postion.position_uid
            else:
                if postion.position_side == "LONG":
                    current_long_position = postion
                    futures_globals.long_position_id = postion.position_uid
                elif postion.position_side == "SHORT":
                    current_short_position = postion
                    futures_globals.short_position_id = postion.position_uid


    def check_limit_order(self):

        pass

    def cal_grid_price(self,grid_prices_records):
        max_price = Decimal("0")
        min_price = Decimal("0")
        price_count = Decimal("0")
        grid_prices = []
        for grid_price in grid_prices_records:
            price = getattr(grid_price, "grid_price", None)
            if price is None:
                continue
            max_price = max(max_price, price)
            min_price = min(min_price, price)

            price_count += 1
            grid_prices.append(price)

        grid_count = price_count - 1
        ratio = (max_price / min_price) ** (Decimal(1) / Decimal(grid_count))

        futures_globals.grid_max_price = max_price
        futures_globals.grid_min_price = min_price
        futures_globals.grid_prices_ratio = ratio
        futures_globals.grid_count = grid_count
        futures_globals.grid_prices = grid_prices

        futures_globals.long_grid_prices = grid_prices
        futures_globals.long_grid_prices_ratio = ratio
        futures_globals.long_grid_max_price = max_price
        futures_globals.long_grid_min_price = min_price
        futures_globals.long_grid_count = grid_count

        futures_globals.short_grid_prices = grid_prices
        futures_globals.short_grid_prices_ratio = ratio
        futures_globals.short_grid_move_count = grid_count
        futures_globals.short_grid_max_price = max_price
        futures_globals.short_grid_min_price = min_price

    def init_rules_param(self,rules):

        # 数量规则（针对交易币种，如 SOL）
        lot_size = rules['lot_size']
        futures_globals.min_qty = lot_size['min_qty'].normalize()  # 最小交易数量
        futures_globals.max_qty = lot_size['max_qty'].normalize()  # 最大交易数量
        futures_globals.step_size = lot_size['step_size'].normalize()  # 数量步长（精度）

        logger.info(f"针对交易币种数量规则：(比如：CRV)")
        logger.info(f"  min_qty = {futures_globals.min_qty} (最小交易数量)")
        logger.info(f"  max_qty = {futures_globals.max_qty} (最大交易数量)")
        logger.info(f"  step_size = {futures_globals.step_size} (数量步长)")

        # 价格规则（针对计价币种，如 USDT）
        price_filter = rules['price_filter']
        futures_globals.min_price = price_filter['min_price'].normalize()  # 最小单价
        futures_globals.max_price = price_filter['max_price'].normalize()  # 最大单价
        futures_globals.tick_size = price_filter['tick_size'].normalize()  # 价格步长（精度）

        logger.info(f"针对计价币种数量规则：(比如：CSDT)")
        logger.info(f"  min_price = {futures_globals.min_price:f} (最小单价)")
        logger.info(f"  max_price = {futures_globals.max_price} (最大单价)")
        logger.info(f"  tick_size = {futures_globals.tick_size:f} (价格步长)")

        # 最小交易金额（如 10 USDT）
        futures_globals.min_notional = rules['min_notional'].normalize()

        logger.info(f"  min_notional = {futures_globals.min_notional} (最小交易金额)")

        # 先计算交易币种所需的精度长度
        futures_globals.quantity_precision = GeneralUtils.get_decimal_places(futures_globals.step_size)
        futures_globals.price_precision = GeneralUtils.get_decimal_places(futures_globals.tick_size)
        logger.info(f"  quantity_precision = {futures_globals.quantity_precision} (交易币数量精度)")
        logger.info(f"  price_precision = {futures_globals.price_precision} (交易币价格精度)")
