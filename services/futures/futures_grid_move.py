import decimal
from datetime import datetime
from decimal import Decimal

from config import futures_globals
from repositories.account_asset_dao import AccountAssetDAO
from repositories.grid_prices_dao import GridPricesDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from repositories.trade_records_futures_dao import TradeRecordsFuturesDAO
from services.futures.futures_order_utils import FuturesOrderUtils
from services.futures.futures_sql_handler import FuturesSqlHandler

from utils.enums import *

from utils.json_utils import JsonUtils
from utils.logger import logger
from utils.async_request_utils import AsyncSafeRequest
from utils.client_utils import ClientUtils
from utils.general_utils import GeneralUtils


class FuturesGridMove:
    def __init__(self):
        self.trade_records_futures_dao = TradeRecordsFuturesDAO()
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.account_asset_dao = AccountAssetDAO()
        self.futures_sql_handler = FuturesSqlHandler()
        self.grid_prices_dao = GridPricesDAO()

    async def check_long_grid_shift_condition(self):
        logger.info("检查上移条件")
        # 获取交易对的当前价格
        current_price = await AsyncSafeRequest.wait_for_response(ClientUtils.update_market_price,
                                                                 futures_globals.symbol)

        """检查是否满足网格上移条件"""
        high_price, high_map_qty = self.grid_prices_dao.get_max_price_and_qty(
            futures_globals.current_strategy_uid,
            futures_globals.long_position_id
        )

        new_high_price = GeneralUtils.decimal_round((high_price * futures_globals.long_grid_prices_ratio),futures_globals.price_precision)
        # 当价格大于等于下一个价格节点时发生上移
        if current_price >= new_high_price and futures_globals.long_position_trailing_up:
            await self.long_position_shift_grid_up()  # 触发网格上移
            await self.place_long_condition_order()
            return True

        low_price, low_map_qty = self.grid_prices_dao.get_min_price_and_qty(
            futures_globals.current_strategy_uid,
            futures_globals.long_position_id
        )
        new_low_price = GeneralUtils.decimal_round((low_price / futures_globals.long_grid_prices_ratio),futures_globals.price_precision)
        if current_price <= new_low_price and futures_globals.long_position_trailing_down:
            await self.long_position_shift_grid_down()
            await self.place_long_condition_order()
            return True
        return False

    async def long_position_shift_grid_up(self):
        """将网格上移一格"""
        if not futures_globals.long_grid_prices or len(futures_globals.long_grid_prices) < 2:
            raise ValueError("上移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = futures_globals.long_grid_prices.copy()
        old_highest_price = Decimal(str(old_prices[-1]))
        old_lowest_price = Decimal(str(old_prices[0]))

        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📈 价格突破网格，开始上移一格")
        # 只增加最高价格，其他价格保持不变
        new_grid_prices = futures_globals.long_grid_prices[1:] + [
            round(old_highest_price * futures_globals.long_grid_prices_ratio, futures_globals.price_precision)]
        # 更新网格价格
        futures_globals.long_grid_prices = new_grid_prices

        # 更新数据库里的价格索引
        self.futures_sql_handler.grid_price_move_index(futures_globals.long_position_id,new_grid_prices,"LONG")

        long_grid_parameters_history = futures_globals.current_strategy_record.long_grid_parameters
        futures_globals.long_grid_move_count += 1

        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": futures_globals.long_grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": futures_globals.long_grid_prices_ratio,  # 初始为0
            "grid_move_direction": "up",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": futures_globals.long_grid_move_count  # 记录网格整体移动的次数（整数）。
        }
        # 更新网格价格快照历史数据
        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        long_grid_parameters_history.append(grid_json)
        futures_globals.current_strategy_record.long_grid_parameters = long_grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(futures_globals.current_strategy_uid,
                                                  long_grid_parameters=long_grid_parameters_history)

        futures_globals.long_grid_min_price = grid_parameters.get("grid_min_price")
        futures_globals.long_grid_max_price = grid_parameters.get("grid_max_price")

        # 撤销原来的最低价格买单
        orders_to_cancel = []
        for order in futures_globals.long_active_orders.values():
            if Decimal(order["original_price"]).quantize(futures_globals.tick_size) == Decimal(old_lowest_price).quantize(futures_globals.tick_size):
                orders_to_cancel.append(order)

        logger.info(f"准备撤销掉的订单信息：{orders_to_cancel}")

        if orders_to_cancel:
            lowest_buy_order = orders_to_cancel[0]

            logger.info("网格上移，订单取消前记录的活跃订单")
            cancel_order_id = lowest_buy_order['order_id']
            cancel_order_price = Decimal(lowest_buy_order['original_price'])
            cancel_order_qty = Decimal(lowest_buy_order['original_qty'])
            released_margin = GeneralUtils.decimal_round(
                (cancel_order_price * cancel_order_qty / futures_globals.leverage),
                futures_globals.price_precision)


            cancel_result = await AsyncSafeRequest.wait_for_response(FuturesOrderUtils.cancel_order_by_id,
                                                                     futures_globals.symbol,
                                                                     cancel_order_id)
            if cancel_result:
                # 将订单改为非活跃状态
                logger.info(f"订单 {cancel_order_id} 撤销成功 ✅")
                logger.info("网格上移，订单取消后记录的活跃订单")
                logger.info(f"🚫 撤销原最低价格买单: {cancel_order_price}")
                futures_globals.long_base_coin_investment += released_margin  # 释放资金

                self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                                    long_base_coin_investment=futures_globals.long_base_coin_investment)
                self.trade_records_futures_dao.update_order_record(
                    futures_globals.current_strategy_uid,
                    cancel_order_id,
                    status="CANCELED",
                    grid_status="CANCELED",
                    now_long_base_coin_investment=futures_globals.long_base_coin_investment,
                    now_long_trade_coin_investment=futures_globals.long_trade_coin_investment
                )
                # 从活跃订单集合里去除
                futures_globals.long_active_orders.pop(cancel_order_id, None)

            else:
                pass
            # 在这里校验一下订单即可避免最高价重复订单
            order_is_exists = FuturesOrderUtils.has_active_order(futures_globals.long_active_orders,old_highest_price, SIDE_BUY)
            if not order_is_exists:
                # 从数据库获取对应价格点应该交易多少数量的交易币
                qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                    futures_globals.current_strategy_uid,
                    futures_globals.long_position_id,
                    old_highest_price
                )
                logger.info(f"数据库获取到的数量是{qty_sql}，类型是 {type(qty_sql)}")

                qty = GeneralUtils.decimal_round(qty_sql,
                                                 futures_globals.quantity_precision,
                                                 decimal.ROUND_DOWN
                                                 )
                logger.info(f"计算后获取到的数量是{qty}，类型是 {type(qty)}")
                logger.info(f"old_highest_price的：{old_highest_price}，类型是 {type(old_highest_price)}")

                new_used_margin =  GeneralUtils.decimal_round(
                    (old_highest_price * qty / futures_globals.leverage),
                    futures_globals.price_precision)

                if futures_globals.long_base_coin_investment >= new_used_margin:
                    logger.info("开始补单")

                    limit_buy_order_info = await AsyncSafeRequest.wait_for_response(
                        FuturesOrderUtils.place_limit_order,
                        symbol=futures_globals.symbol,
                        position_side=POSITION_SIDE_LONG,
                        price=old_highest_price,
                        side=SIDE_BUY,
                        quantity=qty
                    )
                    limit_buy_order_id = limit_buy_order_info["orderId"]
                    logger.info(f"补单完成，订单id为{limit_buy_order_id}")

                    order_info =  await AsyncSafeRequest.wait_for_response(
                        FuturesOrderUtils.get_limit_order_status,
                        futures_globals.symbol,
                        limit_buy_order_id
                    )
                    futures_globals.long_active_orders[limit_buy_order_id] = order_info
                    self.futures_sql_handler.grid_price_map_order(futures_globals.long_position_id,order_info)
                    self.futures_sql_handler.long_limit_order_sql_handle(order_info)
                    logger.info("网格上移，订单补单后的活跃订单")
                    FuturesOrderUtils.print_orders(futures_globals.long_active_orders)

        logger.info(f"✅ 网格已上移一格，新网格价格: {futures_globals.long_grid_prices}")

    async def long_position_shift_grid_down(self):
        """将网格下移一格"""
        if not futures_globals.long_grid_prices or len(futures_globals.long_grid_prices) < 2:
            raise ValueError("下移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = futures_globals.long_grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]
        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📉 价格跌破网格，开始下移一格")

        # 只降低最低价格，其他价格保持不变
        new_grid_prices = [round(old_lowest_price / futures_globals.long_grid_prices_ratio,
                                 futures_globals.price_precision)] + futures_globals.long_grid_prices[:-1]

        # 更新网格价格
        futures_globals.long_grid_prices = new_grid_prices

        self.futures_sql_handler.grid_price_move_index(futures_globals.long_position_id,new_grid_prices,"LONG")

        long_grid_parameters_history = futures_globals.current_strategy_record.long_grid_parameters
        futures_globals.long_grid_move_count += 1
        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": futures_globals.long_grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": futures_globals.long_grid_prices_ratio,  # 初始为0
            "grid_move_direction": "down",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": futures_globals.long_grid_move_count  # 记录网格整体移动的次数（整数）。
        }

        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        long_grid_parameters_history.append(grid_json)
        futures_globals.current_strategy_record.long_grid_parameters = long_grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(futures_globals.current_strategy_uid,
                                                  long_grid_parameters=long_grid_parameters_history)

        # 撤销原来的最高价格卖单
        orders_to_cancel = []
        for order in futures_globals.long_active_orders.values():
            # 允许小幅度价格误差
            if Decimal(order["original_price"]).quantize(futures_globals.tick_size) == Decimal(
                        old_highest_price).quantize(futures_globals.tick_size):
                orders_to_cancel.append(order)

        if orders_to_cancel:
            highest_sell_order = orders_to_cancel[0]
            logger.info("网格下移，订单取消前记录的活跃订单")

            cancel_order_id = highest_sell_order['order_id']
            cancel_order_price = highest_sell_order['original_price']
            cancel_order_qty = Decimal(highest_sell_order['original_qty'])

            released_margin = GeneralUtils.decimal_round(
                (cancel_order_price * cancel_order_qty / futures_globals.leverage),
                futures_globals.price_precision)

            cancel_result = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.cancel_order_by_id,
                futures_globals.symbol,
                cancel_order_id)

            if cancel_result:
                logger.info("网格下移，订单取消后记录的活跃订单")
                FuturesOrderUtils.print_orders(futures_globals.long_active_orders)
                logger.info(f"🚫 撤销原最高价格卖单: {highest_sell_order['price']}")
                # 计算释放的交易币数量
                futures_globals.long_trade_coin_investment += cancel_order_qty
                self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                                    long_trade_coin_investment=futures_globals.long_trade_coin_investment)
                self.trade_records_futures_dao.update_order_record(
                    futures_globals.current_strategy_uid,
                    cancel_order_id,
                    status="CANCELED",
                    grid_status="CANCELED",
                    now_long_base_coin_investment=futures_globals.long_base_coin_investment,
                    now_long_trade_coin_investment=futures_globals.long_trade_coin_investment
                )
                # 从活跃订单集合里去除
                futures_globals.long_active_orders.pop(cancel_order_id, None)
            else:
                # raise ValueError("撤单失败")
                logger.info("撤单失败")
            # # 在下一格(旧时最低价)挂入卖单
            # new_sell_price = old_lowest_price

            # 在这里校验一下订单即可避免最高价重复订单
            order_is_exists = FuturesOrderUtils.has_active_order(
                futures_globals.long_active_orders,
                old_lowest_price,
                SIDE_SELL
            )
            if not order_is_exists:
                # 计算以旧时最高价能购买的数量(保留三位小数)，金额相差不多，会出现sol不够还要买入
                # sellable_qty = GeneralUtils.decimal_round((futures_globals.each_buy_amount / new_sell_price),
                #                                           futures_globals.step_size,
                #                                           decimal.ROUND_DOWN)
                # 从数据库获取对应价格点应该交易多少数量的交易币
                qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                    futures_globals.current_strategy_uid,
                    futures_globals.long_position_id,
                    old_lowest_price
                )
                qty = GeneralUtils.decimal_round(qty_sql,
                                                 futures_globals.quantity_precision,
                                                 decimal.ROUND_DOWN
                                                 )
                if qty <= futures_globals.long_trade_coin_investment:  # 确保有足够的币用于挂单
                    long_limit_order_info = await AsyncSafeRequest.wait_for_response(
                        FuturesOrderUtils.place_limit_order,
                        symbol=futures_globals.symbol,
                        position_side=POSITION_SIDE_LONG,
                        price=old_lowest_price,
                        side=SIDE_SELL,
                        quantity=qty
                    )
                    long_limit_order_id = long_limit_order_info.get("orderId")

                    limit_order_history = await AsyncSafeRequest.wait_for_response(
                        FuturesOrderUtils.get_limit_order_status,
                        futures_globals.symbol,
                        long_limit_order_id
                    )

                    futures_globals.long_active_orders[long_limit_order_id] = limit_order_history
                    self.futures_sql_handler.grid_price_map_order(long_limit_order_id, limit_order_history)
                    self.futures_sql_handler.long_limit_order_sql_handle(limit_order_history)
                else:
                    logger.info("库存币不足!")
        # 更新索引（需要先将开始的订单grid_level向后移动一格）

        logger.info(f"✅ 网格已下移一格，新网格价格: {futures_globals.long_grid_prices}")

    def update_grid_level_mapping(self, old_prices, new_prices):
        """更新所有订单和持仓的网格级别映射"""
        # 创建旧价格到新网格级别的映射字典
        price_to_new_level = {price: idx for idx, price in enumerate(new_prices)}

        for order_id, order in futures_globals.long_active_orders.items():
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
                                                                 futures_globals.symbol)

        """检查是否满足网格上移条件"""
        high_price, high_map_qty = self.grid_prices_dao.get_max_price_and_qty(
            futures_globals.current_strategy_uid,
            futures_globals.short_position_id
        )
        new_high_price = GeneralUtils.decimal_round(
            (high_price * futures_globals.short_grid_prices_ratio),
            futures_globals.price_precision)

        if current_price >= new_high_price and futures_globals.short_position_trailing_up:
            await self.short_position_shift_grid_up()  # 触发网格上移
            await self.place_short_condition_order()
            return True

        low_price, low_map_qty = self.grid_prices_dao.get_min_price_and_qty(
            futures_globals.current_strategy_uid,
            futures_globals.short_position_id
        )
        new_low_price = GeneralUtils.decimal_round((low_price / futures_globals.short_grid_prices_ratio),futures_globals.price_precision)
        if current_price <= new_low_price and futures_globals.short_position_trailing_down:
            await self.short_position_shift_grid_down()
            await self.place_short_condition_order()
            return True

        return False

    async def short_position_shift_grid_up(self):
        """将网格上移一格"""
        if not futures_globals.short_grid_prices or len(futures_globals.short_grid_prices) < 2:
            raise ValueError("上移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = futures_globals.short_grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]

        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📈 价格突破网格，开始上移一格")
        # 只增加最高价格，其他价格保持不变
        new_grid_prices = futures_globals.short_grid_prices[1:] + [
            round(old_highest_price * futures_globals.short_grid_prices_ratio, futures_globals.price_precision)]
        # 更新网格价格
        futures_globals.short_grid_prices = new_grid_prices

        # 更新数据库里的价格索引
        self.futures_sql_handler.grid_price_move_index(futures_globals.short_position_id,new_grid_prices,"SHORT")

        short_grid_parameters_history = futures_globals.current_strategy_record.short_grid_parameters
        futures_globals.short_grid_move_count += 1

        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": futures_globals.short_grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": futures_globals.short_grid_prices_ratio,  # 初始为0
            "grid_move_direction": "up",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": futures_globals.short_grid_move_count  # 记录网格整体移动的次数（整数）。
        }
        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        short_grid_parameters_history.append(grid_json)
        futures_globals.current_strategy_record.short_grid_parameters = short_grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(futures_globals.current_strategy_uid,
                                                  short_grid_parameters=short_grid_parameters_history)

        # 撤销原来的最低价格买单
        orders_to_cancel = []
        for order in futures_globals.short_active_orders.values():

            if Decimal(order["original_price"]).quantize(futures_globals.tick_size) == Decimal(old_lowest_price).quantize(futures_globals.tick_size):
                orders_to_cancel.append(order)

        logger.info(f"准备撤销掉的订单信息：{orders_to_cancel}")

        if orders_to_cancel:
            lowest_buy_order = orders_to_cancel[0]

            logger.info("网格上移，订单取消前记录的活跃订单")
            cancel_order_id = lowest_buy_order['order_id']
            cancel_order_price = lowest_buy_order['original_price']
            cancel_order_qty = lowest_buy_order['original_qty']
            released_margin = GeneralUtils.decimal_round(
                (cancel_order_price * cancel_order_qty / futures_globals.leverage),
                futures_globals.price_precision)
            cancel_result = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.cancel_order_by_id,
                futures_globals.symbol,
                cancel_order_id)
            if cancel_result:
                # 将订单改为非活跃状态
                logger.info(f"订单 {cancel_order_id} 撤销成功 ✅")
                logger.info("网格上移，订单取消后记录的活跃订单")
                logger.info(f"🚫 撤销原最低价格买单: {cancel_order_price}")
                futures_globals.short_trade_coin_investment -= cancel_order_qty  # 释放数量
                self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                                    short_trade_coin_investment=futures_globals.short_trade_coin_investment)
                self.trade_records_futures_dao.update_order_record(
                    futures_globals.current_strategy_uid,
                    cancel_order_id,
                    status="CANCELED",
                    grid_status="CANCELED",
                    now_short_base_coin_investment=futures_globals.short_base_coin_investment,
                    now_short_trade_coin_investment=futures_globals.short_trade_coin_investment
                )
                # 从活跃订单集合里去除
                futures_globals.short_active_orders.pop(cancel_order_id, None)
            else:
                pass
            # 在这里校验一下订单即可避免最高价重复订单
            order_is_exists = FuturesOrderUtils.has_active_order(
                futures_globals.short_active_orders,
                old_highest_price,
                SIDE_BUY
            )
            if not order_is_exists:
                # 从数据库获取对应价格点应该交易多少数量的交易币
                qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                    futures_globals.current_strategy_uid,
                    futures_globals.short_position_id,
                    old_highest_price
                )
                qty = GeneralUtils.decimal_round(qty_sql,
                                                 futures_globals.quantity_precision,
                                                 decimal.ROUND_DOWN
                                                 )
                new_used_margin = GeneralUtils.decimal_round(
                    (qty * old_highest_price / futures_globals.leverage),
                    futures_globals.price_precision)
                if futures_globals.short_base_coin_investment >= new_used_margin:
                    limit_sell_order_info = await AsyncSafeRequest.wait_for_response(
                        FuturesOrderUtils.place_limit_order,
                        symbol=futures_globals.symbol,
                        position_side=POSITION_SIDE_SHORT,
                        price=old_highest_price,
                        side=SIDE_BUY,
                        quantity=qty
                    )
                    limit_sell_order_id = limit_sell_order_info["order_id"]
                    order_info = await AsyncSafeRequest.wait_for_response(
                        FuturesOrderUtils.get_limit_order_status,
                        futures_globals.symbol,
                            limit_sell_order_id
                    )
                    futures_globals.short_active_orders[limit_sell_order_id] = order_info
                    self.futures_sql_handler.grid_price_map_order(futures_globals.short_position_id,order_info)
                    self.futures_sql_handler.short_limit_order_sql_handle(order_info)
                    logger.info(f"活跃订单(加入平移后):{futures_globals.short_active_orders}")
                    logger.info("网格上移，订单补单后的活跃订单")
                    FuturesOrderUtils.print_orders(futures_globals.short_active_orders)
                else:
                    logger.info("空头仓位资金不足")
        logger.info(f"✅ 网格已上移一格，新网格价格: {futures_globals.short_grid_prices}")

    async def short_position_shift_grid_down(self):
        """将网格下移一格"""
        if not futures_globals.short_grid_prices or len(futures_globals.short_grid_prices) < 2:
            raise ValueError("下移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = futures_globals.short_grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]
        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📉 价格跌破网格，开始下移一格")
        # 只降低最低价格，其他价格保持不变
        new_grid_prices = [round(old_lowest_price / futures_globals.short_grid_prices_ratio,
                                 futures_globals.price_precision)] + futures_globals.short_grid_prices[:-1]
        # 更新网格价格
        futures_globals.short_grid_prices = new_grid_prices

        self.futures_sql_handler.grid_price_move_index(futures_globals.short_position_id,new_grid_prices,"SHORT")

        short_grid_parameters_history = futures_globals.current_strategy_record.short_grid_parameters
        futures_globals.short_grid_move_count += 1
        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": futures_globals.short_grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": futures_globals.short_grid_prices_ratio,  # 初始为0
            "grid_move_direction": "down",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": futures_globals.short_grid_move_count  # 记录网格整体移动的次数（整数）。
        }
        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        short_grid_parameters_history.append(grid_json)
        futures_globals.current_strategy_record.short_grid_parameters = short_grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(futures_globals.current_strategy_uid,
                                                  short_grid_parameters=short_grid_parameters_history)

        # 撤销原来的最高价格卖单
        orders_to_cancel = []
        for order in futures_globals.short_active_orders.values():
            if Decimal(order["original_price"]).quantize(futures_globals.tick_size) == Decimal(
                        old_highest_price).quantize(futures_globals.tick_size):
                orders_to_cancel.append(order)

        if orders_to_cancel:
            highest_sell_order = orders_to_cancel[0]
            logger.info("网格下移，订单取消前记录的活跃订单")
            FuturesOrderUtils.print_orders(futures_globals.short_active_orders)
            cancel_order_id = highest_sell_order['order_id']
            cancel_order_price = highest_sell_order['original_price']
            cancel_order_qty = highest_sell_order['original_qty']
            released_margin = GeneralUtils.decimal_round(
                (cancel_order_price * cancel_order_qty / futures_globals.leverage),
                futures_globals.price_precision)
            cancel_result = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.cancel_order_by_id,
                futures_globals.symbol,
                cancel_order_id)
            if cancel_result:
                logger.info("网格下移，订单取消后记录的活跃订单")
                FuturesOrderUtils.print_orders(futures_globals.short_active_orders)
                logger.info(f"🚫 撤销原最高价格卖单: {cancel_order_price}")
                futures_globals.short_base_coin_investment += released_margin
                self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                                    short_base_coin_investment=futures_globals.short_base_coin_investment)
                self.trade_records_futures_dao.update_order_record(
                    futures_globals.current_strategy_uid,
                    cancel_order_id,
                    status="CANCELED",
                    grid_status="CANCELED",
                    now_short_base_coin_investment=futures_globals.short_base_coin_investment,
                    now_short_trade_coin_investment=futures_globals.short_trade_coin_investment
                )
                # 从活跃订单集合里去除
                futures_globals.short_active_orders.pop(cancel_order_id, None)
            else:
                # raise ValueError("撤单失败")
                logger.info("撤单失败")
            # # 在下一格(旧时最低价)挂入卖单
            # new_sell_price = old_lowest_price
            # 在这里校验一下订单即可避免最高价重复订单
            order_is_exists = FuturesOrderUtils.has_active_order(
                futures_globals.short_active_orders,
                old_lowest_price,
                SIDE_SELL)
            if not order_is_exists:
                # 计算以旧时最高价能购买的数量(保留三位小数)，金额相差不多，会出现sol不够还要买入
                # sellable_qty = GeneralUtils.decimal_round((futures_globals.each_buy_amount / old_lowest_price),
                #                                           futures_globals.step_size,
                #                                           decimal.ROUND_DOWN)
                # 从数据库获取对应价格点应该交易多少数量的交易币
                qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                    futures_globals.current_strategy_uid,
                    futures_globals.short_position_id,
                    old_lowest_price
                )
                qty = GeneralUtils.decimal_round(qty_sql,
                                                 futures_globals.quantity_precision,
                                                 decimal.ROUND_DOWN
                                                 )
                if qty <= futures_globals.trade_coin_investment:  # 确保有足够的币用于挂单
                    limit_buy_order_info = await AsyncSafeRequest.wait_for_response(
                        FuturesOrderUtils.place_limit_order,
                        symbol=futures_globals.symbol,
                        position_side=POSITION_SIDE_SHORT,
                        price=old_lowest_price,
                        side=SIDE_SELL,
                        quantity=qty
                        )
                    limit_buy_order_id = limit_buy_order_info["order_id"]

                    limit_order_history = await AsyncSafeRequest.wait_for_response(
                        FuturesOrderUtils.get_limit_order_status,
                        futures_globals.symbol,
                        limit_buy_order_id
                    )

                    futures_globals.short_active_orders[limit_buy_order_id] = limit_order_history
                    self.futures_sql_handler.grid_price_map_order(limit_buy_order_id, limit_order_history)
                    self.futures_sql_handler.short_limit_order_sql_handle(limit_order_history)
                    logger.info("网格下移，订单补单后的活跃订单")
                    FuturesOrderUtils.print_orders(futures_globals.short_active_orders)
                else:
                    logger.info("库存币不足!")
        logger.info(f"✅ 网格已下移一格，新网格价格: {futures_globals.short_grid_prices}")



    async def place_long_condition_order(self):

        await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.cancel_order_by_id,
            futures_globals.symbol,
            futures_globals.long_take_profit_order_id)

        await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.cancel_order_by_id,
            futures_globals.symbol,
            futures_globals.long_stop_loss_order_id)


        # temp_long_take_profit_order_id = futures_globals.long_take_profit_order_id
        # temp_long_stop_loss_order_id = futures_globals.long_stop_loss_order_id

        # 止盈委托价格
        futures_globals.take_profit_order_price = GeneralUtils.decimal_round(
            (futures_globals.long_grid_max_price * futures_globals.long_grid_prices_ratio ** futures_globals.levels),
            futures_globals.price_precision)

        # 止损委托价格
        futures_globals.long_stop_loss_order_price = GeneralUtils.decimal_round(
            (futures_globals.long_grid_min_price / futures_globals.long_grid_prices_ratio ** futures_globals.levels),
            futures_globals.price_precision)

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




    async def place_short_condition_order(self):
        temp_short_take_profit_order_id = futures_globals.short_take_profit_order_id
        temp_short_stop_loss_order_id = futures_globals.short_stop_loss_order_id

        take_profit_cancel_result = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.cancel_order_by_id,
            futures_globals.symbol,
            temp_short_take_profit_order_id)

        stop_loss_cancel_result = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.cancel_order_by_id,
            futures_globals.symbol,
            temp_short_stop_loss_order_id)

        # 止盈委托价格
        futures_globals.take_profit_order_price = GeneralUtils.decimal_round(
            (futures_globals.short_grid_max_price * futures_globals.short_grid_prices_ratio ** futures_globals.levels),
            futures_globals.price_precision)

        # 止损委托价格
        futures_globals.stop_loss_order_price = GeneralUtils.decimal_round(
            (futures_globals.grid_min_price / futures_globals.short_grid_prices_ratio ** futures_globals.levels),
            futures_globals.price_precision)

        # 创建止盈平仓单
        take_profit_order = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.place_take_profit_order_market,
            futures_globals.symbol,
            SIDE_BUY,
            POSITION_SIDE_SHORT,
            futures_globals.stop_loss_order_price
        )
        futures_globals.short_take_profit_order_id = take_profit_order.get("orderId")
        # 创建止损平仓单
        stop_loss_order = await AsyncSafeRequest.wait_for_response(
            FuturesOrderUtils.place_stop_loss_order_market,
            futures_globals.symbol,
            SIDE_BUY,
            POSITION_SIDE_SHORT,
            futures_globals.take_profit_order_price
        )

        futures_globals.short_stop_loss_order_id = stop_loss_order.get("orderId")









