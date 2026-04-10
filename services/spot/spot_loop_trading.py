import asyncio
import decimal
import socket
import traceback
import websockets
import requests
import time
from datetime import datetime
from decimal import Decimal
from aiohttp import ClientConnectorError

from repositories.account_asset_dao import AccountAssetDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from repositories.trade_records_spot_dao import TradeRecordsSpotDAO
from services.bnb_management import BNBManagement
from services.spot.spot_order_utils import SpotOrderUtils

from utils.async_request_utils import AsyncSafeRequest
from utils.enums import SIDE_BUY, SIDE_SELL
from utils.json_utils import JsonUtils
from utils.logger import logger
from utils.client_utils import ClientUtils
from utils.general_utils import GeneralUtils

from config import spot_globals


def floor_decimal(value, places=3):
    """将Decimal类型的值向下取整到指定小数位数"""
    with decimal.localcontext() as ctx:
        ctx.rounding = decimal.ROUND_DOWN
        return value.quantize(decimal.Decimal('1.' + '0' * places))

class SpotLoopTrade():
    def __init__(self):

        # self.active_orders = {}  # {order_id: order_info} 委托挂单
        self._stop_monitor = False
        self.fee_rate = Decimal("0")
        # 订单记录
        # self.buy_orders = []  # 已成交买单记录
        # self.sell_orders = []  # 已成交卖单记录

        self.shift_record_num = Decimal("0")

        # 网格统计
        self.grid_buy_counts = {}  # 各网格买入次数
        self.grid_sell_counts = {}  # 各网格卖出次数
        self.shift_history = []

        self.reserved_fund = Decimal("0")  # 备用资金

        self.trade_records_spot_dao = TradeRecordsSpotDAO()
        self.strategy_parameter_dao = StrategyParameterDAO()

        self.account_asset_dao = AccountAssetDAO()
        self.bnb_management = BNBManagement()


    async def check_order_status(self,active_orders,symbol):
        """检查订单状态并处理成交订单"""

        for order_id, order_info in list(active_orders.items()):

            try:
                logger.debug("心跳-1")
                order_status = await AsyncSafeRequest.wait_for_response_factory(
                    lambda: ClientUtils.create_client().get_order(symbol=symbol, orderId=order_id)
                )
                logger.debug("心跳-2")
            except Exception as e:
                logger.error(f"获取订单 {order_id} 状态失败: {e}")
                continue

            # 订单成交
            if order_status['status'] == 'FILLED':
                logger.info(f"订单 {order_id} 已成交: {order_info['type']} {order_info['qty']} @ {order_info['price']}")

                logger.info("订单取消前记录的活跃订单")
                SpotOrderUtils.print_orders(spot_globals.active_orders)

                spot_globals.active_orders.pop(order_id, None)

                logger.info("订单取消后记录的活跃订单")
                SpotOrderUtils.print_orders(spot_globals.active_orders)

                # 获取完整交易内容
                try:
                    logger.debug("心跳-3")
                    order_details = await AsyncSafeRequest.wait_for_response(
                        SpotOrderUtils.get_history_order_info,
                        order_id,
                        symbol
                    )

                    logger.debug("心跳-4")
                except Exception as e:
                    logger.error(f"获取历史订单 {order_id} 出错: {e}")
                    continue

                spot_globals.total_fees += order_details["order_fee_total"]
                spot_globals.fee_balance -= order_details["order_fee_total"]
                spot_globals.total_used_fee_value_usdt += order_details["order_fee_value_usdt"]



                # 新增BNB补仓逻辑
                # bnb_fee = await AsyncSafeRequest.wait_for_response(self.bnb_management.check_and_buy_bnb)
                # TODO 待更新 BNB补仓逻辑 BNB成本要包含在投资额中
                # bnb_order_id = await AsyncSafeRequest.wait_for_response(self.bnb_management.check_and_buy_bnb)
                #
                # if bnb_order_id:
                #     bnb_order_details = await AsyncSafeRequest.wait_for_response(
                #         SpotOrderUtils.get_history_order_info, bnb_order_id, "BNBUSDT"
                #     )
                #     # 这里可以处理 bnb_order_details，比如累加手续费等
                #     await self.handle_filled_bnb_order(order_id, bnb_order_details)
                # else:
                #     logger.info("BNB补仓未触发或失败，跳过后续处理")

                if order_info['type'] == SIDE_BUY:
                    logger.debug("心跳A")
                    await self.handle_filled_buy_order(order_id, order_info,order_details)
                    logger.debug("心跳AA")

                else:
                    logger.debug("心跳B")
                    await self.handle_filled_sell_order(order_id, order_info,order_details)
                    logger.debug("心跳BB")

    async def handle_filled_bnb_order(self,order_id, order_full_details):


        order_fee_coin = order_full_details.get("order_fee_coin", "BNB")
        order_fee_total = order_full_details.get("order_fee_total", Decimal(0))
        order_fee_coin_price = order_full_details.get("order_fee_coin_price", Decimal(0))
        order_fee_value_usdt = order_full_details.get("order_fee_value_usdt", Decimal(0))
        order_fee_rate = order_full_details.get("order_fee_rate", Decimal(0))
        cummulative_quote_qty = order_full_details.get("cummulative_quote_qty", Decimal(0))
        order_type = order_full_details.get("order_type")


        spot_globals.base_coin_balance -= cummulative_quote_qty
        pending_base_coin_investment = spot_globals.base_coin_investment
        spot_globals.base_coin_investment -= cummulative_quote_qty
        # spot_globals.base_coin_investment += order_fee_value_usdt

        spot_globals.fee_balance +=  order_full_details.get("executed_qty", Decimal(0))
        spot_globals.fee_balance -= order_fee_total
        spot_globals.total_fees += order_fee_total
        spot_globals.total_used_fee_value_usdt += order_fee_value_usdt


        self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                            total_used_fee=spot_globals.total_fees,
                                            total_used_fee_value_usdt=spot_globals.total_used_fee_value_usdt,
                                            fee_balance=spot_globals.fee_balance,
                                            base_coin_investment = spot_globals.base_coin_investment,
                                            base_coin_balance=spot_globals.base_coin_balance,
                                            )

        self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                        order_id=order_id,
                                        client_order_id=order_full_details.get("client_order_id"),
                                        symbol="BNBUSDT",
                                        side=SIDE_BUY,
                                        order_type=order_type,
                                        status=order_full_details.get("status"),
                                        executed_qty=order_full_details.get("executed_qty"),
                                        avg_price=order_full_details.get("avg_price"),
                                        cummulative_quote_qty=order_full_details.get("cummulative_quote_qty"),
                                        pending_base_coin_investment=pending_base_coin_investment,
                                        pending_trade_coin_investment=spot_globals.trade_coin_investment,
                                        now_base_coin_investment=spot_globals.base_coin_investment,
                                        now_trade_coin_investment=spot_globals.trade_coin_investment,
                                        grid_status='FILLED',
                                        fee=order_fee_total,
                                        fee_coin=order_fee_coin,
                                        fee_rate=order_fee_rate,
                                        fee_value_usdt=order_fee_value_usdt,
                                        fee_coin_price=order_fee_coin_price,
                                        )

    async def handle_filled_buy_order(self, order_id, order_info,order_full_details):
        """处理成交的买单"""
        buy_price = Decimal(order_info['price'])
        buy_grid = order_info['grid_level']
        buy_qty = Decimal(order_info['qty'])


        order_fee_coin = order_full_details.get("order_fee_coin","BNB")
        order_fee_total = order_full_details.get("order_fee_total",Decimal(0))
        order_fee_coin_price = order_full_details.get("order_fee_coin_price", Decimal(0))
        order_fee_value_usdt = order_full_details.get("order_fee_value_usdt", Decimal(0))
        order_fee_rate = order_full_details.get("order_fee_rate", Decimal(0))
        cummulative_quote_qty = order_full_details.get("cummulative_quote_qty", Decimal(0))


        spot_globals.base_coin_balance += spot_globals.each_buy_amount
        spot_globals.base_coin_balance -= cummulative_quote_qty

        spot_globals.base_coin_investment += spot_globals.each_buy_amount
        spot_globals.base_coin_investment -= cummulative_quote_qty

        spot_globals.trade_coin_investment += buy_qty  # 更新交易币种持仓
        spot_globals.trade_coin_balance += buy_qty

        self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                            trade_coin_investment=spot_globals.trade_coin_investment,
                                            trade_coin_balance=spot_globals.trade_coin_balance,
                                            base_coin_investment=spot_globals.base_coin_investment,
                                            base_coin_balance=spot_globals.base_coin_balance,
                                            total_used_fee=spot_globals.total_fees,
                                            total_used_fee_value_usdt=spot_globals.total_used_fee_value_usdt,
                                            fee_balance=spot_globals.fee_balance
                                            )

        self.trade_records_spot_dao.update_order_record(spot_globals.current_strategy_uid,order_id,
                                                        executed_qty=buy_qty,
                                                        avg_price=buy_price,
                                                        status= "FILLED",
                                                        grid_status="FILLED",
                                                        now_base_coin_investment = spot_globals.base_coin_investment,
                                                        now_trade_coin_investment = spot_globals.trade_coin_investment,
                                                        cummulative_quote_qty=cummulative_quote_qty,
                                                        fee=order_fee_total,
                                                        fee_coin=order_fee_coin,
                                                        fee_rate=order_fee_rate,
                                                        fee_value_usdt=order_fee_value_usdt,
                                                        fee_coin_price=order_fee_coin_price,
                                                        )

        # 在获取所有已完成的订单记录，逐一排查对比有没有相邻网格价格的订单
        filled_order_list = self.trade_records_spot_dao.get_all_filled_orders(
            spot_globals.current_strategy_uid,
            spot_globals.symbol
        )

        # 找相邻更高的网格价
        sell_grid = buy_grid + 1


        # 如果索引越界或负数，直接跳过
        if 0 <= sell_grid < len(spot_globals.grid_prices):
            sell_price = spot_globals.grid_prices[sell_grid]
            for filled_order in filled_order_list:

                if (filled_order.pair_order_id == None and filled_order.side == SIDE_SELL
                        and filled_order.avg_price == sell_price):
                    filled_order_id = filled_order.order_id

                    self.trade_records_spot_dao.update_order_record(spot_globals.current_strategy_uid, order_id,
                                                                    pair_order_id=filled_order_id
                                                                    )
                    self.trade_records_spot_dao.update_order_record(spot_globals.current_strategy_uid, filled_order_id,
                                                                    pair_order_id=order_id
                                                                    )

            logger.info(f"✅ 买单成交: {buy_price} (网格{buy_grid}) | 当前{spot_globals.trade_coin}持仓: {spot_globals.trade_coin_investment:.8f}")


            # TODO 待更新 利润分析
            # 尝试匹配交易对
            # result_analysis._match_trade_pairs(spot_globals.buy_orders,spot_globals.sell_orders,buy_record,spot_globals.fee_rate,spot_globals.grid_prices)
            # await asyncio.to_thread(self.result_analysis._match_trade_pairs, spot_globals.buy_orders, spot_globals.sell_orders, buy_record,
            #                         spot_globals.fee_rate, spot_globals.grid_prices)

            # 挂相邻更高网格的卖单
             # 补单数量
            sell_high_qty = GeneralUtils.decimal_round((spot_globals.each_buy_amount / sell_price), spot_globals.step_size,
                                                      decimal.ROUND_DOWN)

            if not self._has_active_order(sell_price, SIDE_SELL):
                # 检查是否有足够的交易币种持仓可以挂卖单
                if spot_globals.trade_coin_investment >= sell_high_qty:

                    try:
                        limit_sell_order_info = await AsyncSafeRequest.wait_for_response(SpotOrderUtils.place_limit_order, sell_price,SIDE_SELL, sell_high_qty)
                    except Exception as e:
                        logger.error(f"挂卖单失败: {e}")
                        return

                    limit_sell_order_id = limit_sell_order_info["order_id"]
                    spot_globals.active_orders[limit_sell_order_id] = {
                        'order_id': limit_sell_order_id,
                        'price': sell_price,
                        'qty': sell_high_qty,
                        'type': SIDE_SELL,
                        'order_time': time.time(),
                        # 'grid_level': GeneralUtils.map_grid_level(sell_price),
                        'grid_level': sell_grid
                    }
                    pending_trade_coin_investment = spot_globals.trade_coin_investment
                    # 从持仓中扣除挂单量
                    spot_globals.trade_coin_investment -= sell_high_qty

                    self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                        trade_coin_investment=spot_globals.trade_coin_investment)

                    self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                    order_id=limit_sell_order_info['order_id'],
                                                    client_order_id=limit_sell_order_info['client_order_id'],
                                                    symbol=spot_globals.symbol,
                                                    side=SIDE_SELL,
                                                    order_type=limit_sell_order_info['type'],
                                                    status=limit_sell_order_info['status'],
                                                    original_qty=sell_high_qty,
                                                    original_price=sell_price,
                                                    grid_status='ACTIVE',
                                                    pending_trade_coin_investment=pending_trade_coin_investment,
                                                    pending_base_coin_investment=spot_globals.base_coin_investment,
                                                    now_base_coin_investment=spot_globals.base_coin_investment,
                                                    now_trade_coin_investment=spot_globals.trade_coin_investment
                                                    )



                    logger.info(f"🔄 使用持仓{spot_globals.trade_coin}挂卖单：网格{sell_grid}({sell_price})")
                else:
                    logger.info(f"⚠️ 持仓不足，无法挂卖单")
        else:
            pass

    async def handle_filled_sell_order(self, order_id, order_info,order_full_details):
        """处理成交的卖单"""
        sell_price = Decimal(order_info['price'])
        sell_qty = Decimal(order_info['qty'])
        sell_grid = order_info['grid_level']
        sell_time = time.time()

        # 记录卖单
        sell_record = {
            'type': 'SELL',
            'price': sell_price,
            'qty': sell_qty,
            'grid_level': sell_grid,
            'time': sell_time,
            'order_id': order_id,
            'matched': False
        }
        order_fee_coin = order_full_details.get("order_fee_coin", "BNB")
        order_fee_total = order_full_details.get("order_fee_total", Decimal(0))
        order_fee_coin_price = order_full_details.get("order_fee_coin_price", Decimal(0))
        order_fee_value_usdt = order_full_details.get("order_fee_value_usdt", Decimal(0))
        order_fee_rate = order_full_details.get("order_fee_rate", Decimal(0))
        cummulative_quote_qty = order_full_details.get("cummulative_quote_qty", Decimal(0))

        # 更新卖出后可用资金
        spot_globals.base_coin_investment += cummulative_quote_qty
        spot_globals.trade_coin_balance -= order_full_details.get("executed_qty",Decimal(0))
        self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                            base_coin_investment=spot_globals.base_coin_investment,
                                            trade_coin_balance=spot_globals.trade_coin_balance,
                                            total_used_fee=spot_globals.total_fees,
                                            total_used_fee_value_usdt=spot_globals.total_used_fee_value_usdt,
                                            fee_balance=spot_globals.fee_balance
                                            )
        self.trade_records_spot_dao.update_order_record(spot_globals.current_strategy_uid, order_id,
                                                        executed_qty=sell_qty,
                                                        avg_price=sell_price,
                                                        status= "FILLED",
                                                        grid_status="FILLED",
                                                        now_base_coin_investment=spot_globals.base_coin_investment,
                                                        now_trade_coin_investment=spot_globals.trade_coin_investment,
                                                        cummulative_quote_qty = cummulative_quote_qty,
                                                        fee = order_fee_total,
                                                        fee_coin = order_fee_coin,
                                                        fee_rate = order_fee_rate,
                                                        fee_value_usdt = order_fee_value_usdt,
                                                        fee_coin_price = order_fee_coin_price,
                                                        )

        logger.info(f"✅ 卖单成交： {sell_price}")


        # 在获取所有已完成的订单记录，逐一排查对比有没有相邻网格价格的订单
        filled_order_list = self.trade_records_spot_dao.get_all_filled_orders(
            spot_globals.current_strategy_uid,
            spot_globals.symbol
        )

        # 找相邻更高的网格价
        buy_grid = sell_grid - 1

        # 如果索引越界或负数，直接跳过
        if 0 <= buy_grid < len(spot_globals.grid_prices):
            buy_price = spot_globals.grid_prices[buy_grid]  # 根据索引查询买的价格  （）

            for filled_order in filled_order_list:
                if (filled_order.pair_order_id == None and filled_order.side == SIDE_BUY
                        and filled_order.avg_price == buy_price):

                    filled_order_id = filled_order.order_id
                    self.trade_records_spot_dao.update_order_record(spot_globals.current_strategy_uid, order_id,
                                                                    pair_order_id=filled_order_id
                                                                    )
                    self.trade_records_spot_dao.update_order_record(spot_globals.current_strategy_uid, filled_order_id,
                                                                    pair_order_id=order_id
                                                                    )


            # 尝试匹配交易对

            # await asyncio.to_thread(self.result_analysis._match_trade_pairs, spot_globals.buy_orders, spot_globals.sell_orders,
            #                         sell_record, spot_globals.fee_rate, spot_globals.grid_prices)
            # 挂相邻更低网格的买单
            logger.info(f"执行卖单，挂入新买单开始")

            buy_low_qty = GeneralUtils.decimal_round((spot_globals.each_buy_amount / buy_price), spot_globals.step_size, decimal.ROUND_DOWN)

            if not self._has_active_order(buy_price, SIDE_BUY):
                if spot_globals.base_coin_investment >= spot_globals.each_buy_amount:
                    # limit_buy_order_info = SpotOrderUtils.place_limit_order(buy_price, SIDE_BUY, qty=buy_low_qty)
                    try:
                        limit_buy_order_info = await AsyncSafeRequest.wait_for_response(SpotOrderUtils.place_limit_order, buy_price, SIDE_BUY,buy_low_qty)
                    except Exception as e:
                        logger.error(f"挂买单失败: {e}")
                        return

                    limit_buy_order_id = limit_buy_order_info["order_id"]
                    spot_globals.active_orders[limit_buy_order_id] = {
                        'order_id': limit_buy_order_id,
                        'price': buy_price,
                        'qty': buy_low_qty,
                        'type': SIDE_BUY,
                        'order_time': time.time(),
                        # 'grid_level': GeneralUtils.map_grid_level(buy_price),
                        'grid_level': buy_grid

                    }
                    pending_base_coin_investment = spot_globals.base_coin_investment
                    spot_globals.base_coin_investment -= spot_globals.each_buy_amount

                    self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                        base_coin_investment=spot_globals.base_coin_investment)

                    self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                    order_id=limit_buy_order_info['order_id'],
                                                    client_order_id=limit_buy_order_info['client_order_id'],
                                                    symbol=spot_globals.symbol,
                                                    side=SIDE_BUY,
                                                    order_type=limit_buy_order_info['type'],
                                                    status=limit_buy_order_info['status'],
                                                    original_qty=buy_low_qty,
                                                    original_price=buy_price,
                                                    grid_status='ACTIVE',
                                                    pending_base_coin_investment=pending_base_coin_investment,
                                                    pending_trade_coin_investment=spot_globals.trade_coin_investment,
                                                    now_base_coin_investment=spot_globals.base_coin_investment,
                                                    )


                    # self.place_limit_order(buy_price, SIDE_BUY, buy_low_qty)  # 新添数量
                    logger.info(f"🔄 为网格{sell_grid}挂买单：网格{buy_grid}({buy_price})")
                else:
                    logger.info(f"⚠️ 资金不足，无法挂买单")
        else:
            pass


    def _has_active_order(self, price, side):
        """检查指定价格和方向的活跃订单"""

        # 遍历所有活跃订单
        for order in spot_globals.active_orders.values():
            # 如果价格和方向都匹配
            if order['price'] == price and order['type'] == side:
                return True  # 找到了就立即返回 True

        # 如果循环结束都没找到，说明没有符合的订单
        return False

    async def check_grid_shift_condition(self, current_price):
        """检查是否满足网格上移条件"""
        # high_price = max(self.grid_prices) * spot_globals.grid_prices_ratio
        price_places = GeneralUtils.get_decimal_places(spot_globals.tick_size)

        high_price = round(max(spot_globals.grid_prices) * spot_globals.grid_prices_ratio, price_places)

        if current_price >= high_price:
            await self.shift_grid_up()  # 触发网格上移
            return True

        low_price = round(min(spot_globals.grid_prices) / spot_globals.grid_prices_ratio, price_places)
        if current_price <= low_price:
            await self.shift_grid_down()
            return True
        return False

    async def shift_grid_up(self):
        """将网格上移一格"""
        if not spot_globals.grid_prices or len(spot_globals.grid_prices) < 2:
            raise ValueError("上移时发现价格网格数量有问题了")
        price_places = GeneralUtils.get_decimal_places(spot_globals.tick_size)

        # 保存平移前的价格范围
        old_prices = spot_globals.grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]

        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📈 价格突破网格，开始上移一格")
        # 只增加最高价格，其他价格保持不变
        new_grid_prices = spot_globals.grid_prices[1:] + [round(old_highest_price * spot_globals.grid_prices_ratio, price_places)]
        # 更新网格价格
        spot_globals.grid_prices = new_grid_prices

        grid_parameters_history = spot_globals.current_strategy_record.grid_parameters
        spot_globals.grid_move_count += 1
        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": spot_globals.grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": spot_globals.grid_prices_ratio,  # 初始为0
            "grid_move_direction": "up",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": spot_globals.grid_move_count  # 记录网格整体移动的次数（整数）。
        }
        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        grid_parameters_history.append(grid_json)
        spot_globals.current_strategy_record.grid_parameters = grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(spot_globals.current_strategy_uid,
                                                  grid_parameters=grid_parameters_history)

        # 撤销原来的最低价格买单
        orders_to_cancel = []

        for order in spot_globals.active_orders.values():
            # 允许小幅度价格误差
            if (order['type'] == 'BUY' and
                    abs(Decimal(order['price']) - Decimal(old_lowest_price)) < Decimal("1e-8")):
                orders_to_cancel.append(order)

        logger.info(f"准备撤销掉的订单信息：{orders_to_cancel}")

        if orders_to_cancel:
            lowest_buy_order = orders_to_cancel[0]
            if lowest_buy_order['price'] == old_prices[0]:  # 列表的第一个元素
                logger.info("网格上移，订单取消前记录的活跃订单")
                SpotOrderUtils.print_orders(spot_globals.active_orders)

                cancel_order_id =lowest_buy_order['order_id']

                cancel_result =await AsyncSafeRequest.wait_for_response(SpotOrderUtils.cancel_order,cancel_order_id)

                if cancel_result:

                    # 将订单改为非活跃状态
                    logger.info(f"订单 {cancel_order_id} 撤销成功 ✅")
                    logger.info("网格上移，订单取消后记录的活跃订单")
                    SpotOrderUtils.print_orders(spot_globals.active_orders)
                    logger.info(f"🚫 撤销原最低价格买单: {lowest_buy_order['price']}")
                    spot_globals.base_coin_investment += spot_globals.each_buy_amount  # 释放资金
                    self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                        base_coin_investment=spot_globals.base_coin_investment)
                    self.trade_records_spot_dao.update_order_record(
                        spot_globals.current_strategy_uid,
                        cancel_order_id,
                        status="CANCELED",
                        grid_status="CANCELED",
                        now_base_coin_investment=spot_globals.base_coin_investment,
                        now_trade_coin_investment=spot_globals.trade_coin_investment
                    )
                else:
                    pass

                # 计算以旧时最高价能购买的数量(保留三位小数)
                buyable_qty = GeneralUtils.decimal_round((spot_globals.each_buy_amount / old_highest_price),
                                                         spot_globals.step_size,
                                                          decimal.ROUND_DOWN)

                # 在这里校验一下订单即可避免最高价重复订单
                order_is_exists = self._has_active_order(old_highest_price, SIDE_BUY)
                if not order_is_exists:

                    # 在下一格(旧时最高价)挂入买单
                    new_grid_level = len(spot_globals.grid_prices)
                    if spot_globals.base_coin_investment >= spot_globals.each_buy_amount:
                        limit_buy_order_info = await AsyncSafeRequest.wait_for_response(SpotOrderUtils.place_limit_order,
                                                                                        old_highest_price,SIDE_BUY, buyable_qty)
                        limit_buy_order_id = limit_buy_order_info["order_id"]
                        spot_globals.active_orders[limit_buy_order_id] = {
                            'order_id': limit_buy_order_id,
                            'price': old_highest_price,
                            'qty': buyable_qty,
                            'type': SIDE_BUY,
                            'order_time': time.time(),
                            'grid_level': new_grid_level
                        }

                        logger.info(f"活跃订单(加入平移后):{spot_globals.active_orders}")

                        logger.info("网格上移，订单补单后的活跃订单")
                        SpotOrderUtils.print_orders(spot_globals.active_orders)

                        pending_base_coin_investment = spot_globals.base_coin_investment

                        spot_globals.base_coin_investment -= spot_globals.each_buy_amount

                        self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                            base_coin_investment=spot_globals.base_coin_investment)
                        logger.info(f"🔄 挂旧时最高价买单: {old_highest_price}, 数量: {buyable_qty}")

                        self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                        order_id=limit_buy_order_info['order_id'],
                                                        client_order_id=limit_buy_order_info['client_order_id'],
                                                        symbol=spot_globals.symbol,
                                                        side=SIDE_BUY,
                                                        order_type=limit_buy_order_info['type'],
                                                        status=limit_buy_order_info['status'],
                                                        original_qty=buyable_qty,
                                                        original_price=old_highest_price,
                                                        grid_status='ACTIVE',
                                                        pending_base_coin_investment=pending_base_coin_investment,
                                                        pending_trade_coin_investment=spot_globals.trade_coin_investment,
                                                        now_base_coin_investment=spot_globals.base_coin_investment,
                                                        now_trade_coin_investment=spot_globals.trade_coin_investment
                                                        )


        # 更新索引（需要先将开始的订单grid_level向前移动1）
        self.update_grid_level_mapping(old_prices, new_grid_prices)
        logger.info(f"✅ 网格已上移一格，新网格价格: {spot_globals.grid_prices}")

    async def shift_grid_down(self):
        """将网格下移一格"""
        price_places = GeneralUtils.get_decimal_places(spot_globals.tick_size)

        if not spot_globals.grid_prices or len(spot_globals.grid_prices) < 2:
            raise ValueError("下移时发现价格网格数量有问题了")

        # 保存平移前的价格范围
        old_prices = spot_globals.grid_prices.copy()
        old_highest_price = old_prices[-1]
        old_lowest_price = old_prices[0]
        logger.info(f"初始价格范围:{old_prices}")
        logger.info(f"📉 价格跌破网格，开始下移一格")
        # 只降低最低价格，其他价格保持不变
        new_grid_prices = [round(old_lowest_price / spot_globals.grid_prices_ratio, price_places)] + spot_globals.grid_prices[:-1]
        # 更新网格价格
        spot_globals.grid_prices = new_grid_prices


        grid_parameters_history = spot_globals.current_strategy_record.grid_parameters
        spot_globals.grid_move_count += 1
        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": datetime.now().isoformat(),  # 添加时间戳
            "grid_min_price": new_grid_prices[0],
            "grid_max_price": new_grid_prices[-1],
            "grid_count": spot_globals.grid_count,
            "grid_prices": new_grid_prices,  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": spot_globals.grid_prices_ratio,  # 初始为0
            "grid_move_direction": "down",  # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": spot_globals.grid_move_count  # 记录网格整体移动的次数（整数）。
        }
        grid_json = JsonUtils.grid_params_to_json(grid_parameters)
        grid_parameters_history.append(grid_json)
        spot_globals.current_strategy_record.grid_parameters = grid_parameters_history
        self.strategy_parameter_dao.update_by_uid(spot_globals.current_strategy_uid,
                                                  grid_parameters=grid_parameters_history)

        # 撤销原来的最高价格卖单
        orders_to_cancel = []
        for order in spot_globals.active_orders.values():
            # 允许小幅度价格误差
            if (order['type'] == 'SELL' and
                    abs(Decimal(order['price']) - Decimal(old_highest_price)) < Decimal("1e-8")):
                orders_to_cancel.append(order)
        if orders_to_cancel:
            highest_sell_order = orders_to_cancel[0]
            # 判断下面是否相等
            if highest_sell_order['price'] == old_prices[-1]:  # 列表的最后一个元素  再加一个条件grid_level = 网格数量-1

                logger.info("网格下移，订单取消前记录的活跃订单")
                SpotOrderUtils.print_orders(spot_globals.active_orders)

                cancel_order_id = highest_sell_order['order_id']

                cancel_result = await AsyncSafeRequest.wait_for_response(SpotOrderUtils.cancel_order,cancel_order_id)

                if cancel_result:
                    logger.info("网格下移，订单取消后记录的活跃订单")
                    SpotOrderUtils.print_orders(spot_globals.active_orders)

                    logger.info(f"🚫 撤销原最高价格卖单: {highest_sell_order['price']}")
                    # 计算释放的交易币数量
                    released_trade_coin = Decimal(highest_sell_order['qty'])

                    spot_globals.trade_coin_investment += released_trade_coin

                    self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                        trade_coin_investment=spot_globals.trade_coin_investment)
                    self.trade_records_spot_dao.update_order_record(
                        spot_globals.current_strategy_uid,
                        cancel_order_id,
                        status="CANCELED",
                        grid_status="CANCELED",
                        now_base_coin_investment=spot_globals.base_coin_investment,
                        now_trade_coin_investment=spot_globals.trade_coin_investment
                    )

                else:
                    # raise ValueError("撤单失败")
                    logger.info("撤单失败")



                # # 在下一格(旧时最低价)挂入卖单
                new_sell_price = old_lowest_price

                # 在这里校验一下订单即可避免最高价重复订单
                order_is_exists = self._has_active_order(new_sell_price, SIDE_SELL)
                if not order_is_exists:

                    # 计算以旧时最高价能购买的数量(保留三位小数)，金额相差不多，会出现sol不够还要买入
                    sellable_qty = GeneralUtils.decimal_round((spot_globals.each_buy_amount / new_sell_price), spot_globals.step_size,
                                                              decimal.ROUND_DOWN)

                    if sellable_qty <= spot_globals.trade_coin_investment:  # 确保有足够的币用于挂单
                        limit_buy_order_info = await AsyncSafeRequest.wait_for_response(SpotOrderUtils.place_limit_order,new_sell_price, SIDE_SELL, sellable_qty)
                        limit_buy_order_id = limit_buy_order_info["order_id"]
                        spot_globals.active_orders[limit_buy_order_id] = {
                            'order_id': limit_buy_order_id,
                            'price': new_sell_price,
                            'qty': sellable_qty,
                            'type': SIDE_SELL,
                            'order_time': time.time(),
                            'grid_level': -1  # 最早的网格索引
                            # 'grid_level': grid_level

                        }
                        logger.info("网格下移，订单补单后的活跃订单")
                        SpotOrderUtils.print_orders(spot_globals.active_orders)

                        pending_trade_coin_investment = spot_globals.trade_coin_investment
                        spot_globals.trade_coin_investment -= sellable_qty  # 库存再减
                        self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                            trade_coin_investment=spot_globals.trade_coin_investment)

                        logger.info(f"🔄 挂旧时最低价卖单: {new_sell_price}, 数量: {sellable_qty}")

                        self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                        order_id=limit_buy_order_info['order_id'],
                                                        client_order_id=limit_buy_order_info['client_order_id'],
                                                        symbol=spot_globals.symbol,
                                                        side=SIDE_SELL,
                                                        order_type=limit_buy_order_info['type'],
                                                        status=limit_buy_order_info['status'],
                                                        original_qty=sellable_qty,
                                                        original_price=new_sell_price,
                                                        grid_status='ACTIVE',
                                                        pending_trade_coin_investment=pending_trade_coin_investment,
                                                        pending_base_coin_investment=spot_globals.base_coin_investment,
                                                        now_base_coin_investment=spot_globals.base_coin_investment,
                                                        now_trade_coin_investment=spot_globals.trade_coin_investment
                                                        )

                    else:
                        logger.info("库存币不足!")
        # 更新索引（需要先将开始的订单grid_level向后移动一格）
        self.update_grid_level_mapping(old_prices, new_grid_prices)
        logger.info(f"✅ 网格已下移一格，新网格价格: {spot_globals.grid_prices}")



    def update_grid_level_mapping(self, old_prices, new_prices):
        """更新所有订单和持仓的网格级别映射"""
        # 创建旧价格到新网格级别的映射字典
        price_to_new_level = {price: idx for idx, price in enumerate(new_prices)}

        for order_id, order in spot_globals.active_orders.items():
            price = order['price']
            if price in price_to_new_level:
                new_level = price_to_new_level[price]
                order['grid_level'] = new_level
                logger.info(f"📊 订单 {order_id} 的grid_level已从 {old_prices.index(price)} 更新为 {new_level}")
            else:
                logger.info(f"⚠️ 订单 {order_id} 的价格 {price} 不在新网格中")



    async def print_to_client(self):

        while True:
            try:
                logger.debug("心跳1")
                # 获取交易对的当前价格
                current_price = await AsyncSafeRequest.wait_for_response(ClientUtils.update_market_price,
                                                                         spot_globals.client,
                                                                         spot_globals.symbol)
                logger.debug("心跳2")

                await self.check_order_status(spot_globals.active_orders, spot_globals.symbol)
                logger.debug("心跳3")
                if spot_globals.is_enable_dynamic:
                    logger.debug("心跳4")
                    await self.check_grid_shift_condition(current_price)
                    logger.debug("心跳5")
            except (requests.exceptions.RequestException,
                    OSError,
                    socket.error,
                    websockets.exceptions.ConnectionClosedError,
                    websockets.exceptions.ConnectionClosedOK,
                    ClientConnectorError) as e:
                logger.error(f"网络异常: {e}，准备重连")
                logger.error(traceback.format_exc())
                await asyncio.sleep(5)  # 防止死循环重试过快
                continue

            except Exception as e:
                logger.error(f"未知错误: {e}")
                logger.error(traceback.format_exc())
                await asyncio.sleep(5)
                # 检查订单数量，补充订单
                # await asyncio.to_thread(SpotOrderUtils.check_order)
                try:
                    await asyncio.to_thread(SpotOrderUtils.check_order)
                except Exception as e:
                    logger.error(f"检查订单出错: {e}")
                    logger.error(traceback.format_exc())
                continue

            await asyncio.sleep(0.5)



