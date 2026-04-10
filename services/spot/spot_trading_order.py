import decimal
import time
from decimal import Decimal

from repositories.account_asset_dao import AccountAssetDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from repositories.trade_records_spot_dao import TradeRecordsSpotDAO
from services.bnb_management import BNBManagement
from services.spot.spot_order_utils import SpotOrderUtils

from utils.async_request_utils import AsyncSafeRequest

from utils.enums import SIDE_SELL, SIDE_BUY
from utils.logger import logger
from utils.client_utils import ClientUtils
from utils.general_utils import GeneralUtils

from config import spot_globals



class TradingOrder:
    def __init__(self):

        self.trade_records_spot_dao = TradeRecordsSpotDAO()
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.account_asset_dao = AccountAssetDAO()
        self.bnb_management = BNBManagement()

    async def initial_setup(self):

        # # 获取当前价格和网格
        self.current_price = await AsyncSafeRequest.wait_for_response(
            ClientUtils.update_market_price,
            spot_globals.symbol
        )

        # 分割高低网格
        high_grid_prices = [p for p in spot_globals.grid_prices if p > self.current_price]
        low_grid_prices = [p for p in spot_globals.grid_prices if p < self.current_price]

        # 确定网格最低价
        if low_grid_prices:
            lowest_grid_price = min(low_grid_prices)
        else:
            # 如果没有低价网格，使用当前价格作为参考
            lowest_grid_price = self.current_price

        # 根据前面设置的每个价格点投入的金额来计算每个价格点最少购买的数量
        qty_per_grid = GeneralUtils.decimal_round((spot_globals.each_buy_amount/ lowest_grid_price),
                                                    spot_globals.quantity_precision,
                                                    decimal.ROUND_DOWN)

        logger.info(f"🔢 固定交易金额 = "
                    f"最低网格数量({qty_per_grid}) * 最低网格价格({lowest_grid_price}) = {spot_globals.each_buy_amount}")


        # === 情况1：INV_TRADECOIN（交易币种）为 0，仅用 INV_BASECOIN（基础币种）交易 ===
        if spot_globals.trade_coin_investment == Decimal("0"):
            logger.info(
                f"\n=== 交易币种（{spot_globals.trade_coin}）初始投资数量为 0，"
                f"使用 {spot_globals.base_coin} 购买 {spot_globals.trade_coin} 再进行挂单 ===")

            await self.base_currency_limit_order(low_grid_prices, high_grid_prices)

        # === 情况2：trade_coin（交易币种）> 0，混合使用资金，不用先开始购买 ===
        else:
            logger.info(f"\n=== 混合资金模式（{spot_globals.trade_coin} 持仓 > 0）===")
            await self.mixed_currency_limit_orders(low_grid_prices,high_grid_prices)

        return spot_globals.active_orders

    async def base_currency_limit_order(self,low_grid_prices,high_grid_prices):

        # 1. 计算卖出网格所需的交易币种数量
        sell_grid_count = len(high_grid_prices)

        # 初始化一个空列表，用于存放每个网格对应的买入币数量
        required_trade_coins = []

        # 遍历所有网格价格
        for grid_price in high_grid_prices:
            # 计算该网格的目标买入币数量（金额 ÷ 价格）
            coins_to_buy = spot_globals.each_buy_amount / grid_price

            # 按交易所精度要求向下取整
            rounded_coins_to_buy = GeneralUtils.decimal_round(
                coins_to_buy,
                spot_globals.quantity_precision,
                decimal.ROUND_DOWN
            )

            # 将结果添加到列表中
            required_trade_coins.append(rounded_coins_to_buy)

        # 各网格所需交易币数量总和
        require_trade_coin = round(sum(required_trade_coins), spot_globals.quantity_precision)

        if (require_trade_coin != Decimal("0")):
            # 创建市价订单，以当前价格购买高价网络所需交易币的数量
            market_buy_record = await AsyncSafeRequest.wait_for_response(
                SpotOrderUtils.create_market_buy,
                require_trade_coin)  # 补充返回订单获取实际下单价格和金额

            marker_order_id = market_buy_record['order_id']
            # 获取已完成的市价订单历史
            market_order_history = await AsyncSafeRequest.wait_for_response(
                SpotOrderUtils.get_history_order_info,
                marker_order_id,
                spot_globals.symbol)


            spot_globals.total_fees += market_buy_record["fee"]
            spot_globals.fee_balance -= market_order_history["order_fee_total"]
            spot_globals.total_used_fee_value_usdt += market_order_history["order_fee_value_usdt"]

            # 实际下单成交总金额
            cummulativeQuoteQty = Decimal(market_buy_record['total_amount'])
            # 实际购买数量
            executedQty = Decimal(market_buy_record['executed_qty'])

            # 交易前剩余基础币投资额
            pending_base_coin_investment = spot_globals.base_coin_investment
            # 交易前剩余交易币投资额
            pending_trade_coin_investment = spot_globals.trade_coin_investment

            # 市价购入，可用交易资产增加
            spot_globals.trade_coin_investment += executedQty
            # 减去市价下单使用金额
            spot_globals.base_coin_investment -= cummulativeQuoteQty
            # 市价购入，可用交易资产增加
            spot_globals.base_coin_balance -= cummulativeQuoteQty
            spot_globals.trade_coin_balance += executedQty

            order_fee_coin = market_order_history.get("order_fee_coin", "BNB")
            order_fee_total = market_order_history.get("order_fee_total", Decimal(0))
            order_fee_coin_price = market_order_history.get("order_fee_coin_price", Decimal(0))
            order_fee_value_usdt = market_order_history.get("order_fee_value_usdt", Decimal(0))
            order_fee_rate = market_order_history.get("order_fee_rate", Decimal(0))
            cummulative_quote_qty_bak = market_order_history.get("cummulative_quote_qty", Decimal(0))

            self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                trade_coin_investment=spot_globals.trade_coin_investment,
                                                base_coin_investment= spot_globals.base_coin_investment,
                                                base_coin_balance=spot_globals.base_coin_balance,
                                                trade_coin_balance=spot_globals.trade_coin_balance,
                                                total_used_fee=spot_globals.total_fees,
                                                total_used_fee_value_usdt=spot_globals.total_used_fee_value_usdt,
                                                fee_balance=spot_globals.fee_balance
                                                )

            logger.info(f"🔄 用 {cummulativeQuoteQty:.8f} "
                        f"{spot_globals.base_coin} 市价买入了 {executedQty} {spot_globals.trade_coin}")

            self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                            order_id=market_buy_record['order_id'],
                                            client_order_id=market_buy_record['client_order_id'],
                                            symbol=spot_globals.symbol,
                                            side=SIDE_BUY,
                                            order_type=market_buy_record['type'],
                                            status=market_buy_record['status'],
                                            executed_qty=executedQty,
                                            avg_price = market_buy_record['avg_price'],
                                            cummulative_quote_qty=cummulativeQuoteQty,  # 这个是实际消耗金额
                                            pending_base_coin_investment=pending_base_coin_investment,
                                            pending_trade_coin_investment=pending_trade_coin_investment,
                                            now_base_coin_investment = spot_globals.base_coin_investment,
                                            now_trade_coin_investment = spot_globals.trade_coin_investment,
                                            grid_status='FILLED',
                                            fee=order_fee_total,
                                            fee_coin=order_fee_coin,
                                            fee_rate=order_fee_rate,
                                            fee_value_usdt=order_fee_value_usdt,
                                            fee_coin_price=order_fee_coin_price,
                                            )

            # 3. 挂卖出网格（限价卖单）
            logger.info(f"\n=== 挂出 {sell_grid_count} 个卖出网格 ===")
            for i, price in enumerate(high_grid_prices):

                # 根据固定金额计算每个价格点需要购买的数量，并向下取整
                qty = GeneralUtils.decimal_round((spot_globals.each_buy_amount/ price),
                                                 spot_globals.quantity_precision,
                                                 decimal.ROUND_DOWN)

                # 创建限价单
                limit_sell_order_info = await AsyncSafeRequest.wait_for_response(
                    SpotOrderUtils.place_limit_order,
                    price,
                    SIDE_SELL,
                    qty
                )

                # 记录活跃订单
                limit_sell_order_id = limit_sell_order_info['order_id']
                spot_globals.active_orders[limit_sell_order_id] = {
                    'order_id': limit_sell_order_id,
                    'price': price,
                    'qty': qty,
                    'type': SIDE_SELL,
                    'order_time': time.time(),
                    'grid_level': GeneralUtils.map_grid_level(price),
                }
                # 为挂单前的交易币数量
                pending_trade_coin_investment = spot_globals.trade_coin_investment
                # 挂单后的交易币数量
                spot_globals.trade_coin_investment -= qty  # 扣除挂单后的数量

                logger.info(f"✅ 挂卖单 {price} {spot_globals.base_coin}/{spot_globals.trade_coin}，数量: {qty:.8f}")

                self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                    trade_coin_investment=spot_globals.trade_coin_investment)

                self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                order_id=limit_sell_order_id,
                                                client_order_id=limit_sell_order_info['client_order_id'],
                                                symbol=spot_globals.symbol,
                                                side=SIDE_SELL,
                                                order_type=limit_sell_order_info['type'],
                                                status=limit_sell_order_info['status'],
                                                original_qty=qty,
                                                original_price=price,     # 这个是挂单价格
                                                pending_base_coin_investment=spot_globals.base_coin_investment,
                                                pending_trade_coin_investment=pending_trade_coin_investment,
                                                now_trade_coin_investment=spot_globals.trade_coin_investment,
                                                grid_status='ACTIVE'
                                                )

        logger.info(f"✅ 卖出网格挂单完成，剩余{spot_globals.trade_coin}持仓: {spot_globals.trade_coin_investment:.8f}")

        # 4. 用剩余基础币种挂买入网格（限价买单）
        logger.info(f"\n=== 挂出 {len(low_grid_prices)} 个买入网格 ===")

        for i, price in enumerate(low_grid_prices):

            # 判断每个买单需要的基础币种金额
            if spot_globals.base_coin_investment >= spot_globals.each_buy_amount:

                # 根据固定金额计算数量并向下取整
                qty = GeneralUtils.decimal_round((spot_globals.each_buy_amount/ price),spot_globals.quantity_precision,decimal.ROUND_DOWN)

                limit_buy_order_info = await AsyncSafeRequest.wait_for_response(
                    SpotOrderUtils.place_limit_order,
                    price,
                    SIDE_BUY,
                    qty
                )

                # 记录活跃订单
                limit_buy_order_id = limit_buy_order_info['order_id']
                spot_globals.active_orders[limit_buy_order_id] = {
                    'order_id': limit_buy_order_id,
                    'price': price,
                    'qty': qty,
                    'type': SIDE_BUY,
                    'order_time': time.time(),
                    'grid_level': GeneralUtils.map_grid_level(price),
                }

                pending_base_coin_investment = spot_globals.base_coin_investment
                spot_globals.base_coin_investment -= spot_globals.each_buy_amount

                self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                    base_coin_investment=spot_globals.base_coin_investment)

                self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                order_id=limit_buy_order_id,
                                                client_order_id=limit_buy_order_info['client_order_id'],
                                                symbol=spot_globals.symbol,
                                                side=SIDE_BUY,
                                                order_type=limit_buy_order_info['type'],
                                                status=limit_buy_order_info['status'],
                                                original_qty=qty,
                                                original_price=price,  # 这个是挂单价格
                                                pending_base_coin_investment=pending_base_coin_investment,
                                                pending_trade_coin_investment=spot_globals.trade_coin_investment,
                                                now_base_coin_investment=spot_globals.base_coin_investment,
                                                grid_status='ACTIVE'
                                                )

                logger.info(
                    f"✅ 挂买单 {price} {spot_globals.base_coin}/{spot_globals.trade_coin}，"
                    f"数量: {qty:.8f}，剩余 {spot_globals.base_coin}: {spot_globals.base_coin_investment:.8f}")
            else:
                logger.info(f"❌ 剩余 {spot_globals.base_coin} 不足，无法挂买单 {price}")

        return spot_globals.active_orders


    async def mixed_currency_limit_orders(self,low_grid_prices,high_grid_prices):

        # 记录已经挂单的价格点索引
        placed_sell_indices = set()

        # 1. 挂卖出网格（优先使用现有交易币种持仓）
        # 计算各网格所需的交易币种数量
        # required_trade_coins = {i: GeneralUtils.decimal_round((spot_globals.each_buy_amount/ p),spot_globals.step_size,decimal.ROUND_DOWN) for i, p in
        #                         enumerate(high_grid_prices)}
        # 初始化一个空字典，用于存储每个网格的买入币数量
        required_trade_coins = {}

        # 遍历所有网格价格及其索引
        for grid_index, grid_price in enumerate(high_grid_prices):
            # 计算该网格的目标买入币数量（金额 ÷ 价格）
            coins_to_buy = spot_globals.each_buy_amount / grid_price

            # 根据交易精度进行向下取整
            rounded_coins_to_buy = GeneralUtils.decimal_round(
                coins_to_buy,
                spot_globals.quantity_precision,
                decimal.ROUND_DOWN
            )

            # 将结果保存到字典中，以网格索引为键
            required_trade_coins[grid_index] = rounded_coins_to_buy

        # 按价格从低到高排序（卖出网格价格是从低到高排列）
        for i, price in enumerate(high_grid_prices):
            qty = required_trade_coins[i]
            if spot_globals.trade_coin_investment >= qty:

                limit_sell_order_info = await AsyncSafeRequest.wait_for_response(
                    SpotOrderUtils.place_limit_order,
                    price,
                    SIDE_SELL,
                    qty
                )

                # 记录活跃订单
                limit_sell_order_id = limit_sell_order_info['order_id']
                spot_globals.active_orders[limit_sell_order_id] = {
                    'order_id': limit_sell_order_id,
                    'price': price,
                    'qty': qty,
                    'type': SIDE_SELL,
                    'order_time': time.time(),
                    'grid_level': GeneralUtils.map_grid_level(price),

                }
                pending_trade_coin_investment = spot_globals.trade_coin_investment
                spot_globals.trade_coin_investment -= qty  # 扣除挂单量

                self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                    trade_coin_investment=spot_globals.trade_coin_investment)

                self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                order_id=limit_sell_order_id,
                                                client_order_id=limit_sell_order_info['client_order_id'],
                                                symbol=spot_globals.symbol,
                                                side=SIDE_SELL,
                                                order_type=limit_sell_order_info['type'],
                                                status=limit_sell_order_info['status'],
                                                original_qty=qty,
                                                original_price=price,  # 这个是挂单价格
                                                pending_base_coin_investment=spot_globals.base_coin_investment,
                                                pending_trade_coin_investment=pending_trade_coin_investment,
                                                now_trade_coin_investment=spot_globals.trade_coin_investment,
                                                grid_status='ACTIVE'
                                                )

                placed_sell_indices.add(i)  # 记录已挂单的索引
                logger.info(f"✅ 用现有持仓挂卖单 {price}"
                            f" {spot_globals.base_coin}/{spot_globals.trade_coin}，数量: {qty:.8f}")
            else:
                pass

        logger.info(f"✅ 用现有 {spot_globals.trade_coin} 持仓挂 {len(placed_sell_indices)} 个卖出网格")

        # 2. 购买剩余交易币种所需的基础币种
        remaining_sell_lots = [i for i in range(len(high_grid_prices)) if i not in placed_sell_indices]

        if remaining_sell_lots:
            # 计算还需要多少交易币
            # required_trade_coin_total = sum(
            #     required_trade_coins[i] for i in remaining_sell_lots) - spot_globals.trade_coin_balance

            # 初始化总需求数量
            total_required_coins = Decimal('0')

            # 遍历所有未卖出的网格编号
            for grid_index in remaining_sell_lots:
                # 获取该网格需要的币数量
                coins_needed_for_grid = required_trade_coins[grid_index]

                # 累加到总需求
                total_required_coins += coins_needed_for_grid

            # 减去当前账户中已有的币数量
            required_trade_coin_total = GeneralUtils.decimal_round(
                                        total_required_coins - spot_globals.trade_coin_investment,
                                        spot_globals.quantity_precision,
                                        decimal.ROUND_DOWN
                                        )
            # 根据最小成交额计算需要的数量
            min_qty_by_notional = spot_globals.min_notional / self.current_price
            # 取数量和最小数量的最大值(有可能出现小于最小能购买的数量)
            required_trade_coin_total = GeneralUtils.decimal_round(max(required_trade_coin_total, min_qty_by_notional),
                                                                   spot_globals.quantity_precision,
                                                                   decimal.ROUND_UP)

            # 计算需要多少基础币来购买交易币
            required_base_coin = required_trade_coin_total * self.current_price
            logger.info(f"需要购买:{required_trade_coin_total} 个{spot_globals.trade_coin},"
                        f"至少要有{required_base_coin}个{spot_globals.base_coin}")

            if spot_globals.base_coin_investment >= required_base_coin:
                # 买入交易币种(市价买入)，，   client, require_coin,fee_rate
                market_buy_record = await AsyncSafeRequest.wait_for_response(
                    SpotOrderUtils.create_market_buy,
                    required_trade_coin_total
                )  # 购买所需数量

                marker_order_id = market_buy_record['order_id']

                # 获取已完成的市价订单历史
                market_order_history = await AsyncSafeRequest.wait_for_response(
                    SpotOrderUtils.get_history_order_info,
                    marker_order_id,
                    spot_globals.symbol
                )

                # 总支付的手续费，单位一般是BNB
                spot_globals.total_fees += market_buy_record["fee"]
                spot_globals.fee_balance -= market_order_history["order_fee_total"]
                spot_globals.total_used_fee_value_usdt += market_order_history["order_fee_value_usdt"]

                # 实际购买数量
                executed_qty = Decimal(market_buy_record['executed_qty'])
                # 实际下单成交总金额
                cummulativeQuoteQty = Decimal(market_buy_record['total_amount'])

                if executed_qty > 0:
                    pending_base_coin_investment = spot_globals.base_coin_investment
                    pending_trade_coin_investment = spot_globals.trade_coin_investment

                    spot_globals.trade_coin_investment += executed_qty
                    spot_globals.base_coin_investment -= cummulativeQuoteQty

                    spot_globals.trade_coin_balance += executed_qty
                    spot_globals.base_coin_balance -= cummulativeQuoteQty

                    logger.info(
                        f"🔄 市价购买 {executed_qty} {spot_globals.trade_coin}，"
                        f"剩余 {spot_globals.base_coin}: {spot_globals.base_coin_investment:.8f}")

                    order_fee_coin = market_order_history.get("order_fee_coin", "BNB")
                    order_fee_total = market_order_history.get("order_fee_total", Decimal(0))
                    order_fee_coin_price = market_order_history.get("order_fee_coin_price", Decimal(0))
                    order_fee_value_usdt = market_order_history.get("order_fee_value_usdt", Decimal(0))
                    order_fee_rate = market_order_history.get("order_fee_rate", Decimal(0))
                    cummulative_quote_qty_bak = market_order_history.get("cummulative_quote_qty", Decimal(0))

                    self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                        trade_coin_investment=spot_globals.trade_coin_investment,
                                                        base_coin_investment=spot_globals.base_coin_investment,
                                                        base_coin_balance=spot_globals.base_coin_balance,
                                                        trade_coin_balance=spot_globals.trade_coin_balance,
                                                        total_used_fee = spot_globals.total_fees,
                                                        total_used_fee_value_usdt = spot_globals.total_used_fee_value_usdt,
                                                        fee_balance = spot_globals.fee_balance
                                                        )

                    self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                    order_id=market_buy_record['order_id'],
                                                    client_order_id=market_buy_record['client_order_id'],
                                                    symbol=spot_globals.symbol,
                                                    side=SIDE_BUY,
                                                    order_type=market_buy_record['type'],
                                                    status=market_buy_record['status'],
                                                    executed_qty=executed_qty,
                                                    avg_price=market_buy_record['avg_price'],
                                                    cummulative_quote_qty=cummulativeQuoteQty,  # 这个是挂单价格
                                                    pending_base_coin_investment=pending_base_coin_investment,
                                                    pending_trade_coin_investment=pending_trade_coin_investment,
                                                    now_base_coin_investment=spot_globals.base_coin_investment,
                                                    now_trade_coin_investment=spot_globals.trade_coin_investment,
                                                    grid_status='FILLED',
                                                    fee=order_fee_total,
                                                    fee_coin=order_fee_coin,
                                                    fee_rate=order_fee_rate,
                                                    fee_value_usdt=order_fee_value_usdt,
                                                    fee_coin_price=order_fee_coin_price,
                                                    )

                    # 挂剩余的卖出网格
                    for i in remaining_sell_lots:
                        price = high_grid_prices[i]
                        qty = required_trade_coins[i]
                        if spot_globals.trade_coin_investment >= qty:

                            limit_sell_order_info= await AsyncSafeRequest.wait_for_response(
                                SpotOrderUtils.place_limit_order,
                                price,
                                SIDE_SELL,
                                qty
                            )

                            # 记录活跃订单
                            limit_sell_order_id = limit_sell_order_info['order_id']
                            spot_globals.active_orders[limit_sell_order_id] = {
                                'order_id': limit_sell_order_id,
                                'price': price,
                                'qty': qty,
                                'type': SIDE_SELL,
                                'order_time': time.time(),
                                'grid_level': GeneralUtils.map_grid_level(price),

                            }

                            pending_trade_coin_investment = spot_globals.trade_coin_investment
                            spot_globals.trade_coin_investment -= qty

                            self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                                trade_coin_investment=spot_globals.trade_coin_investment
                                                                )

                            self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                            order_id=limit_sell_order_id,
                                                            client_order_id=limit_sell_order_info['client_order_id'],
                                                            symbol=spot_globals.symbol,
                                                            side=SIDE_SELL,
                                                            order_type=limit_sell_order_info['type'],
                                                            status=limit_sell_order_info['status'],
                                                            original_qty=qty,
                                                            original_price=price,  # 这个是挂单价格
                                                            pending_base_coin_investment=spot_globals.base_coin_investment,
                                                            pending_trade_coin_investment=pending_trade_coin_investment,
                                                            now_trade_coin_investment = spot_globals.trade_coin_investment,
                                                            grid_status='ACTIVE'
                                                            )

                            placed_sell_indices.add(i)
                            logger.info(f"✅ 挂卖单 {price} {spot_globals.base_coin}/{spot_globals.trade_coin}，数量: {qty:.8f}")

            else:
                logger.info(f"❌ {spot_globals.base_coin} 不足，无法购买剩余交易币种")
                return False

        # 3. 挂买入网格（用基础币种资金）
        logger.info(f"\n=== 挂出 {len(low_grid_prices)} 个买入网格 ===")
        for i, price in enumerate(low_grid_prices):

            if spot_globals.base_coin_investment >= spot_globals.each_buy_amount:

                qty = GeneralUtils.decimal_round((spot_globals.each_buy_amount/ price),
                                                 spot_globals.quantity_precision,
                                                 decimal.ROUND_DOWN)
                limit_buy_order_info= SpotOrderUtils.place_limit_order(price, SIDE_BUY, qty)
                # 记录活跃订单
                limit_buy_order_id = limit_buy_order_info['order_id']
                spot_globals.active_orders[limit_buy_order_id] = {
                    'order_id': limit_buy_order_id,
                    'price': price,
                    'qty': qty,
                    'type': SIDE_BUY,
                    'order_time': time.time(),
                    'grid_level': GeneralUtils.map_grid_level(price),

                }

                pending_base_coin_investment = spot_globals.base_coin_investment
                spot_globals.base_coin_investment -= spot_globals.each_buy_amount

                self.account_asset_dao.update_by_id(spot_globals.current_strategy_uid,
                                                    base_coin_investment=spot_globals.base_coin_investment)

                self.trade_records_spot_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                                order_id=limit_buy_order_id,
                                                client_order_id=limit_buy_order_info['client_order_id'],
                                                symbol=spot_globals.symbol,
                                                side=SIDE_BUY,
                                                order_type=limit_buy_order_info['type'],
                                                status=limit_buy_order_info['status'],
                                                original_qty=qty,
                                                original_price=price,  # 这个是挂单价格
                                                pending_base_coin_investment= pending_base_coin_investment,
                                                pending_trade_coin_investment=spot_globals.trade_coin_investment,
                                                now_base_coin_investment =spot_globals.base_coin_investment,
                                                grid_status='ACTIVE'
                                                )


                logger.info(
                    f"✅ 挂买单 {price} {spot_globals.base_coin}/{spot_globals.trade_coin}，"
                    f"数量: {qty:.8f}，剩余 {spot_globals.base_coin}: {spot_globals.base_coin_investment:.8f}")
            else:
                logger.info(f"❌ {spot_globals.base_coin} 不足，无法挂买单 {price}")


        return spot_globals.active_orders