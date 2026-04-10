import decimal
import time, random
from decimal import Decimal

from repositories.account_asset_dao import AccountAssetDAO
from repositories.grid_prices_dao import GridPricesDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from repositories.trade_records_futures_dao import TradeRecordsFuturesDAO
from services.futures.futures_order_utils import FuturesOrderUtils
from services.futures.futures_sql_handler import FuturesSqlHandler

from utils.OrderTimeout import OrderTimeout
from utils.async_request_utils import AsyncSafeRequest
from utils.client_utils import ClientUtils
from utils.enums import *
from utils.general_utils import GeneralUtils
from utils.logger import logger
from config import futures_globals

class FuturesTradingOrder:

    def __init__(self):
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.current_price = Decimal("0")
        self.trade_records_futures_dao = TradeRecordsFuturesDAO()
        self.account_asset_dao = AccountAssetDAO()
        self.futures_sql_handler = FuturesSqlHandler()
        self.grid_prices_dao = GridPricesDAO()


    def generate_position_id(self):
        ts = int(time.time() * 1000)
        rand = random.randint(1000, 9999)
        return f"P{ts}{rand}"

    async def initial_setup(self):
        self.current_price = await AsyncSafeRequest.wait_for_response(
            ClientUtils.update_market_price,
            futures_globals.symbol
        )
        # 分割高低网格
        high_grid_prices = [p for p in futures_globals.grid_prices if p > self.current_price]
        low_grid_prices = [p for p in futures_globals.grid_prices if p < self.current_price]

        # 确定网格最低价
        if low_grid_prices:
            lowest_grid_price = min(low_grid_prices)
        else:
            # 如果没有低价网格，使用当前价格作为参考
            lowest_grid_price = self.current_price

        # 根据前面设置的每个价格点投入的金额来计算每个价格点最少购买的数量
        # actual_min_qty = GeneralUtils.decimal_round((futures_globals.min_notional / lowest_grid_price),
        #                                                futures_globals.quantity_precision,
        #                                               decimal.ROUND_UP)

        self.qty_per_grid = futures_globals.each_trade_quantity

        if futures_globals.position_mode in POSITION_MODE_HEDGE:
            await self.long_order(high_grid_prices, low_grid_prices)
            await self.short_order(high_grid_prices, low_grid_prices)
        elif futures_globals.position_mode in POSITION_MODE_SINGLE and futures_globals.position_side == POSITION_SIDE_LONG:
            await self.long_order(high_grid_prices, low_grid_prices)
        elif futures_globals.position_mode in POSITION_MODE_SINGLE and futures_globals.position_side == POSITION_SIDE_SHORT:
            await self.short_order(high_grid_prices, low_grid_prices)


    async def long_order(self, high_grid_prices, low_grid_prices):
        # 1. 计算卖出网格所需的交易币种数量
        long_sell_grid_count = len(high_grid_prices)

         # 各网格所需交易币数量总和
        long_require_coin = Decimal('0')

        for price in high_grid_prices:

            require_coin_qty = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.long_position_id,
                price)
            long_require_coin += Decimal(str(require_coin_qty))

        long_require_coin = GeneralUtils.decimal_round(long_require_coin,
                                                       futures_globals.quantity_precision,
                                                       decimal.ROUND_DOWN)
        long_require_coin += Decimal(0.01)
        if (long_require_coin != Decimal("0")):
            # 创建市价订单，以当前价格购买高价网络所需交易币的数量,如果仓位不存在也包含开仓效果
            market_buy_record = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.create_market_order,
                futures_globals.symbol,
                SIDE_BUY,
                long_require_coin,
                POSITION_SIDE_LONG,
                MARGIN_TYPE_ISOLATED,
                futures_globals.leverage
            )
        else:
            # 创建市价订单，以当前价格购买高价网络所需交易币的数量,如果仓位不存在也包含开仓效果
            market_buy_record = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.create_market_order,
                futures_globals.symbol,
                SIDE_BUY,
                self.qty_per_grid,#这里是添加网格移动后添加的
                POSITION_SIDE_LONG,
                MARGIN_TYPE_ISOLATED,
                futures_globals.leverage
            )

        marker_order_id = market_buy_record.get("orderId")
        # 生成唯一的仓位id
        long_position_id = self.generate_position_id()
        futures_globals.long_position_id = long_position_id
        # 获取仓位详情
        position_info = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.get_position_info,
            futures_globals.symbol
        )
        # 获取订单详情（即使是开仓的订单也应该有记录）
        market_order_history = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.get_filled_order_status,
            futures_globals.symbol,
            marker_order_id
        )

        self.futures_sql_handler.long_market_order_sql_handle(position_info,market_order_history)
        # 创建跟踪止损单
        # trailing_stop_loss_order = await AsyncSafeRequest.wait_for_response(
        #     FuturesOrderUtils.place_trailing_take_profit_order,
        #     futures_globals.symbol,
        #     SIDE_SELL,
        #     POSITION_SIDE_LONG,
        #     callback_rate = Decimal("0.5"),
        #     quantity = Decimal("100"),
        #     activation_price = futures_globals.stop_loss_order_price
        # )

        try:
            # 创建止盈平仓单
            take_profit_order = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.place_take_profit_order_market,
                futures_globals.symbol,
                SIDE_SELL,
                POSITION_SIDE_LONG,
                futures_globals.take_profit_order_price
            )
            futures_globals.long_take_profit_order_id = take_profit_order.get("orderId")
            # 创建止损平仓单
            stop_loss_order = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.place_stop_loss_order_market,
                futures_globals.symbol,
                SIDE_SELL,
                POSITION_SIDE_LONG,
                futures_globals.stop_loss_order_price
            )

            futures_globals.long_stop_loss_order_id = stop_loss_order.get("orderId")
        except OrderTimeout:
            logger.warning("🔍 止损单下单 -1007，开始确认止损状态")

            stop_loss_order = await FuturesOrderUtils.confirm_stop_loss_state(
                symbol=futures_globals.symbol,
                position_side=POSITION_SIDE_LONG
            )


        # 3. 挂卖出网格（限价卖单）
        logger.info(f"\n=== 挂出 {long_sell_grid_count} 个卖出网格 ===")
        for i, price in enumerate(high_grid_prices):
            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.long_position_id,
                price
            )
            qty = GeneralUtils.decimal_round(
                qty_sql,
                futures_globals.quantity_precision,
                decimal.ROUND_DOWN
            )
            # 多头仓位的卖单
            long_order_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.place_limit_order,
                futures_globals.symbol,
                SIDE_SELL,
                price,
                qty,
                POSITION_SIDE_LONG
            )
            long_limit_order_id = long_order_info.get("orderId")
            # 获取订单详情（即使是开仓的订单也应该有记录）
            limit_order_history = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_limit_order_status,
                futures_globals.symbol,
                long_limit_order_id
            )

            futures_globals.long_active_orders[long_limit_order_id] = limit_order_history
            self.futures_sql_handler.grid_price_map_order(long_position_id,limit_order_history)
            self.futures_sql_handler.long_limit_order_sql_handle(limit_order_history)
        # 用剩余基础币种挂买入网格（限价买单）
        logger.info(f"\n=== 挂出 {len(low_grid_prices)} 个买入网格 ===")
        for i, price in enumerate(low_grid_prices):
            # 从数据库获取对应价格点应该交易多少数量的交易币
            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.long_position_id,
                price
            )

            qty = GeneralUtils.decimal_round(qty_sql,
                                             futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN
                                             )
            # 挂多头的买单
            long_order_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.place_limit_order,
                futures_globals.symbol,
                SIDE_BUY,
                price,
                qty,
                POSITION_SIDE_LONG
            )
            long_limit_order_id = long_order_info.get("orderId")


            limit_order_history = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_limit_order_status,
                futures_globals.symbol,
                long_limit_order_id
            )
            futures_globals.long_active_orders[long_limit_order_id] = limit_order_history
            self.futures_sql_handler.grid_price_map_order(long_position_id,limit_order_history)
            self.futures_sql_handler.long_limit_order_sql_handle(limit_order_history)

    async def short_order(self,high_grid_prices,low_grid_prices):
        # 1. 计算卖出网格所需的交易币种数量
        short_sell_grid_count = len(low_grid_prices)

        short_require_coin = Decimal('0')
        for price in low_grid_prices:
            required_trade_coins_qty = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.short_position_id,
                price
            )
            short_require_coin += Decimal(str(required_trade_coins_qty))

        short_require_coin = GeneralUtils.decimal_round(short_require_coin,
                                                        futures_globals.quantity_precision,
                                                        decimal.ROUND_DOWN)
        short_require_coin += Decimal(0.01)
        if (short_require_coin != Decimal("0")):

            # 创建市价订单，以当前价格购买高价网络所需交易币的数量,如果仓位不存在也包含开仓效果
            market_buy_record = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.create_market_order,
                futures_globals.symbol,
                SIDE_SELL,
                short_require_coin,
                POSITION_SIDE_SHORT,
                MARGIN_TYPE_ISOLATED,
                futures_globals.leverage
            )
        else:
            # 创建市价订单，以当前价格购买高价网络所需交易币的数量,如果仓位不存在也包含开仓效果
            market_buy_record = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.create_market_order,
                futures_globals.symbol,
                SIDE_SELL,
                self.qty_per_grid,  # 这里是添加网格移动后添加的
                POSITION_SIDE_SHORT,
                MARGIN_TYPE_ISOLATED,
                futures_globals.leverage
            )

        marker_order_id = market_buy_record.get("orderId")
        # 生成唯一的仓位id
        short_position_id = self.generate_position_id()
        futures_globals.short_position_id = short_position_id
        # 获取仓位详情
        position_info = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.get_position_info,
            futures_globals.symbol
        )
        # 获取订单详情（即使是开仓的订单也应该有记录）
        market_order_history = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.get_filled_order_status,
            futures_globals.symbol,
            marker_order_id)
        self.futures_sql_handler.short_market_order_sql_handle(position_info, market_order_history)
        # trailing_stop_loss_order = await AsyncSafeRequest.wait_for_response(
        #     FuturesOrderUtils.place_trailing_stop_loss_order,
        #     futures_globals.symbol,
        #     SIDE_BUY,
        #     POSITION_SIDE_SHORT,
        #     callback_rate = Decimal("0.5"),
        #     quantity = Decimal("100"),
        #     activation_price = futures_globals.take_profit_order_price
        # )

        take_profit_order = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.place_take_profit_order_market,
            futures_globals.symbol,
            SIDE_BUY,
            POSITION_SIDE_SHORT,
            futures_globals.stop_loss_order_price
        )
        futures_globals.short_take_profit_order_id = take_profit_order.get("orderId")
        stop_loss_order = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.place_stop_loss_order_market,
            futures_globals.symbol,
            SIDE_BUY,
            POSITION_SIDE_SHORT,
            futures_globals.take_profit_order_price
        )
        futures_globals.short_stop_loss_order_id = stop_loss_order.get("orderId")
        # 3. 挂卖出网格（限价卖单）
        logger.info(f"\n=== 挂出 {short_sell_grid_count} 个卖出网格 ===")
        for i, price in enumerate(low_grid_prices):
            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.short_position_id,
                price
            )

            qty = GeneralUtils.decimal_round(qty_sql,
                                             futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN
                                             )
            # 多头仓位的卖单
            short_order_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.place_limit_order,
                    futures_globals.symbol,
                    SIDE_BUY,
                    price,
                    qty,
                    POSITION_SIDE_SHORT
                )
            short_limit_order_id = short_order_info.get("orderId")

            # 获取订单详情（即使是开仓的订单也应该有记录）
            limit_order_history = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_limit_order_status,
                futures_globals.symbol,
                short_limit_order_id
            )
            # TODO 多头仓位和空头仓位也许应该分开
            futures_globals.short_active_orders[short_limit_order_id] = limit_order_history
            self.futures_sql_handler.grid_price_map_order(short_position_id,limit_order_history)
            self.futures_sql_handler.short_limit_order_sql_handle(limit_order_history)
        # 用剩余基础币种挂买入网格（限价买单）
        logger.info(f"\n=== 挂出 {len(high_grid_prices)} 个买入网格 ===")
        for i, price in enumerate(high_grid_prices):
            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.short_position_id,
                price
            )
            qty = GeneralUtils.decimal_round(
                qty_sql,
                futures_globals.quantity_precision,
                decimal.ROUND_DOWN
            )

            # 挂空头的买单
            short_order_info =await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.place_limit_order,
                futures_globals.symbol,
                SIDE_SELL,
                price,
                qty,
                POSITION_SIDE_SHORT
            )
            short_limit_order_id = short_order_info.get("orderId")

            # 获取订单详情（即使是开仓的订单也应该有记录）
            limit_order_history = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_limit_order_status,
                futures_globals.symbol,
                short_limit_order_id
            )
            futures_globals.short_active_orders[short_limit_order_id] = limit_order_history
            self.futures_sql_handler.grid_price_map_order(short_position_id,limit_order_history)
            self.futures_sql_handler.short_limit_order_sql_handle(limit_order_history)