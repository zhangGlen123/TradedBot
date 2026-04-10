import asyncio
import decimal
from decimal import Decimal

from repositories.grid_prices_dao import GridPricesDAO
from repositories.trade_records_futures_dao import TradeRecordsFuturesDAO
from services.futures.futures_grid_move import FuturesGridMove
from services.futures.futures_order_utils import FuturesOrderUtils
from services.futures.futures_sql_handler import FuturesSqlHandler

from utils.async_request_utils import AsyncSafeRequest

from utils.general_utils import GeneralUtils
from utils.logger import logger
from config import futures_globals

from utils.enums import *

class FuturesLoopTrading:

    def __init__(self):
        self.futures_sql_handler = FuturesSqlHandler()
        self.trade_records_futures_dao = TradeRecordsFuturesDAO()
        self.futures_grid_move = FuturesGridMove()
        self.grid_prices_dao = GridPricesDAO()


    async def loop_long(self):
        while True:
            await self.loop_long_order()
            await self.futures_grid_move.check_long_grid_shift_condition()
            await asyncio.sleep(5)

    async def loop_short(self):
        while True:
            await self.loop_short_order()
            await self.futures_grid_move.check_short_grid_shift_condition()
            await asyncio.sleep(60)


    async def loop_long_order(self):
        logger.info("循环查询开始")
        for order_id in list(futures_globals.long_active_orders.keys()):

            status_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_limit_order_status,
                futures_globals.symbol,
                order_id)

            if not status_info:
                logger.info(f"订单 {order_id} 查询失败")
                continue

            order_status = status_info["status"]

            if order_status in ["CANCELED", "CANCELLED","REJECTED", "EXPIRED"]:
                logger.info(f"订单 {order_id} 已取消/拒单/过期，清理...")
                futures_globals.long_active_orders.pop(order_id, None)
                continue
            elif order_status != "FILLED":
                # logger.info(f"订单 {order_id} 状态: {order_status}，继续等待")
                continue

            # 经过上面的if语句判断，如果能执行到这里就代表订单一定是完成状态了，获取完成订单详情
            filled_order_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_filled_order_status,
                futures_globals.symbol,
                order_id)
            # 获取仓位详情
            position_info =await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_position_info,
                futures_globals.symbol)

            # 针对已完成订单信息记录的处理
            self.futures_sql_handler.long_filled_order_sql_handle(position_info,filled_order_info)

            # 到这里就是 FILLED
            logger.info(f"订单 {order_id} 已完成，进行处理...")
            await self._handle_filled_long_order(filled_order_info)

            futures_globals.long_active_orders.pop(order_id, None)



    async def _handle_filled_long_order(self, filled_order_info):
        logger.info("现在是开始处理完成订单")
        order_id = filled_order_info.get("order_id")
        logger.info(f"获取到完成订单的id为{order_id}")
        side = filled_order_info["side"]
        logger.info(f"获取到完成订单的方向为{side}")
        old_price1 = Decimal(filled_order_info.get("original_price"))
        old_price = GeneralUtils.decimal_round(old_price1,
                                               futures_globals.price_precision,
                                               decimal.ROUND_HALF_UP)
        prices = sorted(futures_globals.long_grid_prices)

        logger.info(f"old_price1={old_price1}, grid_prices={prices}")
        logger.info(f"old_price={old_price}, grid_prices={prices}")
        # 在获取所有已完成的订单记录，逐一排查对比有没有相邻网格价格的订单
        filled_order_list = self.trade_records_futures_dao.get_all_filled_orders(
            futures_globals.long_position_id,
            futures_globals.current_strategy_uid,
            futures_globals.symbol
        )

        logger.info(f"打印已完成订单的信息{filled_order_list}")

        if old_price not in prices:
            logger.info(f"订单价格 {old_price} 不在网格数组中")
            return

        if side == SIDE_BUY:
            logger.info(f"处理的完成订单是买订单")
            next_idx = prices.index(old_price) + 1
            logger.info(f"下一个价格索引为{next_idx}")
            if next_idx >= len(prices):
                logger.info(f"订单价格 {old_price} 已经是最后一个，没有下一个价格")
                return
            next_price = prices[next_idx]
            logger.info(f"下一个价格为{next_price}")

            for filled_order in filled_order_list:
                logger.info(f"进入了交易对匹配的循环")
                if (filled_order.pair_order_id is None and filled_order.side == SIDE_SELL
                        and filled_order.avg_price == next_price):
                    filled_order_id = filled_order.order_id
                    logger.info(f"有符合交易对匹配的订单了，id为{filled_order_id}")
                    self.trade_records_futures_dao.update_order_record(
                        futures_globals.current_strategy_uid, order_id,
                        pair_order_id=filled_order_id
                    )
                    self.trade_records_futures_dao.update_order_record(
                        futures_globals.current_strategy_uid, filled_order_id,
                        pair_order_id=order_id
                    )

            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.long_position_id,
                next_price
            )
            logger.info(f"从数据库获取下一个价格应该交易的数量为{qty_sql}")
            qty = GeneralUtils.decimal_round(qty_sql,
                                             futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN)

            logger.info(f"对数据库获取到的数据做精度处理后{qty}")

            order_exist = FuturesOrderUtils.order_exists(
                futures_globals.long_active_orders,
                next_price,
                qty,
                SIDE_SELL)

            if order_exist:
                logger.info(f"已有相同卖单: 价格 {next_price}, 数量 {qty}，跳过下单")
                return
            logger.info(f"验证通过，订单不存在，开始下单，订单参数为next_price={next_price}, qty={qty}")
            order_info = await self._safe_place_order_forever(
                SIDE_SELL,
                next_price,
                qty,
                futures_globals.margin_type,
                POSITION_SIDE_LONG
            )

            if not order_info:
                return  # 下单失败就直接退出，不加进 active_orders
            else:
                logger.info(f"下单完成，对挂单信息进行处理")
                long_limit_order_id = order_info.get("orderId")
                limit_order_history = await AsyncSafeRequest.wait_for_response(
                    FuturesOrderUtils.get_limit_order_status,
                futures_globals.symbol,
                    long_limit_order_id
                )

                futures_globals.long_active_orders[order_info["orderId"]] = limit_order_history
                self.futures_sql_handler.long_limit_order_sql_handle(limit_order_history)

                logger.info(f"买单完成，完成单的价格为{old_price}，补单价格为{next_price}")

        else:  # SELL
            logger.info(f"处理的完成订单是卖订单")
            prev_idx = prices.index(old_price) - 1
            logger.info(f"上一个价格索引为{prev_idx}")

            if prev_idx < 0:
                logger.info(f"订单价格 {old_price} 已经是第一个，没有前一个价格")
                return
            prev_price = prices[prev_idx]
            logger.info(f"上一个价格为{prev_price}")

            for filled_order in filled_order_list:
                logger.info(f"进入了交易对匹配的循环")
                if (filled_order.pair_order_id is None and filled_order.side == SIDE_BUY
                        and filled_order.avg_price == prev_price):

                    filled_order_id = filled_order.order_id

                    logger.info(f"有符合交易对匹配的订单了，id为{filled_order_id}")

                    self.trade_records_futures_dao.update_order_record(
                        futures_globals.current_strategy_uid,
                        order_id,
                        pair_order_id=filled_order_id
                    )
                    self.trade_records_futures_dao.update_order_record(
                        futures_globals.current_strategy_uid, filled_order_id,
                        pair_order_id=order_id
                    )

            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.long_position_id,
                prev_price
            )
            logger.info(f"从数据库获取下一个价格应该交易的数量为{qty_sql}")
            qty = GeneralUtils.decimal_round(qty_sql,
                                             futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN)
            logger.info(f"对数据库获取到的数据做精度处理后{qty}")

            order_exist = FuturesOrderUtils.order_exists(
                futures_globals.long_active_orders,
                prev_price,
                qty,
                SIDE_BUY
            )

            if order_exist:
                logger.info(f"已有相同买单: 价格 {prev_price}, 数量 {qty}，跳过下单")
                return
            logger.info(f"验证通过，订单不存在，开始下单，订单参数为next_price={prev_price}, qty={qty}")

            order_info = await self._safe_place_order_forever(
                SIDE_BUY,
                prev_price,
                qty,
                futures_globals.margin_type,
                POSITION_SIDE_LONG
            )

            if not order_info:
                return  # 下单失败就直接退出，不加进 active_orders
            else:
                logger.info(f"下单完成，对挂单信息进行处理")
                long_limit_order_id = order_info.get("orderId")
                limit_order_history = await AsyncSafeRequest.wait_for_response(
                    FuturesOrderUtils.get_limit_order_status,
                futures_globals.symbol,
                    long_limit_order_id
                )

                futures_globals.long_active_orders[order_info["orderId"]] = limit_order_history
                self.futures_sql_handler.long_limit_order_sql_handle(limit_order_history)

                logger.info(f"卖单完成，完成单的价格为{old_price}，补单价格为{prev_price}")



    async def _safe_place_order_forever(self,side, price, qty,margin_type,position_side):
        while True:
            order_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.place_limit_order,
                futures_globals.symbol,
                side,
                price,
                qty,
                position_side
            )
            if order_info and "orderId" in order_info:
                return order_info
            logger.warning(f"下单失败，重试中... side={side}, price={price}, qty={qty}")
            await asyncio.sleep(2)

    async def loop_short_order(self):
        for order_id in list(futures_globals.short_active_orders.keys()):
            status_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_limit_order_status,
                futures_globals.symbol,
                order_id
            )
            if not status_info:
                logger.info(f"订单 {order_id} 查询失败")
                continue

            order_status = status_info["status"]

            if order_status in ["CANCELED", "REJECTED", "EXPIRED"]:
                logger.info(f"订单 {order_id} 已取消/拒单/过期，清理...")
                futures_globals.short_active_orders.pop(order_id, None)
                continue
            elif order_status != "FILLED":
                # logger.info(f"订单 {order_id} 状态: {order_status}，继续等待")
                continue

            # 获取已完成订单的信息
            filled_order_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_filled_order_status,
                futures_globals.symbol,
                order_id
            )
            # 获取仓位详情
            position_info = await AsyncSafeRequest.wait_for_response(
                FuturesOrderUtils.get_position_info,
                futures_globals.symbol)

            # 针对已完成订单信息记录的处理
            self.futures_sql_handler.short_filled_order_sql_handle(position_info, filled_order_info)

            # 到这里就是 FILLED
            logger.info(f"订单 {order_id} 已完成，进行处理...")
            await self._handle_filled_short_order(filled_order_info)
            futures_globals.short_active_orders.pop(order_id, None)


    async def _handle_filled_short_order(self, filled_order_info):

        order_id = filled_order_info.get("order_id")
        side = filled_order_info["side"]
        old_price1 = Decimal(filled_order_info.get("original_price"))
        old_price = GeneralUtils.decimal_round(old_price1, futures_globals.price_precision, decimal.ROUND_HALF_UP)
        prices = sorted(futures_globals.short_grid_prices)

        # 获取所有已完成的订单记录，逐一排查对比有没有相邻网格价格的订单
        filled_order_list = self.trade_records_futures_dao.get_all_filled_orders(
            futures_globals.short_position_id,
            futures_globals.current_strategy_uid,
            futures_globals.symbol
        )

        if old_price not in prices:
            logger.info(f"订单价格 {old_price} 不在网格数组中")
            return

        if side == SIDE_BUY:
            next_idx = prices.index(old_price) + 1
            if next_idx >= len(prices):
                logger.info(f"订单价格 {old_price} 已经是最后一个，没有下一个价格")
                return
            next_price = prices[next_idx]

            for filled_order in filled_order_list:
                if (filled_order.pair_order_id is None and filled_order.side == SIDE_SELL
                        and filled_order.avg_price == next_price):
                    filled_order_id = filled_order.order_id

                    self.trade_records_futures_dao.update_order_record(
                        futures_globals.current_strategy_uid, order_id,
                        pair_order_id=filled_order_id
                    )
                    self.trade_records_futures_dao.update_order_record(
                        futures_globals.current_strategy_uid, filled_order_id,
                        pair_order_id=order_id
                    )

            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.short_position_id,
                next_price
            )
            qty = GeneralUtils.decimal_round(qty_sql,
                                             futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN)

            order_exist = FuturesOrderUtils.order_exists(
                futures_globals.short_active_orders,
                next_price,
                qty,
                SIDE_SELL)

            if order_exist:
                logger.info(f"已有相同卖单: 价格 {next_price}, 数量 {qty}，跳过下单")
                return

            # order_info = FuturesOrderUtils.place_limit_order(
            #     futures_globals.symbol, SIDE_SELL, next_price, qty,
            #     futures_globals.leverage, "ISOLATED", "SHORT"
            # )

            order_info = await self._safe_place_order_forever(
                SIDE_SELL,
                next_price,
                qty,
                futures_globals.margin_type,
                POSITION_SIDE_SHORT
            )

            if not order_info:
                return  # 下单失败就直接退出，不加进 active_orders
            else:
                short_limit_order_id = order_info.get("orderId")
                limit_order_history = await AsyncSafeRequest.wait_for_response(
                    FuturesOrderUtils.get_limit_order_status,
                    futures_globals.symbol,
                    short_limit_order_id)

                self.futures_sql_handler.short_limit_order_sql_handle(limit_order_history)
                futures_globals.short_active_orders[order_info["orderId"]] = limit_order_history
                logger.info(f"买单完成，完成单的价格为{old_price}，补单价格为{next_price}")


        else:  # SELL
            prev_idx = prices.index(old_price) - 1
            if prev_idx < 0:
                logger.info(f"订单价格 {old_price} 已经是第一个，没有前一个价格")
                return
            prev_price = prices[prev_idx]

            for filled_order in filled_order_list:
                if (filled_order.pair_order_id is None and filled_order.side == SIDE_BUY
                        and filled_order.avg_price == prev_price):
                    filled_order_id = filled_order.order_id

                    self.trade_records_futures_dao.update_order_record(
                        futures_globals.current_strategy_uid, order_id,
                        pair_order_id=filled_order_id
                    )
                    self.trade_records_futures_dao.update_order_record(
                        futures_globals.current_strategy_uid, filled_order_id,
                        pair_order_id=order_id
                    )

            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                futures_globals.current_strategy_uid,
                futures_globals.short_position_id,
                prev_price
            )
            qty = GeneralUtils.decimal_round(qty_sql,
                                             futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN
                                             )
            order_exist = FuturesOrderUtils.order_exists(
                futures_globals.short_active_orders,
                prev_price,
                qty,
                SIDE_BUY
            )

            if order_exist:
                logger.info(f"已有相同买单: 价格 {prev_price}, 数量 {qty}，跳过下单")
                return

            order_info = await self._safe_place_order_forever(
                SIDE_BUY,
                prev_price,
                qty,
                futures_globals.margin_type,
                POSITION_SIDE_SHORT
            )

            if not order_info:
                return  # 下单失败就直接退出，不加进 active_orders
            else:
                short_limit_order_id = order_info.get("orderId")
                limit_order_history = await AsyncSafeRequest.wait_for_response(
                    FuturesOrderUtils.get_limit_order_status,
                    futures_globals.symbol,
                    short_limit_order_id
                )

                self.futures_sql_handler.short_limit_order_sql_handle(limit_order_history)
                futures_globals.short_active_orders[order_info["orderId"]] = limit_order_history
            logger.info(f"卖单完成，完成单的价格为{old_price}，补单价格为{prev_price}")
