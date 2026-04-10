import decimal
from datetime import datetime
from decimal import Decimal

from config import coin_futures_globals
from repositories.account_asset_dao import AccountAssetDAO
from repositories.grid_prices_dao import GridPricesDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from repositories.trade_records_coin_futures_dao import TradeRecordsCoinFuturesDAO
from services.coin_futures.coin_futures_order_utils import CoinFuturesOrderUtils
from services.coin_futures.coin_futures_sql_handler import CoinFuturesSqlHandler

from utils.enums import *

from utils.json_utils import JsonUtils
from utils.logger import logger
from utils.async_request_utils import AsyncSafeRequest
from utils.client_utils import ClientUtils
from utils.general_utils import GeneralUtils


class CoinFuturesGridMove:
    def __init__(self):
        self.trade_records_coin_futures_dao = TradeRecordsCoinFuturesDAO()
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.account_asset_dao = AccountAssetDAO()
        self.coin_futures_sql_handler = CoinFuturesSqlHandler()
        self.grid_prices_dao = GridPricesDAO()

    async def check_long_grid_shift_condition(self):
        logger.info("检查上移条件")
        # 获取交易对的当前价格
        current_price = await AsyncSafeRequest.wait_for_response(ClientUtils.update_market_price,
                                                                 coin_futures_globals.symbol)

        """检查是否满足网格上移条件"""
        high_price, high_map_qty = self.grid_prices_dao.get_max_price_and_qty(
            coin_futures_globals.current_strategy_uid,
            coin_futures_globals.long_position_id
        )

        new_high_price = GeneralUtils.decimal_round((high_price * coin_futures_globals.long_grid_prices_ratio),coin_futures_globals.price_precision)
        # 当价格大于等于下一个价格节点时发生上移
        if current_price >= new_high_price and coin_futures_globals.long_position_trailing_up:
            await self.long_position_shift_grid_up()  # 触发网格上移
            return True

        low_price, low_map_qty = self.grid_prices_dao.get_min_price_and_qty(
            coin_futures_globals.current_strategy_uid,
            coin_futures_globals.long_position_id
        )
        new_low_price = GeneralUtils.decimal_round((low_price / coin_futures_globals.long_grid_prices_ratio),coin_futures_globals.price_precision)
        if current_price <= new_low_price and coin_futures_globals.long_position_trailing_down:
            await self.long_position_shift_grid_down()
            return True
        return False

    async def long_position_shift_grid_up(self):
        """将网格上移一格"""
        if not coin_futures_globals.long_grid_prices or len(coin_futures_globals.long_grid_prices) < 2:
            raise ValueError("上移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = coin_futures_globals.long_grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]

        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📈 价格突破网格，开始上移一格")
        # 只增加最高价格，其他价格保持不变
        new_grid_prices = coin_futures_globals.long_grid_prices[1:] + [
            round(old_highest_price * coin_futures_globals.long_grid_prices_ratio, coin_futures_globals.price_precision)]
        # 更新网格价格
        coin_futures_globals.long_grid_prices = new_grid_prices

        # 更新数据库里的价格索引
        self.coin_futures_sql_handler.grid_price_move_index(coin_futures_globals.long_position_id,new_grid_prices)

        long_grid_parameters_history = coin_futures_globals.current_strategy_record.long_grid_parameters
        coin_futures_globals.long_grid_move_count += 1

        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": coin_futures_globals.long_grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": coin_futures_globals.long_grid_prices_ratio,  # 初始为0
            "grid_move_direction": "up",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": coin_futures_globals.long_grid_move_count  # 记录网格整体移动的次数（整数）。
        }
        # 更新网格价格快照历史数据
        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        long_grid_parameters_history.append(grid_json)
        coin_futures_globals.current_strategy_record.long_grid_parameters = long_grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(coin_futures_globals.current_strategy_uid,
                                                  long_grid_parameters=long_grid_parameters_history)

        # 撤销原来的最低价格买单
        orders_to_cancel = []
        for order in coin_futures_globals.long_active_orders.values():
            # 允许小幅度价格误差
            # if (order['side'] == 'BUY' and
            #         abs(Decimal(order['price']) - Decimal(old_lowest_price)) < Decimal("1e-8")):
            #     orders_to_cancel.append(order)

            if Decimal(order["price"]).quantize(coin_futures_globals.tick_size) == Decimal(old_lowest_price).quantize(coin_futures_globals.tick_size):
                orders_to_cancel.append(order)

        logger.info(f"准备撤销掉的订单信息：{orders_to_cancel}")

        if orders_to_cancel:
            lowest_buy_order = orders_to_cancel[0]
            if lowest_buy_order['price'] == old_prices[0]:  # 列表的第一个元素
                logger.info("网格上移，订单取消前记录的活跃订单")

                cancel_order_id = lowest_buy_order['order_id']
                cancel_order_price = lowest_buy_order['original_price']
                cancel_order_qty = lowest_buy_order['original_qty']
                released_margin = GeneralUtils.decimal_round(
                    (cancel_order_price * cancel_order_qty / coin_futures_globals.leverage),
                    coin_futures_globals.price_precision)
                cancel_result = await AsyncSafeRequest.wait_for_response(CoinFuturesOrderUtils.cancel_order_by_id, cancel_order_id)

                if cancel_result:

                    # 将订单改为非活跃状态
                    logger.info(f"订单 {cancel_order_id} 撤销成功 ✅")
                    logger.info("网格上移，订单取消后记录的活跃订单")

                    logger.info(f"🚫 撤销原最低价格买单: {lowest_buy_order['price']}")


                    coin_futures_globals.long_base_coin_investment += released_margin  # 释放资金

                    self.account_asset_dao.update_by_id(coin_futures_globals.current_strategy_uid,
                                                        long_base_coin_investment=coin_futures_globals.long_base_coin_investment)
                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid,
                        cancel_order_id,
                        status="CANCELED",
                        grid_status="CANCELED",
                        now_long_base_coin_investment=coin_futures_globals.long_base_coin_investment,
                        now_long_trade_coin_investment=coin_futures_globals.long_trade_coin_investment
                    )
                else:
                    pass

                # 在这里校验一下订单即可避免最高价重复订单
                order_is_exists = CoinFuturesOrderUtils.has_active_order(coin_futures_globals.long_active_orders,old_highest_price, SIDE_BUY)
                if not order_is_exists:
                    new_used_margin =  GeneralUtils.decimal_round(
                        (old_highest_price * cancel_order_qty / coin_futures_globals.leverage),
                        coin_futures_globals.price_precision)

                    if coin_futures_globals.long_base_coin_investment >= new_used_margin:
                        # 从数据库获取对应价格点应该交易多少数量的交易币
                        qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                            coin_futures_globals.current_strategy_uid,
                            coin_futures_globals.long_position_id,
                            old_highest_price
                        )

                        qty = GeneralUtils.decimal_round(qty_sql,
                                                         coin_futures_globals.quantity_precision,
                                                         decimal.ROUND_DOWN
                                                         )


                        limit_buy_order_info = await AsyncSafeRequest.wait_for_response(
                            CoinFuturesOrderUtils.place_limit_order,
                            symbol=coin_futures_globals.symbol,
                            position_side=POSITION_SIDE_LONG,
                            price=old_highest_price,
                            side=SIDE_BUY,
                            quantity=qty
                        )

                        limit_buy_order_id = limit_buy_order_info["order_id"]
                        coin_futures_globals.long_active_orders[limit_buy_order_id] = limit_buy_order_info

                        order_info =  await AsyncSafeRequest.wait_for_response(
                            CoinFuturesOrderUtils.get_limit_order_status,
                            coin_futures_globals.symbol,
                            limit_buy_order_id
                        )
                        self.coin_futures_sql_handler.grid_price_map_order(coin_futures_globals.long_position_id,order_info)
                        self.coin_futures_sql_handler.long_limit_order_sql_handle(order_info)

                        logger.info("网格上移，订单补单后的活跃订单")
                        CoinFuturesOrderUtils.print_orders(coin_futures_globals.long_active_orders)

        # 更新索引（需要先将开始的订单grid_level向前移动1）
        self.update_grid_level_mapping(old_prices, new_grid_prices)
        logger.info(f"✅ 网格已上移一格，新网格价格: {coin_futures_globals.long_grid_prices}")

    async def long_position_shift_grid_down(self):
        """将网格下移一格"""
        if not coin_futures_globals.long_grid_prices or len(coin_futures_globals.long_grid_prices) < 2:
            raise ValueError("下移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = coin_futures_globals.long_grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]
        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📉 价格跌破网格，开始下移一格")

        # 只降低最低价格，其他价格保持不变
        new_grid_prices = [round(old_lowest_price / coin_futures_globals.long_grid_prices_ratio,
                                 coin_futures_globals.price_precision)] + coin_futures_globals.long_grid_prices[:-1]
        # 更新网格价格
        coin_futures_globals.long_grid_prices = new_grid_prices

        self.coin_futures_sql_handler.grid_price_move_index(coin_futures_globals.long_position_id,new_grid_prices)

        long_grid_parameters_history = coin_futures_globals.current_strategy_record.long_grid_parameters
        coin_futures_globals.grid_move_count += 1
        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": coin_futures_globals.long_grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": coin_futures_globals.long_grid_prices_ratio,  # 初始为0
            "grid_move_direction": "down",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": coin_futures_globals.long_grid_move_count  # 记录网格整体移动的次数（整数）。
        }

        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        long_grid_parameters_history.append(grid_json)
        coin_futures_globals.current_strategy_record.long_grid_parameters = long_grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(coin_futures_globals.current_strategy_uid,
                                                  long_grid_parameters=long_grid_parameters_history)

        # 撤销原来的最高价格卖单
        orders_to_cancel = []
        for order in coin_futures_globals.long_active_orders.values():
            # 允许小幅度价格误差
            if (order['type'] == 'SELL' and
                    abs(Decimal(order['price']) - Decimal(old_highest_price)) < Decimal("1e-8")):
                orders_to_cancel.append(order)
        if orders_to_cancel:
            highest_sell_order = orders_to_cancel[0]
            # 判断下面是否相等
            if highest_sell_order['price'] == old_prices[-1]:  # 列表的最后一个元素  再加一个条件grid_level = 网格数量-1

                logger.info("网格下移，订单取消前记录的活跃订单")
                CoinFuturesOrderUtils.print_orders(coin_futures_globals.long_active_orders)

                cancel_order_id = highest_sell_order['order_id']
                cancel_order_price = highest_sell_order['original_price']
                cancel_order_qty = Decimal(highest_sell_order['original_qty'])
                released_margin = GeneralUtils.decimal_round(
                    (cancel_order_price * cancel_order_qty / coin_futures_globals.leverage),
                    coin_futures_globals.price_precision)

                cancel_result = await AsyncSafeRequest.wait_for_response(
                    CoinFuturesOrderUtils.cancel_order_by_id,
                    cancel_order_id)

                if cancel_result:
                    logger.info("网格下移，订单取消后记录的活跃订单")
                    CoinFuturesOrderUtils.print_orders(coin_futures_globals.long_active_orders)

                    logger.info(f"🚫 撤销原最高价格卖单: {highest_sell_order['price']}")
                    # 计算释放的交易币数量

                    coin_futures_globals.long_trade_coin_investment += cancel_order_qty

                    self.account_asset_dao.update_by_id(coin_futures_globals.current_strategy_uid,
                                                        long_trade_coin_investment=coin_futures_globals.long_trade_coin_investment)
                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid,
                        cancel_order_id,
                        status="CANCELED",
                        grid_status="CANCELED",
                        now_long_base_coin_investment=coin_futures_globals.long_base_coin_investment,
                        now_long_trade_coin_investment=coin_futures_globals.long_trade_coin_investment
                    )

                else:
                    # raise ValueError("撤单失败")
                    logger.info("撤单失败")

                # # 在下一格(旧时最低价)挂入卖单
                # new_sell_price = old_lowest_price

                # 在这里校验一下订单即可避免最高价重复订单
                order_is_exists = CoinFuturesOrderUtils.has_active_order(
                    coin_futures_globals.long_active_orders,
                    old_lowest_price,
                    SIDE_SELL
                )
                if not order_is_exists:

                    # 计算以旧时最高价能购买的数量(保留三位小数)，金额相差不多，会出现sol不够还要买入
                    # sellable_qty = GeneralUtils.decimal_round((coin_futures_globals.each_buy_amount / new_sell_price),
                    #                                           coin_futures_globals.step_size,
                    #                                           decimal.ROUND_DOWN)

                    # 从数据库获取对应价格点应该交易多少数量的交易币
                    qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                        coin_futures_globals.current_strategy_uid,
                        coin_futures_globals.long_position_id,
                        old_lowest_price
                    )

                    qty = GeneralUtils.decimal_round(qty_sql,
                                                     coin_futures_globals.quantity_precision,
                                                     decimal.ROUND_DOWN
                                                     )

                    if qty <= coin_futures_globals.long_trade_coin_investment:  # 确保有足够的币用于挂单
                        long_limit_order_info = await AsyncSafeRequest.wait_for_response(
                            CoinFuturesOrderUtils.place_limit_order,
                            old_lowest_price,
                            SIDE_SELL,
                            qty
                        )

                        long_limit_order_id = long_limit_order_info.get("orderId")
                        coin_futures_globals.long_active_orders[long_limit_order_id] = long_limit_order_info

                        limit_order_history = await AsyncSafeRequest.wait_for_response(
                            CoinFuturesOrderUtils.get_limit_order_status,
                            coin_futures_globals.symbol,
                            long_limit_order_id
                        )
                        self.coin_futures_sql_handler.grid_price_map_order(long_limit_order_id, limit_order_history)
                        self.coin_futures_sql_handler.long_limit_order_sql_handle(limit_order_history)

                    else:
                        logger.info("库存币不足!")
        # 更新索引（需要先将开始的订单grid_level向后移动一格）
        self.update_grid_level_mapping(old_prices, new_grid_prices)
        logger.info(f"✅ 网格已下移一格，新网格价格: {coin_futures_globals.long_grid_prices}")

    def update_grid_level_mapping(self, old_prices, new_prices):
        """更新所有订单和持仓的网格级别映射"""
        # 创建旧价格到新网格级别的映射字典
        price_to_new_level = {price: idx for idx, price in enumerate(new_prices)}

        for order_id, order in coin_futures_globals.long_active_orders.items():
            price = order['price']
            if price in price_to_new_level:
                new_level = price_to_new_level[price]
                order['grid_level'] = new_level
                logger.info(f"📊 订单 {order_id} 的grid_level已从 {old_prices.index(price)} 更新为 {new_level}")
            else:
                logger.info(f"⚠️ 订单 {order_id} 的价格 {price} 不在新网格中")




    async def check_short_grid_shift_condition(self):
        logger.info("检查上移条件")
        # 获取交易对的当前价格
        current_price = await AsyncSafeRequest.wait_for_response(ClientUtils.update_market_price,
                                                                 coin_futures_globals.symbol)

        """检查是否满足网格上移条件"""
        high_price, high_map_qty = self.grid_prices_dao.get_max_price_and_qty(
            coin_futures_globals.current_strategy_uid,
            coin_futures_globals.short_position_id
        )
        new_high_price = GeneralUtils.decimal_round(
            (high_price * coin_futures_globals.short_grid_prices_ratio),
            coin_futures_globals.price_precision)

        if current_price >= new_high_price and coin_futures_globals.short_position_trailing_up:
            await self.short_position_shift_grid_up()  # 触发网格上移
            return True

        low_price, low_map_qty = self.grid_prices_dao.get_min_price_and_qty(
            coin_futures_globals.current_strategy_uid,
            coin_futures_globals.short_position_id
        )
        new_low_price = GeneralUtils.decimal_round((low_price / coin_futures_globals.short_grid_prices_ratio),coin_futures_globals.price_precision)
        if current_price <= new_low_price and coin_futures_globals.short_position_trailing_down:
            await self.short_position_shift_grid_down()
            return True

        return False

    async def short_position_shift_grid_up(self):
        """将网格上移一格"""
        if not coin_futures_globals.short_grid_prices or len(coin_futures_globals.short_grid_prices) < 2:
            raise ValueError("上移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = coin_futures_globals.short_grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]

        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📈 价格突破网格，开始上移一格")
        # 只增加最高价格，其他价格保持不变
        new_grid_prices = coin_futures_globals.short_grid_prices[1:] + [
            round(old_highest_price * coin_futures_globals.short_grid_prices_ratio, coin_futures_globals.price_precision)]
        # 更新网格价格
        coin_futures_globals.short_grid_prices = new_grid_prices

        # 更新数据库里的价格索引
        self.coin_futures_sql_handler.grid_price_move_index(coin_futures_globals.short_position_id,new_grid_prices)

        short_grid_parameters_history = coin_futures_globals.current_strategy_record.short_grid_parameters
        coin_futures_globals.short_grid_move_count += 1

        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": coin_futures_globals.short_grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": coin_futures_globals.short_grid_prices_ratio,  # 初始为0
            "grid_move_direction": "up",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": coin_futures_globals.short_grid_move_count  # 记录网格整体移动的次数（整数）。
        }
        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        short_grid_parameters_history.append(grid_json)
        coin_futures_globals.current_strategy_record.short_grid_parameters = short_grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(coin_futures_globals.current_strategy_uid,
                                                  short_grid_parameters=short_grid_parameters_history)

        # 撤销原来的最低价格买单
        orders_to_cancel = []
        for order in coin_futures_globals.short_active_orders.values():

            if Decimal(order["price"]).quantize(coin_futures_globals.tick_size) == Decimal(old_lowest_price).quantize(coin_futures_globals.tick_size):
                orders_to_cancel.append(order)

        logger.info(f"准备撤销掉的订单信息：{orders_to_cancel}")

        if orders_to_cancel:
            lowest_buy_order = orders_to_cancel[0]
            if lowest_buy_order['price'] == old_prices[0]:  # 列表的第一个元素
                logger.info("网格上移，订单取消前记录的活跃订单")
                cancel_order_id = lowest_buy_order['order_id']
                cancel_order_price = lowest_buy_order['original_price']
                cancel_order_qty = lowest_buy_order['original_qty']
                released_margin = GeneralUtils.decimal_round(
                    (cancel_order_price * cancel_order_qty / coin_futures_globals.leverage),
                    coin_futures_globals.price_precision)

                cancel_result = await AsyncSafeRequest.wait_for_response(
                    CoinFuturesOrderUtils.cancel_order_by_id,
                    cancel_order_id)

                if cancel_result:

                    # 将订单改为非活跃状态
                    logger.info(f"订单 {cancel_order_id} 撤销成功 ✅")
                    logger.info("网格上移，订单取消后记录的活跃订单")
                    logger.info(f"🚫 撤销原最低价格买单: {lowest_buy_order['price']}")

                    coin_futures_globals.short_trade_coin_investment -= cancel_order_qty  # 释放数量

                    self.account_asset_dao.update_by_id(coin_futures_globals.current_strategy_uid,
                                                        short_trade_coin_investment=coin_futures_globals.short_trade_coin_investment)
                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid,
                        cancel_order_id,
                        status="CANCELED",
                        grid_status="CANCELED",
                        now_short_base_coin_investment=coin_futures_globals.short_base_coin_investment,
                        now_short_trade_coin_investment=coin_futures_globals.short_trade_coin_investment
                    )
                else:
                    pass

                # 在这里校验一下订单即可避免最高价重复订单
                order_is_exists = CoinFuturesOrderUtils.has_active_order(
                    coin_futures_globals.short_active_orders,
                    old_highest_price,
                    SIDE_BUY
                )
                if not order_is_exists:
                    # 从数据库获取对应价格点应该交易多少数量的交易币
                    qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                        coin_futures_globals.current_strategy_uid,
                        coin_futures_globals.short_position_id,
                        old_highest_price
                    )

                    qty = GeneralUtils.decimal_round(qty_sql,
                                                     coin_futures_globals.quantity_precision,
                                                     decimal.ROUND_DOWN
                                                     )

                    new_used_margin = GeneralUtils.decimal_round(
                        (qty * old_highest_price / coin_futures_globals.leverage),
                        coin_futures_globals.price_precision)

                    if coin_futures_globals.short_base_coin_investment >= new_used_margin:
                        limit_sell_order_info = await AsyncSafeRequest.wait_for_response(
                            CoinFuturesOrderUtils.place_limit_order,
                            old_highest_price,
                            SIDE_BUY,
                            qty
                        )
                        limit_sell_order_id = limit_sell_order_info["order_id"]
                        coin_futures_globals.short_active_orders[limit_sell_order_id] = limit_sell_order_info

                        order_info = await AsyncSafeRequest.wait_for_response(
                            CoinFuturesOrderUtils.get_limit_order_status,
                            coin_futures_globals.symbol,
                                limit_sell_order_id
                        )
                        self.coin_futures_sql_handler.grid_price_map_order(coin_futures_globals.short_position_id,order_info)
                        self.coin_futures_sql_handler.short_limit_order_sql_handle(order_info)


                        logger.info(f"活跃订单(加入平移后):{coin_futures_globals.short_active_orders}")

                        logger.info("网格上移，订单补单后的活跃订单")
                        CoinFuturesOrderUtils.print_orders(coin_futures_globals.short_active_orders)
                    else:
                        logger.info("空头仓位资金不足")

        # 更新索引（需要先将开始的订单grid_level向前移动1）
        self.update_grid_level_mapping(old_prices, new_grid_prices)
        logger.info(f"✅ 网格已上移一格，新网格价格: {coin_futures_globals.short_grid_prices}")

    async def short_position_shift_grid_down(self):
        """将网格下移一格"""
        if not coin_futures_globals.short_grid_prices or len(coin_futures_globals.short_grid_prices) < 2:
            raise ValueError("下移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = coin_futures_globals.short_grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]
        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📉 价格跌破网格，开始下移一格")
        # 只降低最低价格，其他价格保持不变
        new_grid_prices = [round(old_lowest_price / coin_futures_globals.short_grid_prices_ratio,
                                 coin_futures_globals.price_precision)] + coin_futures_globals.short_grid_prices[:-1]
        # 更新网格价格
        coin_futures_globals.short_grid_prices = new_grid_prices

        self.coin_futures_sql_handler.grid_price_move_index(coin_futures_globals.short_position_id,new_grid_prices)

        short_grid_parameters_history = coin_futures_globals.current_strategy_record.short_grid_parameters
        coin_futures_globals.grid_move_count += 1
        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": coin_futures_globals.short_grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": coin_futures_globals.short_grid_prices_ratio,  # 初始为0
            "grid_move_direction": "down",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": coin_futures_globals.short_grid_move_count  # 记录网格整体移动的次数（整数）。
        }
        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        short_grid_parameters_history.append(grid_json)
        coin_futures_globals.current_strategy_record.short_grid_parameters = short_grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(coin_futures_globals.current_strategy_uid,
                                                  short_grid_parameters=short_grid_parameters_history)

        # 撤销原来的最高价格卖单
        orders_to_cancel = []
        for order in coin_futures_globals.short_active_orders.values():
            # 允许小幅度价格误差
            if (order['type'] == 'SELL' and
                    abs(Decimal(order['price']) - Decimal(old_highest_price)) < Decimal("1e-8")):
                orders_to_cancel.append(order)
        if orders_to_cancel:
            highest_sell_order = orders_to_cancel[0]
            # 判断下面是否相等
            if highest_sell_order['price'] == old_prices[-1]:  # 列表的最后一个元素  再加一个条件grid_level = 网格数量-1

                logger.info("网格下移，订单取消前记录的活跃订单")
                CoinFuturesOrderUtils.print_orders(coin_futures_globals.short_active_orders)

                cancel_order_id = highest_sell_order['order_id']
                cancel_order_price = highest_sell_order['original_price']
                cancel_order_qty = highest_sell_order['original_qty']
                released_margin = GeneralUtils.decimal_round(
                    (cancel_order_price * cancel_order_qty / coin_futures_globals.leverage),
                    coin_futures_globals.price_precision)

                cancel_result = await AsyncSafeRequest.wait_for_response(
                    CoinFuturesOrderUtils.cancel_order_by_id,
                    cancel_order_id)

                if cancel_result:
                    logger.info("网格下移，订单取消后记录的活跃订单")
                    CoinFuturesOrderUtils.print_orders(coin_futures_globals.short_active_orders)

                    logger.info(f"🚫 撤销原最高价格卖单: {highest_sell_order['price']}")

                    coin_futures_globals.short_base_coin_investment += released_margin

                    self.account_asset_dao.update_by_id(coin_futures_globals.current_strategy_uid,
                                                        short_base_coin_investment=coin_futures_globals.short_base_coin_investment)


                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid,
                        cancel_order_id,
                        status="CANCELED",
                        grid_status="CANCELED",
                        now_base_coin_investment=coin_futures_globals.base_coin_investment,
                        now_trade_coin_investment=coin_futures_globals.trade_coin_investment
                    )

                else:
                    # raise ValueError("撤单失败")
                    logger.info("撤单失败")

                # # 在下一格(旧时最低价)挂入卖单
                # new_sell_price = old_lowest_price

                # 在这里校验一下订单即可避免最高价重复订单
                order_is_exists = CoinFuturesOrderUtils.has_active_order(
                    coin_futures_globals.short_active_orders,
                    old_lowest_price,
                    SIDE_SELL)
                if not order_is_exists:

                    # 计算以旧时最高价能购买的数量(保留三位小数)，金额相差不多，会出现sol不够还要买入
                    # sellable_qty = GeneralUtils.decimal_round((coin_futures_globals.each_buy_amount / old_lowest_price),
                    #                                           coin_futures_globals.step_size,
                    #                                           decimal.ROUND_DOWN)
                    # 从数据库获取对应价格点应该交易多少数量的交易币
                    qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                        coin_futures_globals.current_strategy_uid,
                        coin_futures_globals.short_position_id,
                        old_lowest_price
                    )

                    qty = GeneralUtils.decimal_round(qty_sql,
                                                     coin_futures_globals.quantity_precision,
                                                     decimal.ROUND_DOWN
                                                     )

                    if qty <= coin_futures_globals.trade_coin_investment:  # 确保有足够的币用于挂单
                        limit_buy_order_info = await AsyncSafeRequest.wait_for_response(
                            CoinFuturesOrderUtils.place_limit_order,
                            old_lowest_price,
                            SIDE_SELL,
                            qty)
                        limit_buy_order_id = limit_buy_order_info["order_id"]
                        coin_futures_globals.short_active_orders[limit_buy_order_id] = limit_buy_order_info

                        limit_order_history = await AsyncSafeRequest.wait_for_response(
                            CoinFuturesOrderUtils.get_limit_order_status,
                            coin_futures_globals.symbol,
                            limit_buy_order_id
                        )
                        self.coin_futures_sql_handler.grid_price_map_order(limit_buy_order_id, limit_order_history)
                        self.coin_futures_sql_handler.short_limit_order_sql_handle(limit_order_history)

                        logger.info("网格下移，订单补单后的活跃订单")
                        CoinFuturesOrderUtils.print_orders(coin_futures_globals.short_active_orders)
                    else:
                        logger.info("库存币不足!")
        # 更新索引（需要先将开始的订单grid_level向后移动一格）
        self.update_grid_level_mapping(old_prices, new_grid_prices)
        logger.info(f"✅ 网格已下移一格，新网格价格: {coin_futures_globals.short_grid_prices}")