import sys
from decimal import Decimal, ROUND_DOWN

from utils.client_utils import ClientUtils
from utils.enums import POSITION_MODE_HEDGE
from utils.general_utils import GeneralUtils
from config import coin_futures_globals
from utils.logger import logger

class CoinFuturesOrderUtils:

    @staticmethod
    def get_symbol_rules(symbol):

        try:
            # 调用交易所API获取交易对信息
            client = ClientUtils.create_client()
            exchange_info = client.exchange_info()  # 获取所有交易对信息
            symbol_info = next((s for s in exchange_info['symbols'] if s['symbol'] == symbol), None)
            if not symbol_info:
                raise ValueError(f"未找到交易对 {symbol} 的信息")

            # 初始化规则字典
            rules = {
                'symbol': symbol,
                'contract_size': int(symbol_info.get('contractSize', 1)),  # 币本位面值
                'price_precision': int(symbol_info.get('pricePrecision', 0)),  # 价格位精度
                'quantity_precision': int(symbol_info.get('quantityPrecision', 0)),  # 数量位精度
                'lot_size': {},
                'price_filter': {},
                'min_notional': Decimal('0')
            }

            # 解析过滤器规则
            for filter_item in symbol_info.get('filters', []):
                filter_type = filter_item.get('filterType')

                # 处理数量规则（LOT_SIZE）
                if filter_type == 'LOT_SIZE':
                    rules['lot_size'] = {

                        'min_qty': GeneralUtils.to_decimal(filter_item.get('minQty', 0), 8),
                        'max_qty': GeneralUtils.to_decimal(filter_item.get('maxQty', 0), 9),
                        'step_size': GeneralUtils.to_decimal(filter_item.get('stepSize', 0), 9),
                    }

                # 处理价格规则（PRICE_FILTER）
                elif filter_type == 'PRICE_FILTER':
                    rules['price_filter'] = {

                        'min_price': GeneralUtils.to_decimal(filter_item.get('minPrice', 0), 9),
                        'max_price': GeneralUtils.to_decimal(filter_item.get('maxPrice', 0), 9),
                        'tick_size': GeneralUtils.to_decimal(filter_item.get('tickSize', 0), 9),
                    }

                # 处理最小交易金额（NOTIONAL）
                elif filter_type in ('NOTIONAL', 'MIN_NOTIONAL'):
                    # rules['min_notional'] = float(filter_item.get('minNotional', 0))
                    rules['max_notional'] = GeneralUtils.to_decimal(filter_item.get('maxNotional', 0), 9)
                    rules['min_notional'] = GeneralUtils.to_decimal(filter_item.get('minNotional', 0), 9)

            # 验证关键规则是否存在
            if not rules['lot_size']:
                logger.warning(f"交易对 {symbol} 未找到 LOT_SIZE 规则")
            if not rules['price_filter']:
                logger.warning(f"交易对 {symbol} 未找到 PRICE_FILTER 规则")

            logger.info(f"成功获取交易对 {symbol} 的交易规则")
            return rules

        except Exception as e:
            logger.error(f"获取交易对 {symbol} 规则失败: {str(e)}", exc_info=True)
            raise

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
                parsed_order = CoinFuturesOrderUtils.parse_open_limit_order(order)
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
            if order['price'] == price and order['side'] == side:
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
            price = info.get("price", "未知价格")
            type = info.get("type", "未知方向")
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
        result['pair'] = order.get('pair') # 标的交易对
        result['status'] = order.get('status')
        result['side'] = order.get('side')
        result['order_type'] = order.get('type')  # limit or MARKET
        result['original_price'] = Decimal(order.get('price', '0')) # 限价订单挂单的价格
        result['avg_price'] = Decimal(order.get('avgPrice', '0'))
        result['original_qty'] = Decimal(order.get('origQty', '0'))
        result['executed_qty'] = Decimal(order.get('executedQty', '0'))
        cummulative_quote_qty = Decimal(order.get('cumBase', '0')) # 成交金额（标的数量），就是实际消耗或获得了多少币（但是这还没有扣除手续费）
        result['cummulative_quote_qty'] = cummulative_quote_qty # ???TODO 待查验作用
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
        # pair = trades[0].get("pair") # 标的交易对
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

        if role == "MAKER":
            order_fee_rate = Decimal("0.0002")
            result['order_fee_rate'] = order_fee_rate
            current_fee_coin_price = ClientUtils.update_market_price(coin_futures_globals.symbol)
            result["order_fee_value_usdt"] = cummulative_quote_qty * order_fee_rate
            result["order_fee_coin_price"] = current_fee_coin_price
        elif role == "TAKER":
            order_fee_rate = Decimal("0.0005")
            result['order_fee_rate'] = order_fee_rate
            current_fee_coin_price = ClientUtils.update_market_price(coin_futures_globals.symbol)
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
        result['pair'] = order.get('pair')  # 标的交易对
        result['status'] = order.get('status')
        result['side'] = order.get('side')
        result['order_type'] = order.get('type')  # limit or MARKET
        result['original_price'] = Decimal(order.get('price', '0'))
        result['avg_price'] = Decimal(order.get('avgPrice', '0'))
        result['original_qty'] = Decimal(order.get('origQty', '0'))
        result['executed_qty'] = Decimal(order.get('executedQty', '0'))
        cummulative_quote_qty = Decimal(order.get('cumBase', '0'))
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
            result = CoinFuturesOrderUtils.parse_limit_order(order)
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
            result = CoinFuturesOrderUtils.parse_filled_futures_order(order,trades)
            return result

        except Exception as e:
            logger.info(f"获取已完成订单状态失败: {e}")
            raise


    @staticmethod
    def order_exists(active_orders, price, qty, side):
        """
        检查是否已经存在同价格、同数量、同方向的活跃订单
        :param active_orders: dict 当前活跃订单（例如 coin_futures_globals.short_active_orders）
        :param price: 价格
        :param qty: 数量
        :param side: "BUY" 或 "SELL"
        :return: True/False
        """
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
            # min_qty = coin_futures_globals.min_notional / current_price
            min_qty = 1
            # 自动修正数量
            if quantity < min_qty:
                # quantity = min_qty.quantize(coin_futures_globals.quantity_precision, rounding=ROUND_DOWN)
                quantity = Decimal(min_qty)
                logger.info(f"数量过小，自动调整为最小下单量 {quantity}")
            else:
                # quantity = quantity.quantize(coin_futures_globals.quantity_precision, rounding=ROUND_DOWN)
                quantity = GeneralUtils.decimal_round(quantity, coin_futures_globals.quantity_precision,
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
        if coin_futures_globals.position_mode in POSITION_MODE_HEDGE and position_side:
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

            if coin_futures_globals.position_mode in POSITION_MODE_HEDGE and position_side:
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
        获取币本位合约当前交易对的持仓信息
        :param symbol: 交易对，例如 "BTCUSD_PERP"
        :return: dict 包含 LONG 和 SHORT 的持仓详情
        """
        # 注意：币本位需确保 client 是通过 CMFutures(dapi) 初始化
        client = ClientUtils.create_client()

        try:
            # 获取币本位持仓风险信息
            positions = client.get_position_risk()
            result = {
                "symbol": symbol,
                "LONG": None,
                "SHORT": None
            }

            for pos in positions:
                # 过滤指定交易对且持仓张数不为 0 的数据
                if pos["symbol"] == symbol and Decimal(pos["positionAmt"]) != 0:
                    position_amt = Decimal(pos["positionAmt"])
                    raw_side = pos.get("positionSide", "BOTH")

                    # 处理持仓方向 (单向模式 BOTH 映射为 LONG 或 SHORT)
                    if raw_side == "BOTH":
                        position_side = "LONG" if position_amt > 0 else "SHORT"
                    else:
                        position_side = raw_side

                    # 按照提供的 JSON 字段进行数据清洗
                    position_data = {
                        "symbol": pos.get("symbol"),
                        "positionAmt": position_amt,  # 持仓张数，正数为多，负数为空
                        "entryPrice": Decimal(pos.get("entryPrice", 0)),  # 开仓均价
                        "breakEvenPrice": Decimal(pos.get("breakEvenPrice", 0)),  # 盈亏平衡价
                        "markPrice": Decimal(pos.get("markPrice", 0)),  # 标记价格
                        "unRealizedProfit": Decimal(pos.get("unRealizedProfit", 0)),  # 未实现盈亏 (单位是币)
                        "liquidationPrice": Decimal(pos.get("liquidationPrice", 0)),  # 强平价格

                        # 币本位特有字段
                        "leverage": int(pos.get("leverage", 0)),  # 当前杠杆倍数
                        "maxQty": Decimal(pos.get("maxQty", 0)),  # 当前杠杆允许的最大张数
                        "marginType": pos.get("marginType"),  # 保证金模式 (cross/isolated)
                        "isolatedMargin": Decimal(pos.get("isolatedMargin", 0)),  # 逐仓保证金
                        "isAutoAddMargin": pos.get("isAutoAddMargin") == "true",  # 是否自动追加保证金

                        "positionSide": position_side,  # LONG / SHORT
                        "updateTime": int(pos.get("updateTime", 0))  # 更新时间戳
                    }

                    # 归入结果字典
                    if position_side == "LONG":
                        result["LONG"] = position_data
                    elif position_side == "SHORT":
                        result["SHORT"] = position_data

            # 打印日志
            if result["LONG"] is None and result["SHORT"] is None:
                logger.info(f"🔍 {symbol} 当前无任何活动持仓")
            else:
                if result["LONG"]:
                    logger.info(f"✅ {symbol} 多头持仓: {result['LONG']['positionAmt']} 张")
                if result["SHORT"]:
                    logger.info(f"✅ {symbol} 空头持仓: {result['SHORT']['positionAmt']} 张")

            return result

        except Exception as e:
            logger.error(f"❌ 获取币本位 {symbol} 持仓信息失败: {str(e)}", exc_info=True)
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
            tp_order = {
                "symbol": symbol,
                "side": side.upper(),  # 平仓方向
                "type": "TAKE_PROFIT_MARKET",
                "closePosition": "TRUE",  # 全平仓
                "stopPrice": str(stop_price),
                "workingType": "CONTRACT_PRICE"  # 避免触发 Binance 的空 body bug
            }

            # tp_order = {
            #     "algoType": "CONDITIONAL",
            #     "symbol": symbol,
            #     "side": side.upper(),  # 平仓方向
            #     "type": "TAKE_PROFIT_MARKET",
            #     "closePosition": "TRUE",  # 全平仓
            #     "triggerPrice": str(stop_price),
            #     "workingType": "CONTRACT_PRICE"  # 避免触发 Binance 的空 body bug
            # }

            # 对冲模式才加 positionSide
            mode_info = client.get_position_mode()
            dual_side = mode_info.get("dualSidePosition", False)

            if dual_side:
                if position_side not in ["LONG", "SHORT"]:
                    raise ValueError("对冲模式下必须指定 position_side 为 'LONG' 或 'SHORT'")
                tp_order["positionSide"] = position_side.upper()

            # 下单
            resp = client.new_order(**tp_order)
            # resp = client.sign_request(
            #     "POST", "/dapi/v1/algoOrder",
            #     tp_order
            # )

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
            sl_order = {
                "symbol": symbol,
                "side": side.upper(),  # 平仓方向
                "type": "STOP_MARKET",
                "closePosition": "true",  # 全平仓
                "stopPrice": stop_price,
            }

            # sl_order = {
            #     "algoType": "CONDITIONAL",
            #     "symbol": symbol,
            #     "side": side.upper(),  # 平仓方向
            #     "type": "STOP_MARKET",
            #     "closePosition": "true",  # 全平仓
            #     "triggerPrice": stop_price,
            # }

            # 检查是否对冲模式
            mode_info = client.get_position_mode()
            dual_side = mode_info.get("dualSidePosition", False)

            if dual_side:
                if position_side not in ["LONG", "SHORT"]:
                    raise ValueError("对冲模式下必须指定 position_side 为 'LONG' 或 'SHORT'")
                sl_order["positionSide"] = position_side.upper()

            # 下单
            resp = client.new_order(**sl_order)
            # resp = client.sign_request(
            #     "POST", "/dapi/v1/algoOrder",
            #     sl_order
            # )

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
