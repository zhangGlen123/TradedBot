import sys
from decimal import Decimal, ROUND_DOWN

from utils.client_utils import ClientUtils
from utils.enums import *
from utils.general_utils import GeneralUtils
from config import futures_globals
from utils.logger import logger

class FuturesOrderUtils:
    @staticmethod
    async def confirm_stop_loss_state(symbol, position_side):
        client = ClientUtils.create_client()

        # ① 查持仓
        positions = client.get_position_risk(symbol=symbol)
        for p in positions:
            if p["positionSide"] == position_side:
                if float(p["positionAmt"]) == 0:
                    logger.info("✅ 持仓已为 0，止损单已生效")
                    return {"status": "FILLED"}

        # ② 查是否存在止损单
        open_orders = client.get_open_orders(symbol=symbol)
        for o in open_orders:
            if o.get("closePosition"):
                logger.info("✅ 已存在止损单")
                return {"status": "OPEN"}

        # ③ 都没有 → 允许补单
        logger.warning("❗ 未检测到止损单，准备重新下单")
        return await FuturesOrderUtils.place_stop_loss_order_market(
            symbol,
            SIDE_SELL,
            position_side,
            futures_globals.stop_loss_order_price
        )







    @staticmethod
    def parse_open_limit_order(order):
        #TODO 需要补全
        """
        返回的结果大概是这个样子的
        https://developers.binance.com/docs/zh-CN/derivatives/usds-margined-futures/trade/rest-api/Current-All-Open-Orders
        {
  	"avgPrice": "0.00000",				// 平均成交价
  	"clientOrderId": "abc",				// 用户自定义的订单号
  	"cumQuote": "0",						// 成交金额
  	"executedQty": "0",					// 成交量
  	"orderId": 1917641,					// 系统订单号
  	"origQty": "0.40",					// 原始委托数量
  	"origType": "TRAILING_STOP_MARKET",	// 触发前订单类型
  	"price": "0",					// 委托价格
  	"reduceOnly": false,				// 是否仅减仓
  	"side": "BUY",						// 买卖方向
  	"positionSide": "SHORT", // 持仓方向
  	"status": "NEW",					// 订单状态
  	"stopPrice": "9300",					// 触发价，对`TRAILING_STOP_MARKET`无效
  	"closePosition": false,   // 是否条件全平仓
  	"symbol": "BTCUSDT",				// 交易对
  	"time": 1579276756075,				// 订单时间
  	"timeInForce": "GTC",				// 有效方法
  	"type": "TRAILING_STOP_MARKET",		// 订单类型
  	"activatePrice": "9020", // 跟踪止损激活价格, 仅`TRAILING_STOP_MARKET` 订单返回此字段
  	"priceRate": "0.3",	// 跟踪止损回调比例, 仅`TRAILING_STOP_MARKET` 订单返回此字段
  	"updateTime": 1579276756075,		// 更新时间
  	"workingType": "CONTRACT_PRICE", // 条件价格触发类型
 	"priceProtect": false,           // 是否开启条件单触发保护
	"priceMatch": "NONE",              //price match mode
    "selfTradePreventionMode": "NONE", //self trading preventation mode
    "goodTillDate": 0      //order pre-set auot cancel time for TIF GTD order
  }
        :param order:
        :return:
        """
        return order

    @staticmethod
    def get_symbol_open_orders(symbol: str):
        """
        获取指定交易对的所有未成交挂单（OPEN orders）
        :param symbol: 交易对，例如 'SOLUSDT'
        :return: list[dict]，每个元素为一个订单的解析结果
        """
        try:
            client = ClientUtils.create_client()

            # 查询指定 symbol 的所有未成交订单
            orders = client.get_orders(symbol=symbol)

            results = []
            for order in orders:
                parsed_order = FuturesOrderUtils.parse_open_limit_order(order)
                results.append(parsed_order)

            return results

        except Exception as e:
            logger.info(f"获取 {symbol} 挂单列表失败: {e}")
            raise


    @staticmethod
    def has_active_order(active_orders, price, side):
        """检查指定价格和方向的活跃订单"""

        # 遍历所有活跃订单
        for order in active_orders.values():
            # 如果价格和方向都匹配
            if (Decimal(order['original_price']).quantize(futures_globals.tick_size) ==
                    Decimal(price).quantize(futures_globals.tick_size)
                    and order['side'] == side):
                return True  # 找到了就立即返回 True

        # 如果循环结束都没找到，说明没有符合的订单
        return False

    @staticmethod
    def print_orders(orders_dict):
        """
        通用打印函数：打印所有 order_id 和对应 price
        :param orders_dict: dict，例如 {order_id: {'price': xxx, ...}, ...}
        """
        if not orders_dict:
            logger.info("没有活跃订单。")
            return

        logger.info("=== 当前活跃订单 ===")
        for order_id, info in orders_dict.items():
            price = info.get("original_price", "未知价格")
            type = info.get("order_type", "未知方向")
            logger.info(f"order_id: {order_id}, price: {price},type:{type}")

    @staticmethod
    def parse_filled_futures_order(order:dict, trades):
        """
          将期货订单信息和成交明细提取为统一字典格式
          """
        result = {}

        # --- 基础订单信息 ---
        result['order_id'] = order.get('orderId')
        result['client_order_id'] = order.get('clientOrderId')
        result['symbol'] = order.get('symbol')
        result['status'] = order.get('status')
        result['side'] = order.get('side')
        result['order_type'] = order.get('type')  # limit or MARKET
        result['original_price'] = Decimal(order.get('price', '0')) # 限价订单挂单的价格
        result['avg_price'] = Decimal(order.get('avgPrice', '0'))
        result['original_qty'] = Decimal(order.get('origQty', '0'))
        result['executed_qty'] = Decimal(order.get('executedQty', '0'))
        cummulative_quote_qty = Decimal(order.get('cumQuote', '0'))
        result['cummulative_quote_qty'] = cummulative_quote_qty
        #result['position_side'] = order.get('positionSide')  # Long or short 订单里信息里没有这个字段返回
        result['reduce_only'] = order.get('reduceOnly', True)   # 是否只允许减仓（True 表示仅平仓不可开仓）
        result['close_position'] = order.get('closePosition', False) # 是否是 “全部平仓” 模式下的订单
        result['create_time'] = order.get('time')
        result['update_time'] = order.get('updateTime')

        # --- 成交明细 ---
        total_realized_pnl = Decimal('0')
        total_commission = Decimal('0')

        # 订单交易交易币数量，因为交易详情可能出现多条记录才完成订单，所以用累计，但是更多时候是直接从订单信息那里直接获取了
        total_qty = Decimal('0')

        for t in trades:
            qty = Decimal(str(t.get('qty', '0')))
            pnl = Decimal(str(t.get('realizedPnl', '0')))
            commission = Decimal(str(t.get('commission', '0')))

            total_qty += qty
            total_realized_pnl += pnl
            total_commission += commission

        fee_coin = trades[0].get("commissionAsset")
        logger.info(f"订单{order.get('orderId')}的手续费种类是{fee_coin}")

        result['order_fee_coin'] = fee_coin # 手续费支付币种

        result['total_qty'] = total_qty
        result['total_realized_pnl'] = total_realized_pnl
        result['order_fee_total'] = total_commission

        if trades[0].get("maker"):
            role = "MAKER"
            result['order_role'] = "MAKER"
        else:
            role = 'TAKER'
            result['order_role'] = 'TAKER'

        logger.info(f"订单{order.get('orderId')}的交易角色是{role}")
        if fee_coin =="BNB" and role == "MAKER":
            order_fee_rate =  Decimal("0.00018")
            result['order_fee_rate'] = order_fee_rate

            current_fee_coin_price = ClientUtils.update_market_price("BNBUSDT")
            result["order_fee_value_usdt"] = cummulative_quote_qty * order_fee_rate
            result["order_fee_coin_price"] = current_fee_coin_price
        elif fee_coin =="BNB" and role == "TAKER":
            order_fee_rate = Decimal("0.00045")
            result['order_fee_rate'] = order_fee_rate
            current_fee_coin_price = ClientUtils.update_market_price("BNBUSDT")
            result["order_fee_value_usdt"] = cummulative_quote_qty * order_fee_rate
            result["order_fee_coin_price"] = current_fee_coin_price
        elif fee_coin == "USDT" and role == "MAKER":
            order_fee_rate = Decimal("0.0002")
            result['order_fee_rate'] = order_fee_rate
            current_fee_coin_price = Decimal("1")
            result["order_fee_value_usdt"] = cummulative_quote_qty * order_fee_rate
            result["order_fee_coin_price"] = current_fee_coin_price
        elif fee_coin == "USDT" and role == "TAKER":
            order_fee_rate = Decimal("0.0005")
            result['order_fee_rate'] = order_fee_rate
            current_fee_coin_price = Decimal("1")
            result["order_fee_value_usdt"] = cummulative_quote_qty * order_fee_rate
            result["order_fee_coin_price"] = current_fee_coin_price
        elif role == "MAKER":
            order_fee_rate = Decimal("0.0002")
            result['order_fee_rate'] = order_fee_rate
            current_fee_coin_price = ClientUtils.update_market_price(fee_coin+"USDT")
            result["order_fee_value_usdt"] = cummulative_quote_qty * order_fee_rate
            result["order_fee_coin_price"] = current_fee_coin_price
        elif role == "TAKER":
            order_fee_rate = Decimal("0.0005")
            result['order_fee_rate'] = order_fee_rate
            current_fee_coin_price = ClientUtils.update_market_price(fee_coin+"USDT")
            result["order_fee_value_usdt"] = cummulative_quote_qty * order_fee_rate
            result["order_fee_coin_price"] = current_fee_coin_price


        if trades[0].get("buyer"):
            result['role_action_side'] = 'BUY'
        else:
            result['role_action_side'] = 'SELL'


        # 可选：计算净盈亏 = 盈亏 - 手续费
        result['net_profit'] = total_realized_pnl - total_commission

        return result

    @staticmethod
    def parse_limit_order(order: dict):
        """
          将期货订单信息和成交明细提取为统一字典格式
          """
        result = {}

        # --- 基础订单信息 ---
        result['order_id'] = order.get('orderId')
        result['client_order_id'] = order.get('clientOrderId')
        result['symbol'] = order.get('symbol')
        result['status'] = order.get('status')
        result['side'] = order.get('side')
        result['order_type'] = order.get('type')  # limit or MARKET
        result['original_price'] = Decimal(order.get('price', '0'))
        result['avg_price'] = Decimal(order.get('avgPrice', '0'))
        result['original_qty'] = Decimal(order.get('origQty', '0'))
        result['executed_qty'] = Decimal(order.get('executedQty', '0'))
        cummulative_quote_qty = Decimal(order.get('cumQuote', '0'))
        result['cummulative_quote_qty'] = cummulative_quote_qty
        result['position_side'] = order.get('positionSide')  # Long or short
        result['reduce_only'] = order.get('reduceOnly', True)
        result['close_position'] = order.get('closePosition', False)
        result['create_time'] = order.get('time')
        result['update_time'] = order.get('updateTime')



        return result

    @staticmethod
    def get_limit_order_status(symbol: str, order_id: int):
        """
        根据 orderId 和 symbol 获取指定订单状态
        :param symbol: 交易对，例如 'SOLUSDT'
        :param order_id: Binance 返回的 orderId
        :return: dict，包含订单详细信息，包括 status
        """
        try:
            client = ClientUtils.create_client()
            order = client.query_order(symbol=symbol, orderId=order_id)
            result = FuturesOrderUtils.parse_limit_order(order)
            return result

        except Exception as e:
            logger.info(f"获取限价订单状态失败: {e}")
            raise

    @staticmethod
    def get_filled_order_status(symbol: str, order_id: int):
        """
        根据 orderId 和 symbol 获取指定订单状态
        :param symbol: 交易对，例如 'SOLUSDT'
        :param order_id: Binance 返回的 orderId
        :return: dict，包含订单详细信息，包括 status
        """
        try:
            client = ClientUtils.create_client()
            order = client.query_order(symbol=symbol, orderId=order_id)

            trades = client.get_account_trades(symbol=symbol, orderId=order_id)
            result = FuturesOrderUtils.parse_filled_futures_order(order,trades)
            return result

        except Exception as e:
            logger.info(f"获取已完成订单状态失败: {e}")
            raise


    @staticmethod
    def order_exists(active_orders, price, qty, side):
        """
        检查是否已经存在同价格、同数量、同方向的活跃订单
        :param active_orders: dict 当前活跃订单（例如 futures_globals.short_active_orders）
        :param price: 价格
        :param qty: 数量
        :param side: "BUY" 或 "SELL"
        :return: True/False
        """
        logger.info(f"开始验证对应订单是否存在")
        for o in active_orders.values():
            if (
                    Decimal(o["original_price"]) == Decimal(price)
                    and o["side"] == side
            ):
                return True
        return False

    @staticmethod
    def create_market_order(
            symbol: str,
            side: str,
            quantity: Decimal,
            position_side: str = None,
            margin_type: str = None,
            leverage: int = None):

        """
        通用期货市价单方法，支持杠杆、逐仓/全仓、对冲模式，并校验最小名义金额

        :param symbol: 交易对，例如 "CRVUSDT"
        :param side: "BUY" 或 "SELL"
        :param quantity: 下单数量
        :param position_side: 对冲模式下必须指定 "LONG" 或 "SHORT"
        :param margin_type: "ISOLATED" 或 "CROSSED"
        :param leverage: 杠杆倍数
        :return: 下单响应或 None
        """

        client = ClientUtils.create_client()

        # ✅ 4. 校验最小名义金额 >= 5 USDT
        try:
            ticker = client.ticker_price(symbol=symbol)
            current_price = Decimal(ticker['price'])

            min_qty = futures_globals.min_notional / current_price

            # 自动修正数量
            if quantity < min_qty:
                # quantity = min_qty.quantize(futures_globals.quantity_precision, rounding=ROUND_DOWN)
                quantity = GeneralUtils.decimal_round(min_qty, futures_globals.quantity_precision,
                                                      rounding_mode=ROUND_DOWN)
                logger.info(f"数量过小，自动调整为最小下单量 {quantity}")
            else:
                # quantity = quantity.quantize(futures_globals.quantity_precision, rounding=ROUND_DOWN)
                quantity = GeneralUtils.decimal_round(quantity, futures_globals.quantity_precision,
                                                      rounding_mode=ROUND_DOWN)

        except Exception as e:
            logger.error(f"{symbol} 获取当前价格失败: {e}")
            raise

        # ✅ 5. 构造订单参数
        order_params = {
            "symbol": symbol,
            "side": side.upper(),
            "type": "MARKET",
            "quantity": quantity
        }

        # ✅ 对冲模式才允许 positionSide
        # ❌ 不要手动传 reduceOnly，否则出现 (400, -1106)
        if futures_globals.position_mode in POSITION_MODE_HEDGE and position_side:
            order_params["positionSide"] = position_side.upper()

        # ✅ 6. 下单
        try:
            order = client.new_order(**order_params)
            logger.info(f"{symbol} 市价单下单成功: {order}")
            return order

        except Exception as e:
            logger.error(f"{symbol} 市价单下单失败: {e}")
            raise

    @staticmethod
    def cancel_all_orders(symbol="BTCUSDT"):
        try:
            client = ClientUtils.create_client()
            resp = client.cancel_open_orders(symbol=symbol)
            logger.info(f"{symbol} 未完成订单已全部取消:")
            logger.info(resp)
        except Exception as e:
            logger.info("取消订单失败:", e)
            raise

    @staticmethod
    def cancel_order_by_id(symbol,order_id):
        try:
            client = ClientUtils.create_client()
            resp = client.cancel_order(symbol=symbol,orderId=order_id)
            logger.info(f"{symbol} 未完成订单已取消:")
            logger.info(resp)
            return True
        except Exception as e:
            logger.info("取消订单失败:", e)
            raise


    @staticmethod
    def close_all_positions(symbol="BTCUSDT"):
        try:
            # 查询当前持仓
            client = ClientUtils.create_client()
            positions = client.get_position_risk()
            for pos in positions:
                if pos["symbol"] == symbol:
                    qty = Decimal(pos["positionAmt"])
                    if qty == 0:
                        logger.info(f"{symbol} 当前没有持仓，无需平仓")
                        return

                    # 对冲模式必须指定 positionSide
                    position_mode = client.get_position_mode()
                    dual_side = position_mode.get("dualSidePosition", False)

                    if qty > 0:
                        side = "SELL"
                        position_side = "LONG" if dual_side else "BOTH"
                    else:
                        side = "BUY"
                        position_side = "SHORT" if dual_side else "BOTH"

                    qty_to_close = abs(qty)
                    # 下市价单平仓
                    resp = client.new_order(
                        symbol=symbol,
                        side=side,
                        type="MARKET",
                        quantity=qty_to_close,
                        positionSide=position_side
                    )
                    logger.info(f"{symbol} 仓位已平掉:", resp)
                    return
            logger.info(f"{symbol} 没找到持仓信息")
        except Exception as e:
            logger.info("平仓失败:", e)

    @staticmethod
    def close_position(symbol: str, position_side: str = None):
        """
        平掉一个指定仓位（支持单向/对冲模式）
        :param symbol: 交易对，例如 "SOLUSDT"
        :param position_side: 对冲模式下指定仓位 "LONG" 或 "SHORT"，单向模式填 None
        """
        # 查询账户持仓模式
        client = ClientUtils.create_client()
        mode_info = client.get_position_mode()
        dual_side = mode_info.get("dualSidePosition", False)

        # 获取当前持仓
        positions = client.get_position_risk(symbol=symbol)
        qty = 0
        side = None

        if dual_side:  # 对冲模式
            if position_side not in ["LONG", "SHORT"]:
                raise ValueError("对冲模式下必须指定 position_side 为 'LONG' 或 'SHORT'")
            for pos in positions:
                if pos["positionSide"] == position_side:
                    qty = Decimal(pos["positionAmt"])
                    break
            if qty == 0:
                logger.info(f"{symbol} {position_side} 仓位为空，无需平仓。")
                return None
            if position_side == "LONG" and qty > 0:  # 多仓
                side = "SELL"
            elif position_side == "SHORT" and qty < 0:  # 空仓
                side = "BUY"

            order_params = {
                "symbol": symbol,
                "side": side,
                "type": "MARKET",
                "quantity": abs(qty),
                "positionSide": position_side
            }

        else:  # 单向模式
            qty = Decimal(positions[0]["positionAmt"])
            if qty == 0:
                logger.info(f"{symbol} 仓位为空，无需平仓。")
                return None
            if qty > 0:  # 多仓 → 卖出平仓
                side = "SELL"
            elif qty < 0:  # 空仓 → 买入平仓
                side = "BUY"

            order_params = {
                "symbol": symbol,
                "side": side,
                "type": "MARKET",
                "quantity": abs(qty)
            }

        # 执行下单
        try:
            # response = client.new_order(**order_params)
            resp = client.new_order(**order_params)
            logger.info(f"{symbol} 仓位已平掉: {resp}")
            return resp
        except Exception as e:
            logger.info("平仓失败:", e)
            raise

    @staticmethod
    def place_limit_order(
            symbol: str,
            side: str,
            price: Decimal,
            quantity: Decimal,
            position_side: str = None,  # 对冲模式下：LONG/SHORT, 单向模式填 None
            time_in_force: str = "GTC"
    ):
        """
        通用限价单下单方法（安全版 & 兼容保证金判断）
        """
        try:
            client = ClientUtils.create_client()
            # 4. 封装下单参数
            order_params = {
                "symbol": symbol,
                "side": side.upper(),
                "type": "LIMIT",
                "price": price,
                "quantity": quantity,
                "timeInForce": time_in_force
            }

            if futures_globals.position_mode in POSITION_MODE_HEDGE and position_side:
                order_params["positionSide"] = position_side.upper()

            # 5. 发单
            response = client.new_order(**order_params)
            logger.info(f"{symbol} 限价单下单成功: {response}")
            return response

        except Exception as e:
            logger.warning(f"{symbol} 限价单下单失败: {e}")
            raise

    @staticmethod
    def get_position_info(symbol: str):
        """
        获取当前交易对的持仓信息（支持对冲模式，返回 LONG/SHORT 分开结果）
        :param symbol: 交易对，例如 "CRVUSDT"
        :return: dict {
            "symbol": "CRVUSDT",
            "LONG": { ... } 或 None,
            "SHORT": { ... } 或 None
        }
        """
        client = ClientUtils.create_client()

        try:
            positions = client.get_position_risk()
            result = {
                "symbol": symbol,
                "LONG": None,
                "SHORT": None
            }

            for pos in positions:
                if pos["symbol"] == symbol and Decimal(pos["positionAmt"]) != 0:
                    position_amt = Decimal(pos["positionAmt"])
                    side = pos.get("positionSide", "BOTH")  # 对冲模式有 LONG/SHORT，单向模式是 BOTH
                    if position_amt < 0 and side == "BOTH" :
                        position_side = "SHORT"
                    elif position_amt > 0 and side == "BOTH" :
                        position_side = "LONG"
                    else:
                        position_side = side

                    # 保存所有字段 + 注释
                    position_data = {
                        # 1️⃣ 风控相关
                        "adl": pos.get("adl"),  # 自动减仓优先级，1~5，越大表示越优先被减仓

                        # 2️⃣ 订单簿相关
                        "askNotional": Decimal(str(pos.get("askNotional", 0))),  # 卖单挂单名义价值
                        "bidNotional": Decimal(str(pos.get("bidNotional", 0))),  # 买单挂单名义价值

                        # 3️⃣ 价格相关
                        "breakEvenPrice": Decimal(str(pos.get("breakEvenPrice", 0))),  # 保本价格（含手续费）
                        "entryPrice": Decimal(str(pos.get("entryPrice", 0))),  # 开仓均价
                        "markPrice": Decimal(str(pos.get("markPrice", 0))),  # 标记价格（用来算浮盈亏和强平）
                        "liquidationPrice": Decimal(str(pos.get("liquidationPrice", 0))),  # 强平价格

                        # 4️⃣ 保证金相关
                        "initialMargin": Decimal(str(pos.get("initialMargin", 0))),  # 初始保证金（含委托）
                        "maintMargin": Decimal(str(pos.get("maintMargin", 0))),  # 维持保证金（动态变化）
                        "marginAsset": pos.get("marginAsset", "USDT"),  # 保证金币种（一般 USDT）
                        "isolatedMargin": Decimal(str(pos.get("isolatedMargin", 0))),  # 逐仓保证金，逐仓才有，全仓为 0
                        "isolatedWallet": Decimal(str(pos.get("isolatedWallet", 0))),  # 逐仓仓位的实际保证金钱包，全仓为 0
                        "positionInitialMargin": Decimal(str(pos.get("positionInitialMargin", 0))),  # 仓位保证金（不含挂单）
                        "openOrderInitialMargin": Decimal(str(pos.get("openOrderInitialMargin", 0))),  # 挂单所需保证金

                        # 5️⃣ 仓位相关
                        "symbol": pos.get("symbol"),  # 交易对，例如 CRVUSDT
                        "positionAmt": Decimal(str(pos.get("positionAmt", 0))),  # 仓位数量，正=多仓，负=空仓
                        "notional": Decimal(str(pos.get("notional", 0))),  # 仓位名义价值 = 数量 × 标记价格
                        "positionSide": position_side,  # LONG / SHORT / BOTH
                        "unRealizedProfit": Decimal(str(pos.get("unRealizedProfit", 0))),  # 未实现盈亏

                        # 6️⃣ 时间
                        "updateTime": int(pos.get("updateTime", 0))  # 最近更新时间（毫秒时间戳）
                    }

                    # 存入结果
                    if position_side in ["LONG", "SHORT"]:
                        result[position_side] = position_data
                    else:
                        # 单向模式 → 存到 LONG
                        result["LONG"] = position_data

            # 如果没有仓位
            if result["LONG"] is None and result["SHORT"] is None:
                logger.info(f"{symbol} 当前没有持仓")

            return result

        except Exception as e:
            logger.info(f"获取 {symbol} 持仓信息失败:", e)
            raise

    @staticmethod
    def place_take_profit_order_market(
            symbol: str,
            side: str,  # "BUY" 或 "SELL"，表示开仓方向
            position_side: str = None,  # 对冲模式下仓位 "LONG"/"SHORT"，单向模式填 None
            stop_price: Decimal = None  # 触发价格
    ):
        """
        市价止盈单（触发后按市价全平仓）
        注意：
        - 单向模式下不要传 position_side
        - 对冲模式下必须传 position_side
        - 使用 TAKE_PROFIT_MARKET 自动全平，无需传 reduceOnly
        """
        try:
            client = ClientUtils.create_client()

            # 构造订单参数
            # tp_order = {
            #     "symbol": symbol,
            #     "side": side.upper(),  # 平仓方向
            #     "type": "TAKE_PROFIT_MARKET",
            #     "closePosition": "TRUE",  # 全平仓
            #     "stopPrice": str(stop_price),
            #     "workingType": "CONTRACT_PRICE"  # 避免触发 Binance 的空 body bug
            # }

            tp_order = {
                "algoType": "CONDITIONAL",
                "symbol": symbol,
                "side": side.upper(),  # 平仓方向
                "type": "TAKE_PROFIT_MARKET",
                "closePosition": "TRUE",  # 全平仓
                "triggerPrice": str(stop_price),
                "workingType": "CONTRACT_PRICE"  # 避免触发 Binance 的空 body bug
            }

            # 对冲模式才加 positionSide
            mode_info = client.get_position_mode()
            dual_side = mode_info.get("dualSidePosition", False)

            if dual_side:
                if position_side not in ["LONG", "SHORT"]:
                    raise ValueError("对冲模式下必须指定 position_side 为 'LONG' 或 'SHORT'")
                tp_order["positionSide"] = position_side.upper()

            # 下单
            # resp = client.new_order(**tp_order)
            resp = client.sign_request(
                "POST", "/fapi/v1/algoOrder",
                tp_order
            )

            logger.info(f"{symbol} 市价止盈单下单成功: {resp}")
            return resp

        except Exception as e:
            logger.error(f"{symbol} 市价止盈单下单失败: {e}")
            raise e



    @staticmethod
    def place_stop_loss_order_market(
            symbol: str,
            side: str,  # "BUY" 或 "SELL"，表示平仓方向
            position_side: str = None,  # 对冲模式下 "LONG"/"SHORT"
            stop_price: Decimal = None  # 触发价格
    ):
        """
        市价止损单（触发后按市价全平）
        注意：
        - 单向模式下不要传 position_side
        - 对冲模式下必须传 position_side
        - 使用 STOP_MARKET 自动全平，无需传 reduceOnly
        """
        try:
            client = ClientUtils.create_client()

            # 构造订单参数
            # sl_order = {
            #     "symbol": symbol,
            #     "side": side.upper(),  # 平仓方向
            #     "type": "STOP_MARKET",
            #     "closePosition": "true",  # 全平仓
            #     "stopPrice": stop_price,
            # }

            sl_order = {
                "algoType": "CONDITIONAL",
                "symbol": symbol,
                "side": side.upper(),  # 平仓方向
                "type": "STOP_MARKET",
                "closePosition": "true",  # 全平仓
                "triggerPrice": stop_price,
            }

            # 检查是否对冲模式
            mode_info = client.get_position_mode()
            dual_side = mode_info.get("dualSidePosition", False)

            if dual_side:
                if position_side not in ["LONG", "SHORT"]:
                    raise ValueError("对冲模式下必须指定 position_side 为 'LONG' 或 'SHORT'")
                sl_order["positionSide"] = position_side.upper()

            # 下单
            # resp = client.new_order(**sl_order)
            resp = client.sign_request(
                "POST", "/fapi/v1/algoOrder",
                sl_order
            )

            logger.info(f"{symbol} 市价止损单下单成功: {resp}")
            return resp

        except Exception as e:
            logger.error(f"{symbol} 市价止损单下单失败: {e}")
            raise e


    # 这个跟踪委托需要不断的更新仓位数量，但是可以传一个大点值来达到
    @staticmethod
    def place_trailing_stop_loss_order(
            symbol: str,
            side: str,  # "BUY" 或 "SELL"，表示平仓方向
            position_side: str = None,  # 对冲模式下 "LONG"/"SHORT"
            callback_rate: Decimal = None,  # 跟踪百分比，例如 0.5 表示 0.5%
            quantity: Decimal = None,
            activation_price: Decimal = None  # 启动跟踪的价格，可选
    ):
        """
        跟踪委托（触发后按市价全平）
        注意：
        - 单向模式下不要传 position_side
        - 对冲模式下必须传 position_side
        - callbackRate 为触发后跟踪比例，必填
        - activationPrice 可选，不传则以市价为起始跟踪价格
        """
        try:
            client = ClientUtils.create_client()

            # 构造跟踪委托参数
            ts_order = {
                "algoType": "CONDITIONAL",
                "symbol": symbol,
                "side": side.upper(),  # 平仓方向
                "type": "TRAILING_STOP_MARKET",
                "callbackRate": float(callback_rate),  # Binance 要求 float
                "quantity": quantity,
            }

            if activation_price is not None:
                ts_order["activationPrice"] = float(activation_price)

            # 检查是否对冲模式
            mode_info = client.get_position_mode()
            dual_side = mode_info.get("dualSidePosition", False)

            if dual_side:
                if position_side not in ["LONG", "SHORT"]:
                    raise ValueError("对冲模式下必须指定 position_side 为 'LONG' 或 'SHORT'")
                ts_order["positionSide"] = position_side.upper()

            # 下单
            resp = client.sign_request(
                "POST", "/fapi/v1/algoOrder",
                ts_order
            )

            logger.info(f"{symbol} 跟踪止损单下单成功: {resp}")
            return resp

        except Exception as e:
            logger.error(f"{symbol} 跟踪止损单下单失败: {e}")
            raise e

    @staticmethod
    def place_trailing_take_profit_order(
            symbol: str,
            side: str,  # "BUY" 或 "SELL"，表示平仓方向
            position_side: str = None,  # 对冲模式下 "LONG"/"SHORT"
            callback_rate: Decimal = None,  # 跟踪百分比，例如 0.5 表示 0.5%
            quantity: Decimal = None,
            activation_price: Decimal = None  # 启动跟踪的价格，可选
    ):
        """
        跟踪止盈单（触发后按市价平仓，锁定利润）
        注意：
        - 单向模式下不要传 position_side
        - 对冲模式下必须传 position_side
        - callbackRate 为触发后跟踪比例，必填
        - activationPrice 可选，不传则以市价为起始跟踪价格
        """
        try:
            client = ClientUtils.create_client()

            # 构造跟踪止盈委托参数
            tp_order = {
                "algoType": "CONDITIONAL",
                "symbol": symbol,
                "side": side.upper(),  # 平仓方向
                "type": "TRAILING_STOP_MARKET",
                "callbackRate": float(callback_rate),  # Binance 要求 float
                "quantity": quantity,
            }

            if activation_price is not None:
                tp_order["activationPrice"] = float(activation_price)

            # 检查是否对冲模式
            mode_info = client.get_position_mode()
            dual_side = mode_info.get("dualSidePosition", False)

            if dual_side:
                if position_side not in ["LONG", "SHORT"]:
                    raise ValueError("对冲模式下必须指定 position_side 为 'LONG' 或 'SHORT'")
                tp_order["positionSide"] = position_side.upper()

            # 下单
            resp = client.sign_request(
                "POST", "/fapi/v1/algoOrder",
                tp_order
            )

            logger.info(f"{symbol} 跟踪止盈单下单成功: {resp}")
            return resp

        except Exception as e:
            logger.error(f"{symbol} 跟踪止盈单下单失败: {e}")
            raise e
