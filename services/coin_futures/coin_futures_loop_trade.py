import asyncio
import decimal
from decimal import Decimal

from repositories.trade_records_coin_futures_dao import TradeRecordsCoinFuturesDAO
from services.coin_futures.coin_futures_order_utils import CoinFuturesOrderUtils
from services.coin_futures.coin_futures_sql_handler import CoinFuturesSqlHandler

from utils.async_request_utils import AsyncSafeRequest
from utils.client_utils import ClientUtils
from utils.enums import *
from repositories.grid_prices_dao import GridPricesDAO


from utils.general_utils import GeneralUtils
from utils.logger import logger
from config import coin_futures_globals

class CoinFuturesLoopTrading:
    def __init__(self):
        self.coin_futures_sql_handler = CoinFuturesSqlHandler()
        self.trade_records_coin_futures_dao = TradeRecordsCoinFuturesDAO()
        self.grid_prices_dao = GridPricesDAO()
        
    async def loop_long(self):
        while True:
            await self.loop_long_order()
            await asyncio.sleep(3)

    async def loop_short(self):
        while True:
            await self.loop_short_order()
            await asyncio.sleep(60)


    async def loop_long_order(self):
        logger.info("循环查询开始")
        client = ClientUtils.create_client()

        status_info_stop = await AsyncSafeRequest.wait_for_response(
            CoinFuturesOrderUtils.get_limit_order_status,
            coin_futures_globals.symbol,
            coin_futures_globals.long_stop_loss_order_id)
        if not status_info_stop:
            logger.info(f"订单 {coin_futures_globals.long_stop_loss_order_id} 查询失败")
        stop_order_status = status_info_stop["status"]
        if  stop_order_status == "FILLED":
            client.cancel_open_orders(symbol=coin_futures_globals.symbol)

        for order_id in list(coin_futures_globals.long_active_orders.keys()):

            status_info = await AsyncSafeRequest.wait_for_response(
                CoinFuturesOrderUtils.get_limit_order_status,
                coin_futures_globals.symbol,
                order_id)

            if not status_info:
                logger.info(f"订单 {order_id} 查询失败")
                continue

            order_status = status_info["status"]

            if order_status in ["CANCELED", "CANCELLED","REJECTED", "EXPIRED"]:
                logger.info(f"订单 {order_id} 已取消/拒单/过期，清理...")
                coin_futures_globals.long_active_orders.pop(order_id, None)
                continue
            elif order_status != "FILLED":
                # logger.info(f"订单 {order_id} 状态: {order_status}，继续等待")
                continue

            # 经过上面的if语句判断，如果能执行到这里就代表订单一定是完成状态了，获取完成订单详情
            filled_order_info = await AsyncSafeRequest.wait_for_response(
                CoinFuturesOrderUtils.get_filled_order_status,
                coin_futures_globals.symbol,
                order_id)
            # 获取仓位详情
            position_info =await AsyncSafeRequest.wait_for_response(
                CoinFuturesOrderUtils.get_position_info,
                coin_futures_globals.symbol)

            # 针对已完成订单信息记录的处理
            self.coin_futures_sql_handler.long_filled_order_sql_handle(position_info,filled_order_info)

            # 到这里就是 FILLED
            logger.info(f"订单 {order_id} 已完成，进行处理...")
            await self._handle_filled_long_order(filled_order_info)

            coin_futures_globals.long_active_orders.pop(order_id, None)



    async def _handle_filled_long_order(self, filled_order_info):

        order_id = filled_order_info.get("order_id")
        side = filled_order_info["side"]
        old_price1 = Decimal(filled_order_info.get("original_price"))
        old_price = GeneralUtils.decimal_round(old_price1,coin_futures_globals.price_precision,decimal.ROUND_HALF_UP)
        prices = sorted(coin_futures_globals.long_grid_prices)

        logger.info(f"old_price={old_price1}, grid_prices={prices}")
        logger.info(f"old_price={old_price}, grid_prices={prices}")
        # 在获取所有已完成的订单记录，逐一排查对比有没有相邻网格价格的订单
        filled_order_list = self.trade_records_coin_futures_dao.get_all_filled_orders(
            coin_futures_globals.long_position_id,
            coin_futures_globals.current_strategy_uid,
            coin_futures_globals.symbol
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

                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid, order_id,
                        pair_order_id=filled_order_id
                    )
                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid, filled_order_id,
                        pair_order_id=order_id
                    )

            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                coin_futures_globals.current_strategy_uid,
                coin_futures_globals.long_position_id,
                next_price
            )
            qty = GeneralUtils.decimal_round(qty_sql,
                                             coin_futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN)


            order_exist = CoinFuturesOrderUtils.order_exists(
                coin_futures_globals.long_active_orders,
                next_price,
                qty,
                SIDE_SELL)

            if order_exist:
                logger.info(f"已有相同卖单: 价格 {next_price}, 数量 {qty}，跳过下单")
                return

            order_info = await self._safe_place_order_forever(
                SIDE_SELL,
                next_price,
                qty,
                coin_futures_globals.margin_type,
                POSITION_SIDE_LONG
            )

            if not order_info:
                return  # 下单失败就直接退出，不加进 active_orders
            else:
                long_limit_order_id = order_info.get("orderId")
                limit_order_history = await AsyncSafeRequest.wait_for_response(
                    CoinFuturesOrderUtils.get_limit_order_status,
                coin_futures_globals.symbol,
                    long_limit_order_id
                )
                coin_futures_globals.long_active_orders[order_info["orderId"]] = limit_order_history
                self.coin_futures_sql_handler.long_limit_order_sql_handle(limit_order_history)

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

                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid,
                        order_id,
                        pair_order_id=filled_order_id
                    )
                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid, filled_order_id,
                        pair_order_id=order_id
                    )

            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                coin_futures_globals.current_strategy_uid,
                coin_futures_globals.long_position_id,
                prev_price
            )
            qty = GeneralUtils.decimal_round(qty_sql,
                                             coin_futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN)

            order_exist = CoinFuturesOrderUtils.order_exists(
                coin_futures_globals.long_active_orders,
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
                coin_futures_globals.margin_type,
                POSITION_SIDE_LONG
            )

            if not order_info:
                return  # 下单失败就直接退出，不加进 active_orders
            else:
                long_limit_order_id = order_info.get("orderId")
                limit_order_history = await AsyncSafeRequest.wait_for_response(
                    CoinFuturesOrderUtils.get_limit_order_status,
                coin_futures_globals.symbol,
                    long_limit_order_id
                )

                coin_futures_globals.long_active_orders[order_info["orderId"]] = limit_order_history
                self.coin_futures_sql_handler.long_limit_order_sql_handle(limit_order_history)

                logger.info(f"卖单完成，完成单的价格为{old_price}，补单价格为{prev_price}")



    async def _safe_place_order_forever(self,side, price, qty,margin_type,position_side):
        while True:
            order_info = await AsyncSafeRequest.wait_for_response(
                CoinFuturesOrderUtils.place_limit_order,
                coin_futures_globals.symbol,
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
        for order_id in list(coin_futures_globals.short_active_orders.keys()):
            status_info = await AsyncSafeRequest.wait_for_response(
                CoinFuturesOrderUtils.get_limit_order_status,
                coin_futures_globals.symbol,
                order_id
            )
            if not status_info:
                logger.info(f"订单 {order_id} 查询失败")
                continue

            order_status = status_info["status"]

            if order_status in ["CANCELED", "REJECTED", "EXPIRED"]:
                logger.info(f"订单 {order_id} 已取消/拒单/过期，清理...")
                coin_futures_globals.short_active_orders.pop(order_id, None)
                continue
            elif order_status != "FILLED":
                # logger.info(f"订单 {order_id} 状态: {order_status}，继续等待")
                continue

            # 获取已完成订单的信息
            filled_order_info = await AsyncSafeRequest.wait_for_response(
                CoinFuturesOrderUtils.get_filled_order_status,
                coin_futures_globals.symbol,
                order_id
            )
            # 获取仓位详情
            position_info = await AsyncSafeRequest.wait_for_response(
                CoinFuturesOrderUtils.get_position_info,
                coin_futures_globals.symbol)

            # 针对已完成订单信息记录的处理
            self.coin_futures_sql_handler.short_filled_order_sql_handle(position_info, filled_order_info)

            # 到这里就是 FILLED
            logger.info(f"订单 {order_id} 已完成，进行处理...")
            await self._handle_filled_short_order(filled_order_info)
            coin_futures_globals.short_active_orders.pop(order_id, None)


    async def _handle_filled_short_order(self, filled_order_info):

        order_id = filled_order_info.get("order_id")
        side = filled_order_info["side"]
        old_price1 = Decimal(filled_order_info.get("original_price"))
        old_price = GeneralUtils.decimal_round(old_price1, coin_futures_globals.price_precision, decimal.ROUND_HALF_UP)
        prices = sorted(coin_futures_globals.short_grid_prices)

        # 获取所有已完成的订单记录，逐一排查对比有没有相邻网格价格的订单
        filled_order_list = self.trade_records_coin_futures_dao.get_all_filled_orders(
            coin_futures_globals.short_position_id,
            coin_futures_globals.current_strategy_uid,
            coin_futures_globals.symbol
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

                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid, order_id,
                        pair_order_id=filled_order_id
                    )
                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid, filled_order_id,
                        pair_order_id=order_id
                    )

            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                coin_futures_globals.current_strategy_uid,
                coin_futures_globals.short_position_id,
                next_price
            )
            qty = GeneralUtils.decimal_round(qty_sql,
                                             coin_futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN)

            order_exist = CoinFuturesOrderUtils.order_exists(
                coin_futures_globals.short_active_orders,
                next_price,
                qty,
                SIDE_SELL)

            if order_exist:
                logger.info(f"已有相同卖单: 价格 {next_price}, 数量 {qty}，跳过下单")
                return

            # order_info = CoinFuturesOrderUtils.place_limit_order(
            #     coin_futures_globals.symbol, SIDE_SELL, next_price, qty,
            #     coin_futures_globals.leverage, "ISOLATED", "SHORT"
            # )

            order_info = await self._safe_place_order_forever(
                SIDE_SELL,
                next_price,
                qty,
                coin_futures_globals.margin_type,
                POSITION_SIDE_SHORT
            )

            if not order_info:
                return  # 下单失败就直接退出，不加进 active_orders
            else:
                short_limit_order_id = order_info.get("orderId")
                limit_order_history = await AsyncSafeRequest.wait_for_response(
                    CoinFuturesOrderUtils.get_limit_order_status,
                    coin_futures_globals.symbol,
                    short_limit_order_id)
                coin_futures_globals.short_active_orders[order_info["orderId"]] = limit_order_history
                self.coin_futures_sql_handler.short_limit_order_sql_handle(limit_order_history)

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

                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid, order_id,
                        pair_order_id=filled_order_id
                    )
                    self.trade_records_coin_futures_dao.update_order_record(
                        coin_futures_globals.current_strategy_uid, filled_order_id,
                        pair_order_id=order_id
                    )

            qty_sql = self.grid_prices_dao.get_qty_by_strategy_position_price(
                coin_futures_globals.current_strategy_uid,
                coin_futures_globals.short_position_id,
                prev_price
            )
            qty = GeneralUtils.decimal_round(qty_sql,
                                             coin_futures_globals.quantity_precision,
                                             decimal.ROUND_DOWN
                                             )
            order_exist = CoinFuturesOrderUtils.order_exists(
                coin_futures_globals.short_active_orders,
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
                coin_futures_globals.margin_type,
                POSITION_SIDE_SHORT
            )

            if not order_info:
                return  # 下单失败就直接退出，不加进 active_orders
            else:
                short_limit_order_id = order_info.get("orderId")
                limit_order_history = await AsyncSafeRequest.wait_for_response(
                    CoinFuturesOrderUtils.get_limit_order_status,
                    coin_futures_globals.symbol,
                    short_limit_order_id
                )
                coin_futures_globals.short_active_orders[order_info["orderId"]] = limit_order_history
                self.coin_futures_sql_handler.short_limit_order_sql_handle(limit_order_history)

            logger.info(f"卖单完成，完成单的价格为{old_price}，补单价格为{prev_price}")



