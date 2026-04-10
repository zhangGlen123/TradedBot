import decimal
import time
from datetime import datetime
from decimal import Decimal

from binance.error import ClientError


from utils.client_utils import ClientUtils
from utils.enums import SIDE_BUY, ORDER_TYPE_MARKET, ORDER_TYPE_LIMIT, SIDE_SELL
from utils.general_utils import GeneralUtils
from utils.logger import logger

from config import spot_globals


class SpotOrderUtils:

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
    def check_order():
        # 获取当前挂单
        client = ClientUtils.create_client()
        open_orders = client.get_open_orders(symbol=spot_globals.symbol)
        open_orders = open_orders['data'] if isinstance(open_orders, dict) else open_orders
        open_order_prices = {Decimal(order['price']) for order in open_orders}

        # 获取当前市场价格
        ticker = client.ticker_price(symbol=spot_globals.symbol)
        current_price = Decimal(ticker['price'])

        # 遍历目标价格
        for price in spot_globals.grid_prices:
            if price in open_order_prices:
                print(f"价格 {price} 已经有挂单，跳过")
                continue
            qty = GeneralUtils.decimal_round((spot_globals.each_buy_amount / price), spot_globals.step_size, decimal.ROUND_DOWN)

            if current_price > price:
                # 创建卖单
                print(f"当前价 {current_price} > {price}，创建卖单")
                order = client.new_order(
                    symbol=spot_globals.symbol,
                    side=SIDE_SELL,
                    type=ORDER_TYPE_LIMIT,
                    timeInForce="GTC",
                    quantity=str(qty),
                    price=str(price)
                )
            else:
                # 创建买单
                print(f"当前价 {current_price} < {price}，创建买单")
                order = client.new_order(
                    symbol=spot_globals.symbol,
                    side=SIDE_BUY,
                    type=ORDER_TYPE_LIMIT,
                    timeInForce="GTC",
                    quantity=str(qty),
                    price=str(price)
                )

    @staticmethod
    def create_market_buy(qty):
        """创建市价买单（示例方法，实际需根据API实现）"""
        logger.info(f"创建市价买入订单，用 USDT 买入: {qty} {spot_globals.trade_coin}")
        try:
            client = ClientUtils.create_client()
            order = client.new_order(
                symbol=spot_globals.symbol,
                side=SIDE_BUY,
                type=ORDER_TYPE_MARKET,
                quantity=str(qty)
            )
            order_id = order.get("orderId")  # 订单ID
            order_info = SpotOrderUtils.parse_limit_market_order(order) # 订单详情
            order_info["order"] = order
            return order_info

        except Exception as e:
            logger.info(f"市价买入失败: {e},请检查网络和方法参数传输的数值")
            raise

    @staticmethod
    def place_limit_order(price, side, qty):
        """创建限价订单"""
        if not qty or qty == Decimal('0'):
            raise ValueError("订单数量不符合规范")

        try:
            client = ClientUtils.create_client()
            order = client.new_order(
                symbol=spot_globals.symbol,
                side=side,
                type=ORDER_TYPE_LIMIT,
                price=str(price),
                quantity=str(qty),
                timeInForce='GTC'
            )
            # 记录活跃订单
            order_id = order['orderId']

            order_info = SpotOrderUtils.parse_limit_market_order(order)

            order_info["order"] = order


            logger.info(f"📝 挂{side}单: {qty}{spot_globals.trade_coin} @ {price} {spot_globals.symbol}")
            return order_info
        except ClientError as e:
            # 判断账户余额不足
            if "insufficient balance" in str(e).lower():
                logger.warning(f"⚠️ 挂单失败：账户余额不足, 挂单数量: {qty}")
                return None  # 或根据业务需要返回特定标记
            else:
                logger.error(f"❌ 限价单创建失败（ClientError）: {e}")
                raise
        except Exception as e:
            logger.info(f"创建订单失败,挂单数量:{qty}: {e}")
            raise

    @staticmethod
    def parse_limit_market_order(order: dict) -> dict:
        """
        将交易所返回的订单数据标准化为统一格式，方便记录和计算成本/利润

        返回字段：
        - order_id: 交易所订单ID
        - client_order_id: 客户端订单ID
        - symbol: 交易对
        - side: 买/卖
        - type: 订单类型
        - status: 订单状态
        - price: 下单价格（市价单通常为0）
        - avg_price: 平均成交价格
        - orig_qty: 下单数量
        - executed_qty: 已成交数量
        - total_amount: 成交总金额（报价币）
        - fee: 手续费总额
        - fee_coin: 手续费币种
        - transact_time: 成交时间 datetime
        - fills: 每笔成交明细（原始列表）
        """

        executed_qty = Decimal(order.get("executedQty", "0"))
        total_amount = Decimal(order.get("cummulativeQuoteQty", "0"))

        # 计算平均成交价，避免市价单 price 为 0
        avg_price = (total_amount / executed_qty) if executed_qty > 0 else Decimal("0")

        # 累计手续费
        total_fee = Decimal("0")
        fee_coin = ""
        fills = order.get("fills", [])
        for f in fills:
            fee = Decimal(f.get("commission", "0"))
            coin = f.get("commissionAsset", "")
            total_fee += fee
            fee_coin = coin  # 如果多笔成交，手续费币种通常相同

        # 转换时间戳
        transact_ts = order.get("transactTime") or order.get("time")
        transact_time = datetime.fromtimestamp(transact_ts / 1000) if transact_ts else None

        # 处理 order_price
        if order.get("type") == "MARKET" and fills:
            # 市价单 → 用第一条成交价
            order_price = Decimal(fills[0].get("price", "0"))# 一般第一个交易记录的价格就是创建订单时币种的价格
        else:
            # 限价单 → 用下单时的 price
            order_price = Decimal(order.get("price", "0"))

        return {
            "order_id": order.get("orderId"),
            "client_order_id": order.get("clientOrderId"), # 客户端订单id
            "symbol": order.get("symbol"), # 交易对
            "side": order.get("side"), # 买/卖
            "type": order.get("type"), #  订单类型 限价单/市价单
            "status": order.get("status"), # 订单状态：FILLED、

            "price": Decimal(order.get("price", "0")), # 下单价格,市价单这个为0
            "avg_price": avg_price,             # 平均成交价格（一个订单会有多个交易记录，有可能发生不同时间的交易价格不一样，概率非常小，可以忽略不计）
            "orig_qty": Decimal(order.get("origQty", "0")), # 下单数量 （下单时想要成交的数量）
            "executed_qty": executed_qty,           # 实际成交的数量（和下单数量应该是一致的，但是因为订单是由多个交易记录组成的，所以有可能有未成交的数量，概率非常小，可以忽略不计）
            "total_amount": total_amount,       # 成交总金额（报价币数量，例如 USDT）
            "fee": total_fee,  #总手续费（是以手续费种记录的，比如BNB，要想计算成本需要进行USDT的换算的）
            "fee_coin": fee_coin,    #手续费的币种
            "transact_time": transact_time, # 成交时间
            "order_price" : order_price,  # 创建订单时交易币的价格
            "fills": fills  # 保留原始成交明细
        }

    @staticmethod
    def get_history_order_info(order_id,symbol):

        client = ClientUtils.create_client()

        # 特别注意get_orders是获取所有挂单的信息，get_order是获取单个挂单信息
        order = client.get_order(symbol=symbol, orderId=order_id)
        # order = client.get_orders(symbol=symbol, orderId=order_id)
        trades = client.my_trades(symbol, orderId=order_id)

        # 解析返回的结果
        history_order = SpotOrderUtils.parse_history_order(order,trades,client)

        return history_order


    @staticmethod
    def parse_history_order(order: dict, trades: list,client) -> dict:
        """
        把 get_order 和 get_my_trades 的结果整合成一个字典
        :param order: client.get_order() 返回的字典
        :param trades: client.get_my_trades() 返回的列表
        :return: {orderId: {...}}
        """
        order_id = order.get("orderId")
        symbol = order.get("symbol")
        side = order.get("side")
        order_type = order.get("type")
        status = order.get("status")

        order_qty = Decimal(order.get("origQty", "0")) # 下单数量
        order_price = Decimal(order.get("price", "0")) # 限价单下单时设置的价格
        executed_qty = Decimal(order.get("executedQty", "0")) # 成交数量
        cummulative_quote_qty = Decimal(order.get("cummulativeQuoteQty", "0")) # 成交总金额

        timeInForce =  order.get("timeInForce") # 时区
        order_create_time = order.get("time") # 订单被创建的时刻 时间戳形式的 挂单时间
        order_finalized_time = order.get("updateTime") # 订单最终被成交（或取消）的时刻

        # 遍历与该订单关联的成交明细
        total_fee = Decimal("0")
        total_quote = Decimal("0")
        total_qty = Decimal("0")

        order_fee_coin = None
        result_trades = []
        for trade in trades:
            if trade.get("orderId") != order_id:
                continue

            if order_fee_coin is None:
                order_fee_coin = trade.get("commissionAsset", "BNB")


            trade_price = Decimal(trade.get("price", "0"))
            trade_qty = Decimal(trade.get("qty", "0"))

            trade_quote = GeneralUtils.decimal_round((trade_price * trade_qty), spot_globals.price_precision,
                                                     decimal.ROUND_DOWN)
            # 加权计算成交额与成交量
            total_quote += trade_quote
            total_qty += trade_qty

            # 累计手续费
            fee = Decimal(trade.get("commission", "0"))
            total_fee += fee

            result_trades.append({
                "trade_id": trade.get("id"),
                "price": Decimal(trade.get("price", "0")),
                "qty": Decimal(trade.get("qty", "0")),
                "quote_qty": Decimal(trade.get("quoteQty", "0")),
                "commission": Decimal(trade.get("commission", "0")),
                "commission_asset": trade.get("commissionAsset"),
                "is_buyer": trade.get("isBuyer"),
                "is_maker": trade.get("isMaker"),
                "time": trade.get("time")  # 时间戳保持 int/string，不转 Decimal
            })

        if total_qty > 0:
            avg_price = GeneralUtils.decimal_round((total_quote / total_qty),spot_globals.price_precision,decimal.ROUND_DOWN)
        else:
            avg_price = Decimal("0")

        if order_fee_coin is None:
            order_fee_coin = "BNB"

        # 计算手续费折算 USDT
        if order_fee_coin == "BNB":
            order_fee_rate = Decimal("0.00075")
            # fee_value_usdt = Decimal(cummulative_quote_qty * order_fee_rate).quantize(Decimal(str(spot_globals.tick_size)), rounding=ROUND_DOWN)
            fee_value_usdt = Decimal(cummulative_quote_qty) * Decimal(order_fee_rate)
            fee_symbol = order_fee_coin + "USDT"
            # 订单完成最接近的手续费币的价格
            order_fee_coin_price = ClientUtils.update_market_price(fee_symbol)
        elif order_fee_coin == "USDT":
            fee_value_usdt = total_fee
            order_fee_rate = Decimal("0.001")
            order_fee_coin_price = Decimal("1")  # USDT本身就是1
        else:
            order_fee_rate = Decimal("0.001")
            fee_value_usdt = Decimal(cummulative_quote_qty) * Decimal(order_fee_rate)
            fee_symbol = order_fee_coin + "USDT"
            order_fee_coin_price = ClientUtils.update_market_price(fee_symbol)

        # 订单总体信息
        result = {
            "order_id": order_id,
            "client_order_id": order.get("clientOrderId"),
            "symbol": symbol,
            "side": side,
            "order_type": order_type,
            "status": status,
            "price": order_price,  # 下单价格
            "orig_qty": order_qty,  # 下单数量
            "executed_qty": executed_qty,  # 成交数量
            "avg_price": avg_price, # 成交后的平均价格，也就是成交价格
            "cummulative_quote_qty": cummulative_quote_qty,  # 成交总金额
            "create_time": order_create_time,
            "order_finalized_time": order_finalized_time,
            "order_fee_coin": order_fee_coin,
            "order_fee_total": total_fee,
            "order_fee_coin_price": order_fee_coin_price,
            "order_fee_value_usdt":fee_value_usdt,
            "order_fee_rate":order_fee_rate,
            "trades": result_trades,
            "is_counted":False
        }

        return result


    @staticmethod
    def cancel_order(order_id, max_retries=3, delay=1):
        """撤销指定订单"""
        for attempt in range(1, max_retries + 1):
            try:
                client = ClientUtils.create_client()
                result = client.cancel_order(
                    symbol=spot_globals.symbol,
                    orderId=order_id
                )

                if result.get("status") == "CANCELED":
                    if order_id in spot_globals.active_orders:
                        spot_globals.active_orders.pop(order_id)
                    logger.info(f"订单 {order_id} 撤销成功 ✅")
                    return True
                else:
                    logger.info(f"订单 {order_id} 撤销失败，状态: {result.get('status')} (第 {attempt} 次)")

            except Exception as e:
                # 检查是否是订单已不存在的错误
                code = getattr(e, 'code', None)  # 普通 Exception 没有 code
                error_code = getattr(e, 'error_code', None)  # Binance 异常才有
                if error_code == -2011 or code == -2011:
                    logger.info(f"订单 {order_id} 已不存在或已成交，视为撤销成功 ✅")
                    spot_globals.active_orders.pop(order_id, None)
                    return True
                else:
                    logger.info(f"取消订单 {order_id} 出错: {e}")
                    # raise

            # 如果还没到最后一次，就等待后再重试
            if attempt < max_retries:
                time.sleep(delay)

        logger.info(f"订单 {order_id} 撤销最终失败 ❌，尝试了 {max_retries} 次")
        return False




