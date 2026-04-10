import decimal
from decimal import Decimal
from config import futures_globals
from repositories.account_asset_dao import AccountAssetDAO
from repositories.futures_positions_dao import FuturesPositionsDAO
from repositories.futures_positions_history_dao import FuturesPositionsHistoryDAO
from repositories.grid_prices_dao import GridPricesDAO
from repositories.trade_records_futures_dao import TradeRecordsFuturesDAO
from utils.general_utils import GeneralUtils
from utils.enums import *

class FuturesSqlHandler:

    def __init__(self):
        self.account_asset_dao = AccountAssetDAO()
        self.trade_records_futures_dao = TradeRecordsFuturesDAO()
        self.futures_positions_dao = FuturesPositionsDAO()
        self.grid_prices_dao = GridPricesDAO()
        self.futures_positions_history_dao = FuturesPositionsHistoryDAO()

    def grid_price_move_index(self,position_id,new_prices,position_side):
        prices_objs = self.grid_prices_dao.get_prices_by_strategy_position(
            futures_globals.current_strategy_uid,
            position_id,
        )
        old_prices_set = set(obj.price for obj in prices_objs)
        new_prices_set = set(Decimal(p) for p in new_prices)

        # 新增价格
        to_add = new_prices_set - old_prices_set
        # 过期价格
        to_disable = old_prices_set - new_prices_set
        # 保留价格
        to_keep = old_prices_set & new_prices_set

        # prices_objs 是 ORM 对象列表
        min_price = min(obj.price for obj in prices_objs)
        max_price = max(obj.price for obj in prices_objs)

        max_index = max(obj.grid_price_index for obj in prices_objs)
        min_index = min(obj.grid_price_index for obj in prices_objs)

        for index, price in enumerate(sorted(to_add)):
            if max_price is not None and price > max_price:
                self.grid_prices_dao.add(
                    strategy_uid=futures_globals.current_strategy_uid,
                    position_uid=position_id,
                    position_mode=futures_globals.position_mode,
                    position_side=position_side,
                    grid_price_index= max_index + index + 1,
                    price=price,
                    qty=futures_globals.each_trade_quantity,# TODO 这里应该是去调用计算数量的策略
                    active_status="Active",
                    boundary_type="UPPER",
                )

            elif min_price is not None and price < min_price:
                self.grid_prices_dao.add(
                    strategy_uid=futures_globals.current_strategy_uid,
                    position_uid=position_id,
                    position_mode=futures_globals.position_mode,
                    position_side=position_side,
                    grid_price_index=min_index - index - 1,
                    price=price,
                    active_status="Active",
                    boundary_type="LOWER",
                )
            else:
                # 介于原有价格之间，可以按策略处理（比如忽略或插入中间）
                pass

        for index, price in enumerate(sorted(to_disable)):
            self.grid_prices_dao.update_by_strategy_position_price(
                strategy_uid=futures_globals.current_strategy_uid,
                position_uid=position_id,
                price=price,
                active_status="Inactive",
                order_status="CANCELLED"
            )


    def grid_price_map_order(self,position_id,limit_order_history):

        limit_order_price = limit_order_history.get("original_price")
        order_id = limit_order_history.get("order_id")
        order_qty = limit_order_history.get("original_qty")
        status = limit_order_history.get("status")
        side = limit_order_history.get("side")

        self.grid_prices_dao.update_by_strategy_position_price(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=position_id,
            price=limit_order_price,
            order_id=order_id,
            # qty=order_qty,
            order_qty=order_qty,
            order_status= status,
            order_side=side
        )
    def grid_price_filled_order(self,filled_order_info):
        limit_order_price = filled_order_info.get("original_price")
        order_id = filled_order_info.get("order_id")
        order_qty = filled_order_info.get("original_qty")
        status = filled_order_info.get("status")
        side = filled_order_info.get("side")

        self.grid_prices_dao.update_by_strategy_position_price(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.long_position_id,
            price=limit_order_price,
            order_id=order_id,
            order_qty=order_qty,
            order_status=status,
            order_side=side
        )

    def long_market_order_sql_handle(self, position_info,market_order_history):

        # 仓位信息
        long_position_info = position_info.get("LONG")
        adl = long_position_info.get("adl")  # 自动减仓等级 (0–4) 可检测是否有强平风险被动触发
        ask_notional = long_position_info.get("askNotional")  # 卖单挂单占用仓位额度
        bid_notional = long_position_info.get("bidNotional")  # 买单挂单占用仓位额度
        break_even_price = long_position_info.get("breakEvenPrice")  # 盈亏平衡价
        entry_price = long_position_info.get("entryPrice")  # 开仓均价
        position_margin = long_position_info.get("initialMargin")  # 仓位保证金
        isolated_margin = long_position_info.get("isolatedMargin")  # 逐仓保证金金额（如果有）
        isolated_wallet = long_position_info.get("isolatedWallet")  # 逐仓钱包余额
        liquidation_price = long_position_info.get("liquidationPrice")  # 强平价格
        maint_margin = long_position_info.get("maintMargin") # 维持保证金
        margin_asset = long_position_info.get("marginAsset")  # 使用的保证金币种 支持 USDT 以外币本位的扩展
        mark_price = long_position_info.get("markPrice")  # 标记价格
        notional_value = long_position_info.get("notional")  # 仓位名义价值
        open_order_initial_margin = long_position_info.get("openOrderInitialMargin")  # 挂单锁定保证金 可知为什么保证金突然减少
        position_amt = long_position_info.get("positionAmt") # 仓位持有数量
        position_side = long_position_info.get("positionSide")  # 仓位方向
        symbol = long_position_info.get("symbol")  # 仓位方向
        unrealized_pnl = long_position_info.get("unRealizedProfit") # 未实现盈亏

        # 订单信息
        order_id = market_order_history.get("order_id")
        client_order_id = market_order_history.get('client_order_id')
        order_symbol = market_order_history.get('symbol')
        status = market_order_history.get('status')
        side = market_order_history.get('side')
        order_type = market_order_history.get('order_type')
        original_price = market_order_history.get('original_price') # 挂单价格（市价单为0）
        avg_price = market_order_history.get('avg_price') # 实际成交价格
        original_qty = market_order_history.get('original_qty') # 挂单数量
        executed_qty = market_order_history.get('executed_qty') # 实际成交数量
        cummulative_quote_qty = market_order_history.get('cummulative_quote_qty') # 实际成交的金额 （未扣除手续费）

        order_fee_rate = market_order_history["order_fee_rate"]
        order_fee_coin = market_order_history.get("order_fee_coin") # 手续费支付币种
        order_fee_total = market_order_history.get("order_fee_total") # 订单支付的手续费数量
        order_fee_value_usdt = market_order_history.get("order_fee_value_usdt") # 以usdt计算的手续费价值
        order_fee_coin_price = market_order_history["order_fee_coin_price"]

        net_quote_qty = cummulative_quote_qty + order_fee_value_usdt # 实际花费金额(已计算手续费)
        used_margin = Decimal(avg_price * executed_qty / Decimal(futures_globals.leverage)) # 使用的保证金
        released_margin = Decimal(entry_price * executed_qty / Decimal(futures_globals.leverage))   # 释放的保证金

        profit = market_order_history.get("total_realized_pnl")  # 已实现利润

        order_role = market_order_history.get("order_role") # 订单角色
        role_action_side = market_order_history.get("role_action_side") # 角色交易方向

        futures_globals.total_fees += order_fee_total
        futures_globals.fee_balance -= order_fee_total
        futures_globals.total_used_fee_value_usdt += order_fee_value_usdt

        futures_globals.base_coin_investment -= used_margin
        futures_globals.base_coin_investment -= order_fee_value_usdt
        futures_globals.trade_coin_investment += executed_qty
        futures_globals.base_coin_balance -= used_margin
        futures_globals.base_coin_balance -= order_fee_value_usdt
        futures_globals.trade_coin_balance += executed_qty

        pending_long_base_coin_investment = futures_globals.long_base_coin_investment
        pending_long_trade_coin_investment = futures_globals.long_trade_coin_investment
        futures_globals.long_base_coin_investment -= used_margin
        futures_globals.long_base_coin_investment -= order_fee_value_usdt
        futures_globals.long_trade_coin_investment += executed_qty

        self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                            trade_coin_investment=futures_globals.trade_coin_investment,
                                            base_coin_investment=futures_globals.base_coin_investment,
                                            base_coin_balance=futures_globals.base_coin_balance,
                                            trade_coin_balance=futures_globals.trade_coin_balance,
                                            total_used_fee=futures_globals.total_fees,
                                            total_used_fee_value_usdt=futures_globals.total_used_fee_value_usdt,
                                            fee_balance=futures_globals.fee_balance
                                            )

        self.trade_records_futures_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.long_position_id,
            position_mode=futures_globals.position_mode,
            position_side=position_side,
            order_id=order_id,
            client_order_id=client_order_id,
            symbol=order_symbol,
            side=side,
            order_type=order_type,
            status=status,
            executed_qty=executed_qty,
            avg_price=avg_price,
            entry_price=entry_price,
            cummulative_quote_qty=cummulative_quote_qty,  # 这个是实际消耗金额
            net_quote_qty=net_quote_qty,
            used_margin=used_margin,
            released_margin=released_margin,
            pending_long_base_coin_investment=pending_long_base_coin_investment,
            pending_long_trade_coin_investment=pending_long_trade_coin_investment,
            now_long_base_coin_investment=futures_globals.long_base_coin_investment,
            now_long_trade_coin_investment=futures_globals.long_trade_coin_investment,
            grid_status ='FILLED', # TODO 也许有需要优化的地方，和status功能是否能更优
            fee=order_fee_total,
            fee_coin=order_fee_coin,
            fee_rate=order_fee_rate,
            fee_value_usdt=order_fee_value_usdt,
            fee_coin_price=order_fee_coin_price,
            order_role=order_role,
            role_action_side=role_action_side,
            profit=profit,
        )

        # 记录起始仓位信息
        self.futures_positions_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.long_position_id,
            adl=adl,
            ask_notional=ask_notional,
            bid_notional=bid_notional,
            break_even_price=break_even_price,
            entry_price=entry_price,
            initial_position_margin=position_margin,
            position_margin=position_margin,
            isolated_margin=isolated_margin,
            isolated_wallet=isolated_wallet,
            liquidation_price=liquidation_price,
            maint_margin=maint_margin,
            margin_asset=margin_asset,
            mark_price=mark_price,
            notional_value=notional_value,
            open_order_initial_margin=open_order_initial_margin,
            position_amt=position_amt,
            position_side=position_side,
            symbol=symbol,
            unrealized_profit=unrealized_pnl,
            position_mode=futures_globals.position_mode,
            leverage= futures_globals.leverage,
            margin_type=MARGIN_TYPE_ISOLATED,
            long_base_coin_investment=futures_globals.long_base_coin_investment,
            long_trade_coin_investment=futures_globals.long_trade_coin_investment,
            init_long_base_coin_investment=pending_long_base_coin_investment,
            init_long_trade_coin_investment=pending_long_trade_coin_investment,
        )

        self.futures_positions_history_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.long_position_id,
            adl=adl,
            symbol=symbol,
            position_side=position_side,
            margin_type=MARGIN_TYPE_ISOLATED,
            leverage=futures_globals.leverage,
            position_mode=futures_globals.position_mode,
            position_amt=position_amt,
            entry_price=entry_price,
            mark_price=mark_price,
            liquidation_price=liquidation_price,
            unrealized_profit=unrealized_pnl,
            notional_value=notional_value,
            position_margin=position_margin,
            isolated_wallet=isolated_wallet,
            change_type="OPEN",
            change_order_id=order_id,
            change_qty= executed_qty,
            change_profit=Decimal("0"),     # 这个利润计算方式  多头里是（卖出价-开仓均价）* 成交数量 空头里是（开仓均价 - 买入价）* 成交数量  注意是不用考虑手续费的
            change_fee_asset=order_fee_coin,
            change_fee=order_fee_total
        )


        self.grid_prices_dao.update_by_strategy_position_side(
            strategy_uid=futures_globals.current_strategy_uid,
            position_side=position_side,
            position_uid=futures_globals.long_position_id
        )

    def long_limit_order_sql_handle(self,market_order_history):
        order_id = market_order_history['order_id']
        client_order_id = market_order_history['client_order_id']
        order_type = market_order_history['order_type']
        status = market_order_history['status']
        # 挂单数量
        original_qty = market_order_history['original_qty']
        # 挂单价格
        original_price = market_order_history['original_price']
        # 挂单消耗金额 结果四舍五入
        original_amt = GeneralUtils.decimal_round(
            (original_price * original_qty),
            futures_globals.price_precision,
            decimal.ROUND_CEILING)
        # 挂单方向
        order_side = market_order_history['side']
        position_side = market_order_history['position_side']


        if order_side == "BUY":
            # 占用保证金
            used_margin = GeneralUtils.decimal_round(
                (original_price * original_qty / Decimal(futures_globals.leverage)),
                futures_globals.price_precision,
                decimal.ROUND_CEILING)

            pending_long_trade_coin_investment = futures_globals.long_trade_coin_investment
            pending_long_base_coin_investment = futures_globals.long_base_coin_investment

            futures_globals.long_base_coin_investment -= used_margin
            futures_globals.base_coin_investment -= used_margin

        else:
            used_margin = Decimal("0")
            pending_long_trade_coin_investment = futures_globals.long_trade_coin_investment
            pending_long_base_coin_investment = futures_globals.long_base_coin_investment

            futures_globals.long_trade_coin_investment -= original_qty
            futures_globals.trade_coin_investment -= original_qty


        self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                            trade_coin_investment=futures_globals.trade_coin_investment,
                                            base_coin_investment=futures_globals.base_coin_investment,
                                            )


        self.trade_records_futures_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.long_position_id,
            position_mode=futures_globals.position_mode,
            order_id=order_id,
            client_order_id=client_order_id,
            position_side = position_side,
            symbol=futures_globals.symbol,
            side=order_side,
            order_type=order_type,
            status=status,
            original_price = original_price,
            original_qty = original_qty,
            used_margin=used_margin,
            pending_long_base_coin_investment=pending_long_base_coin_investment,
            pending_long_trade_coin_investment=pending_long_trade_coin_investment,
            now_long_base_coin_investment=futures_globals.long_base_coin_investment,
            now_long_trade_coin_investment=futures_globals.long_trade_coin_investment,
            grid_status='ACTIVE',
        )

    def long_filled_order_sql_handle(self,position_info,filled_order_info):

        # 仓位信息
        long_position_info = position_info.get("LONG")
        adl = long_position_info.get("adl")  # 自动减仓等级 (0–4) 可检测是否有强平风险被动触发
        ask_notional = long_position_info.get("askNotional")  # 卖单挂单占用仓位额度
        bid_notional = long_position_info.get("bidNotional")  # 买单挂单占用仓位额度
        break_even_price = long_position_info.get("breakEvenPrice")  # 盈亏平衡价
        entry_price = long_position_info.get("entryPrice")  # 开仓均价
        position_margin = long_position_info.get("initialMargin")  # 仓位保证金
        isolated_margin = long_position_info.get("isolatedMargin")  # 逐仓保证金金额（如果有）
        isolated_wallet = long_position_info.get("isolatedWallet")  # 逐仓钱包余额
        liquidation_price = long_position_info.get("liquidationPrice")  # 强平价格
        maint_margin = long_position_info.get("maintMargin")  # 维持保证金
        margin_asset = long_position_info.get("marginAsset")  # 使用的保证金币种 支持 USDT 以外币本位的扩展
        mark_price = long_position_info.get("markPrice")  # 标记价格
        notional_value = long_position_info.get("notional")  # 仓位名义价值
        open_order_initial_margin = long_position_info.get("openOrderInitialMargin")  # 挂单锁定保证金 可知为什么保证金突然减少
        position_amt = long_position_info.get("positionAmt")  # 仓位持有数量
        position_side = long_position_info.get("positionSide")  # 仓位方向
        symbol = long_position_info.get("symbol")  # 仓位方向
        unrealized_pnl = long_position_info.get("unRealizedProfit")  # 未实现盈亏
        futures_update_time = long_position_info.get("updateTime") # 最近更新时间（毫秒时间戳）

        # 订单信息
        order_id = filled_order_info.get("order_id")
        client_order_id = filled_order_info.get('client_order_id')
        order_symbol = filled_order_info.get('symbol')
        status = filled_order_info.get('status')
        side = filled_order_info.get('side')
        order_side = filled_order_info["side"]
        order_type = filled_order_info.get('order_type')
        original_price = filled_order_info.get('original_price')  # 挂单价格（市价单为0）
        avg_price = filled_order_info.get('avg_price')  # 实际成交价格
        original_qty = filled_order_info.get('original_qty')  # 挂单数量
        executed_qty = filled_order_info.get('executed_qty')  # 实际成交数量
        cummulative_quote_qty = filled_order_info.get('cummulative_quote_qty')  # 实际成交的金额 （未扣除手续费）

        order_fee_rate = filled_order_info["order_fee_rate"]
        order_fee_coin = filled_order_info.get("order_fee_coin")  # 手续费支付币种
        order_fee_total = filled_order_info.get("order_fee_total")  # 订单支付的手续费数量
        order_fee_value_usdt = filled_order_info.get("order_fee_value_usdt")  # 以usdt计算的手续费价值
        order_fee_coin_price = filled_order_info["order_fee_coin_price"]

        used_margin = Decimal(avg_price * executed_qty / Decimal(futures_globals.leverage))
        released_margin = Decimal(entry_price * executed_qty / Decimal(futures_globals.leverage))

        profit = filled_order_info.get("total_realized_pnl")  # 已实现利润

        order_role = filled_order_info.get("order_role")  # 订单角色
        role_action_side = filled_order_info.get("role_action_side")  # 角色交易方向

        # 挂单消耗金额 结果四舍五入
        original_amt = GeneralUtils.decimal_round(
            (original_price * original_qty),
            futures_globals.price_precision,
            decimal.ROUND_CEILING)

        calculated_margin_ratio = Decimal(str(notional_value / (position_margin + isolated_wallet)))
        if position_amt == 0:
            position_status = "CLOSED"
        else:
            position_status = "OPEN"

        # 订单信息
        futures_globals.total_fees += order_fee_total
        futures_globals.fee_balance -= order_fee_total
        futures_globals.total_used_fee_value_usdt += order_fee_value_usdt

        if order_side == "BUY":
            change_type = "ADD"
            change_profit = Decimal("0")

            net_quote_qty = cummulative_quote_qty + order_fee_value_usdt  # 实际花费金额(已计算手续费)

            futures_globals.base_coin_balance -= used_margin
            futures_globals.base_coin_balance -= order_fee_value_usdt

            pending_long_base_coin_investment = futures_globals.long_base_coin_investment
            pending_long_trade_coin_investment = futures_globals.long_trade_coin_investment

            futures_globals.base_coin_investment -= order_fee_value_usdt
            futures_globals.long_base_coin_investment -= order_fee_value_usdt
            futures_globals.trade_coin_balance += executed_qty
            futures_globals.trade_coin_investment += executed_qty
            futures_globals.long_trade_coin_investment += executed_qty

        else:

            change_type = "REDUCE"
            change_profit = Decimal((avg_price - entry_price) * executed_qty)

            net_quote_qty = cummulative_quote_qty - order_fee_value_usdt  # 实际花费金额(已计算手续费)
            futures_globals.base_coin_investment += released_margin
            futures_globals.base_coin_investment -= order_fee_value_usdt
            futures_globals.base_coin_balance += released_margin
            futures_globals.base_coin_balance -= order_fee_value_usdt

            pending_long_base_coin_investment = futures_globals.long_base_coin_investment
            pending_long_trade_coin_investment = futures_globals.long_trade_coin_investment

            futures_globals.long_base_coin_investment += released_margin
            futures_globals.long_base_coin_investment -= order_fee_value_usdt
            futures_globals.trade_coin_balance -= executed_qty
            futures_globals.trade_coin_investment -= executed_qty
            futures_globals.long_trade_coin_investment -= executed_qty



        self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                            trade_coin_investment=futures_globals.trade_coin_investment,
                                            base_coin_investment=futures_globals.base_coin_investment,
                                            base_coin_balance=futures_globals.base_coin_balance,
                                            trade_coin_balance=futures_globals.trade_coin_balance,
                                            total_used_fee=futures_globals.total_fees,
                                            total_used_fee_value_usdt=futures_globals.total_used_fee_value_usdt,
                                            fee_balance=futures_globals.fee_balance
                                            )

        self.trade_records_futures_dao.update_by_strategy_position(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.long_position_id,
            position_mode=futures_globals.position_mode,
            order_id=order_id,
            position_side=position_side,
            client_order_id=client_order_id,
            symbol=order_symbol,
            side=side,
            order_type=order_type,
            status=status,
            executed_qty=executed_qty,
            avg_price=avg_price,
            cummulative_quote_qty=cummulative_quote_qty,  # 这个是实际消耗金额
            net_quote_qty=net_quote_qty,
            used_margin=used_margin,
            released_margin=released_margin,
            pending_long_base_coin_investment=pending_long_base_coin_investment,
            pending_long_trade_coin_investment=pending_long_trade_coin_investment,
            now_long_base_coin_investment=futures_globals.long_base_coin_investment,
            now_long_trade_coin_investment=futures_globals.long_trade_coin_investment,
            grid_status='FILLED',
            fee=order_fee_total,
            fee_coin=order_fee_coin,
            fee_rate=order_fee_rate,
            fee_value_usdt=order_fee_value_usdt,
            fee_coin_price=order_fee_coin_price,
            order_role=order_role,
            role_action_side=role_action_side,
            profit=profit,
        )

        # 记录起始仓位信息
        self.futures_positions_dao.update_fields_by_uid(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.long_position_id,

            symbol=futures_globals.symbol,
            position_side=position_side,
            position_amt=position_amt,
            entry_price=entry_price,
            break_even_price=break_even_price,
            mark_price=mark_price,
            liquidation_price=liquidation_price,
            notional_value=notional_value,
            unrealized_profit=unrealized_pnl,
            position_margin=position_margin,
            isolated_margin=isolated_margin,
            isolated_wallet=isolated_wallet,
            maint_margin=maint_margin,
            leverage=futures_globals.leverage,
            adl=adl,
            ask_notional=ask_notional,
            bid_notional=bid_notional,
            open_order_initial_margin=open_order_initial_margin,
            margin_ratio=calculated_margin_ratio,
            update_ts=futures_update_time,
            long_base_coin_investment=futures_globals.long_base_coin_investment,
            long_trade_coin_investment=futures_globals.long_trade_coin_investment,
            position_status=position_status,

        )

        self.futures_positions_history_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.long_position_id,
            adl=adl,
            symbol=symbol,
            position_side=position_side,
            margin_type=MARGIN_TYPE_ISOLATED,
            leverage=futures_globals.leverage,
            position_mode=futures_globals.position_mode,
            position_amt=position_amt,
            entry_price=entry_price,
            mark_price=mark_price,
            liquidation_price=liquidation_price,
            unrealized_profit=unrealized_pnl,
            notional_value=notional_value,
            position_margin=position_margin,
            isolated_wallet=isolated_wallet,
            change_type=change_type,
            change_order_id=order_id,
            change_qty=executed_qty,
            change_profit=change_profit,  # 这个利润计算方式  多头里是（卖出价-开仓均价）* 成交数量 空头里是（开仓均价 - 买入价）* 成交数量  注意是不用考虑手续费的
            change_fee_asset=order_fee_coin,
            change_fee=order_fee_total
        )


    def short_market_order_sql_handle(self, position_info,market_order_history):

        # 仓位信息
        short_position_info = position_info.get("SHORT")
        adl = short_position_info.get("adl")  # 自动减仓等级 (0–4) 可检测是否有强平风险被动触发
        ask_notional = short_position_info.get("askNotional")  # 卖单挂单占用仓位额度
        bid_notional = short_position_info.get("bidNotional")  # 买单挂单占用仓位额度
        break_even_price = short_position_info.get("breakEvenPrice")  # 盈亏平衡价
        entry_price = short_position_info.get("entryPrice")  # 开仓均价
        position_margin = short_position_info.get("initialMargin")  # 仓位保证金
        isolated_margin = short_position_info.get("isolatedMargin")  # 逐仓保证金金额（如果有）
        isolated_wallet = short_position_info.get("isolatedWallet")  # 逐仓钱包余额
        liquidation_price = short_position_info.get("liquidationPrice")  # 强平价格
        maint_margin = short_position_info.get("maintMargin")  # 维持保证金
        margin_asset = short_position_info.get("marginAsset")  # 使用的保证金币种 支持 USDT 以外币本位的扩展
        mark_price = short_position_info.get("markPrice")  # 标记价格
        notional_value = short_position_info.get("notional")  # 仓位名义价值
        open_order_initial_margin = short_position_info.get("openOrderInitialMargin")  # 挂单锁定保证金 可知为什么保证金突然减少
        position_amt = short_position_info.get("positionAmt")  # 仓位持有数量
        position_side = short_position_info.get("positionSide")  # 仓位方向
        symbol = short_position_info.get("symbol")  # 仓位方向
        unrealized_pnl = short_position_info.get("unRealizedProfit")  # 未实现盈亏

        # 订单信息
        order_id = market_order_history.get("order_id")
        client_order_id = market_order_history.get('client_order_id')
        order_symbol = market_order_history.get('symbol')
        status = market_order_history.get('status')
        side = market_order_history.get('side')
        order_type = market_order_history.get('order_type')
        original_price = market_order_history.get('original_price')  # 挂单价格（市价单为0）
        avg_price = market_order_history.get('avg_price')  # 实际成交价格
        original_qty = market_order_history.get('original_qty')  # 挂单数量
        executed_qty = market_order_history.get('executed_qty')  # 实际成交数量
        cummulative_quote_qty = market_order_history.get('cummulative_quote_qty')  # 实际成交的金额 （未扣除手续费）

        order_fee_rate = market_order_history["order_fee_rate"]
        order_fee_coin = market_order_history.get("order_fee_coin")  # 手续费支付币种
        order_fee_total = market_order_history.get("order_fee_total")  # 订单支付的手续费数量
        order_fee_value_usdt = market_order_history.get("order_fee_value_usdt")  # 以usdt计算的手续费价值
        order_fee_coin_price = market_order_history["order_fee_coin_price"]

        net_quote_qty = cummulative_quote_qty - order_fee_value_usdt  # 实际花费金额(已计算手续费)

        used_margin = Decimal(avg_price * executed_qty / Decimal(futures_globals.leverage))
        released_margin = Decimal(entry_price * executed_qty / Decimal(futures_globals.leverage))

        profit = market_order_history.get("total_realized_pnl")  # 已实现利润

        order_role = market_order_history.get("order_role")  # 订单角色
        role_action_side = market_order_history.get("role_action_side")  # 角色交易方向

        futures_globals.total_fees += order_fee_total
        futures_globals.fee_balance -= order_fee_total
        futures_globals.total_used_fee_value_usdt += order_fee_value_usdt

        futures_globals.base_coin_investment -= used_margin
        futures_globals.base_coin_investment -= order_fee_value_usdt
        futures_globals.trade_coin_investment -= executed_qty
        futures_globals.base_coin_balance -= used_margin
        futures_globals.base_coin_balance -= order_fee_value_usdt
        futures_globals.trade_coin_balance -= executed_qty

        pending_short_base_coin_investment = futures_globals.short_base_coin_investment
        pending_short_trade_coin_investment = futures_globals.short_trade_coin_investment
        futures_globals.short_base_coin_investment -= used_margin
        futures_globals.short_base_coin_investment -= order_fee_value_usdt
        futures_globals.short_trade_coin_investment -= executed_qty

        self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                            trade_coin_investment=futures_globals.trade_coin_investment,
                                            base_coin_investment=futures_globals.base_coin_investment,
                                            base_coin_balance=futures_globals.base_coin_balance,
                                            trade_coin_balance=futures_globals.trade_coin_balance,
                                            total_used_fee=futures_globals.total_fees,
                                            total_used_fee_value_usdt=futures_globals.total_used_fee_value_usdt,
                                            fee_balance=futures_globals.fee_balance
                                            )

        self.trade_records_futures_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.short_position_id,
            position_mode=futures_globals.position_mode,
            position_side=position_side,
            order_id=order_id,
            client_order_id=client_order_id,
            symbol=order_symbol,
            side=side,
            order_type=order_type,
            status=status,
            executed_qty=executed_qty,
            avg_price=avg_price,
            entry_price=entry_price,
            cummulative_quote_qty=cummulative_quote_qty,  # 这个是实际消耗金额
            net_quote_qty=net_quote_qty,
            used_margin=used_margin,
            released_margin=released_margin,
            pending_short_base_coin_investment=pending_short_base_coin_investment,
            pending_short_trade_coin_investment=pending_short_trade_coin_investment,
            now_short_base_coin_investment=futures_globals.short_base_coin_investment,
            now_short_trade_coin_investment=futures_globals.short_trade_coin_investment,
            grid_status ='FILLED',
            fee=order_fee_total,
            fee_coin=order_fee_coin,
            fee_rate=order_fee_rate,
            fee_value_usdt=order_fee_value_usdt,
            fee_coin_price=order_fee_coin_price,
            order_role=order_role,
            role_action_side=role_action_side,
            profit=profit,
        )

        # 记录起始仓位信息
        self.futures_positions_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.short_position_id,
            adl=adl,
            ask_notional=ask_notional,
            bid_notional=bid_notional,
            break_even_price=break_even_price,
            entry_price=entry_price,
            initial_position_margin=position_margin,
            position_margin=position_margin,
            isolated_margin=isolated_margin,
            isolated_wallet=isolated_wallet,
            liquidation_price=liquidation_price,
            maint_margin=maint_margin,
            margin_asset=margin_asset,
            mark_price=mark_price,
            notional_value=notional_value,
            open_order_initial_margin=open_order_initial_margin,
            position_amt=position_amt,
            position_side=position_side,
            symbol=symbol,
            unrealized_profit=unrealized_pnl,
            position_mode=futures_globals.position_mode,
            leverage=futures_globals.leverage,
            margin_type=MARGIN_TYPE_ISOLATED,
            short_base_coin_investment=futures_globals.short_base_coin_investment,
            short_trade_coin_investment=futures_globals.short_trade_coin_investment,
            init_short_base_coin_investment=pending_short_base_coin_investment,
            init_short_trade_coin_investment=pending_short_trade_coin_investment,
        )

        self.futures_positions_history_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.short_position_id,
            adl=adl,
            symbol=symbol,
            position_side=position_side,
            margin_type=MARGIN_TYPE_ISOLATED,
            leverage=futures_globals.leverage,
            position_mode=futures_globals.position_mode,
            position_amt=position_amt,
            entry_price=entry_price,
            mark_price=mark_price,
            liquidation_price=liquidation_price,
            unrealized_profit=unrealized_pnl,
            notional_value=notional_value,
            position_margin=position_margin,
            isolated_wallet=isolated_wallet,
            change_type="OPEN",
            change_order_id=order_id,
            change_qty=executed_qty,
            change_profit=Decimal("0"),  # 这个利润计算方式  多头里是（卖出价-开仓均价）* 成交数量 空头里是（开仓均价 - 买入价）* 成交数量  注意是不用考虑手续费的
            change_fee_asset=order_fee_coin,
            change_fee=order_fee_total
        )

        self.grid_prices_dao.update_by_strategy_position_side(
            strategy_uid=futures_globals.current_strategy_uid,
            position_side=position_side,
            position_uid=futures_globals.short_position_id
        )

    def short_limit_order_sql_handle(self,market_order_history):
        # 挂单数量
        original_qty = market_order_history['original_qty']
        # 挂单价格
        original_price = market_order_history['original_price']
        # 挂单消耗金额 结果四舍五入
        original_amt = GeneralUtils.decimal_round((original_price * original_qty),futures_globals.price_precision,decimal.ROUND_CEILING)
        # 挂单方向
        order_side = market_order_history['side']
        position_side = market_order_history['position_side']

        if order_side == "BUY":
            used_margin = Decimal("0")
            pending_short_trade_coin_investment = futures_globals.short_trade_coin_investment
            pending_short_base_coin_investment = futures_globals.short_base_coin_investment

            futures_globals.short_trade_coin_investment += original_qty
            futures_globals.trade_coin_investment += original_qty

        else:
            # 占用保证金
            used_margin = GeneralUtils.decimal_round(
                (original_price * original_qty / Decimal(futures_globals.leverage)),
                futures_globals.price_precision,
                decimal.ROUND_CEILING)

            pending_short_trade_coin_investment = futures_globals.short_trade_coin_investment
            pending_short_base_coin_investment = futures_globals.short_base_coin_investment

            futures_globals.short_base_coin_investment -= used_margin
            futures_globals.base_coin_investment -= used_margin

        self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                            trade_coin_investment=futures_globals.trade_coin_investment,
                                            base_coin_investment=futures_globals.base_coin_investment,
                                            )

        self.trade_records_futures_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.short_position_id,
            position_mode=futures_globals.position_mode,
            order_id=market_order_history['order_id'],
            client_order_id=market_order_history['client_order_id'],
            position_side = position_side,
            symbol=futures_globals.symbol,
            side=order_side,
            order_type=market_order_history['order_type'],
            status=market_order_history['status'],
            original_price = original_price,
            original_qty = original_qty,
            used_margin=used_margin,
            pending_short_base_coin_investment=pending_short_base_coin_investment,
            pending_short_trade_coin_investment=pending_short_trade_coin_investment,
            now_short_base_coin_investment=futures_globals.short_base_coin_investment,
            now_short_trade_coin_investment=futures_globals.short_trade_coin_investment,
            grid_status='ACTIVE',
        )

    def short_filled_order_sql_handle(self,position_info,filled_order_info):

        # 仓位信息
        short_position_info = position_info.get("SHORT")
        adl = short_position_info.get("adl")  # 自动减仓等级 (0–4) 可检测是否有强平风险被动触发
        ask_notional = short_position_info.get("askNotional")  # 卖单挂单占用仓位额度
        bid_notional = short_position_info.get("bidNotional")  # 买单挂单占用仓位额度
        break_even_price = short_position_info.get("breakEvenPrice")  # 盈亏平衡价
        entry_price = short_position_info.get("entryPrice")  # 开仓均价
        position_margin = short_position_info.get("initialMargin")  # 仓位保证金
        isolated_margin = short_position_info.get("isolatedMargin")  # 逐仓保证金金额（如果有）
        isolated_wallet = short_position_info.get("isolatedWallet")  # 逐仓钱包余额
        liquidation_price = short_position_info.get("liquidationPrice")  # 强平价格
        maint_margin = short_position_info.get("maintMargin")  # 维持保证金
        margin_asset = short_position_info.get("marginAsset")  # 使用的保证金币种 支持 USDT 以外币本位的扩展
        mark_price = short_position_info.get("markPrice")  # 标记价格
        notional_value = short_position_info.get("notional")  # 仓位名义价值
        open_order_initial_margin = short_position_info.get("openOrderInitialMargin")  # 挂单锁定保证金 可知为什么保证金突然减少
        position_amt = short_position_info.get("positionAmt")  # 仓位持有数量
        position_side = short_position_info.get("positionSide")  # 仓位方向
        symbol = short_position_info.get("symbol")  # 仓位方向
        unrealized_pnl = short_position_info.get("unRealizedProfit")  # 未实现盈亏
        futures_update_time = short_position_info.get("updateTime")  # 最近更新时间（毫秒时间戳）

        # 订单信息
        order_id = filled_order_info.get("order_id")
        client_order_id = filled_order_info.get('client_order_id')
        order_symbol = filled_order_info.get('symbol')
        status = filled_order_info.get('status')
        side = filled_order_info.get('side')
        order_side = filled_order_info["side"]
        order_type = filled_order_info.get('order_type')
        original_price = filled_order_info.get('original_price')  # 挂单价格（市价单为0）
        avg_price = filled_order_info.get('avg_price')  # 实际成交价格
        original_qty = filled_order_info.get('original_qty')  # 挂单数量
        executed_qty = filled_order_info.get('executed_qty')  # 实际成交数量
        cummulative_quote_qty = filled_order_info.get('cummulative_quote_qty')  # 实际成交的金额 （未扣除手续费）

        order_fee_rate = filled_order_info["order_fee_rate"]
        order_fee_coin = filled_order_info.get("order_fee_coin")  # 手续费支付币种
        order_fee_total = filled_order_info.get("order_fee_total")  # 订单支付的手续费数量
        order_fee_value_usdt = filled_order_info.get("order_fee_value_usdt")  # 以usdt计算的手续费价值
        order_fee_coin_price = filled_order_info["order_fee_coin_price"]

        used_margin = Decimal(avg_price * executed_qty / Decimal(futures_globals.leverage))
        released_margin = Decimal(entry_price * executed_qty / Decimal(futures_globals.leverage))

        profit = filled_order_info.get("total_realized_pnl")  # 已实现利润

        order_role = filled_order_info.get("order_role")  # 订单角色
        role_action_side = filled_order_info.get("role_action_side")  # 角色交易方向

        # 挂单消耗金额 结果四舍五入
        original_amt = GeneralUtils.decimal_round(
            (original_price * original_qty),
            futures_globals.price_precision,
            decimal.ROUND_CEILING)

        calculated_margin_ratio = Decimal(str(notional_value / (position_margin + isolated_wallet)))
        if position_amt == 0:
            position_status = "CLOSED"
        else:
            position_status = "OPEN"

        # 订单信息
        futures_globals.total_fees += order_fee_total
        futures_globals.fee_balance -= order_fee_total
        futures_globals.total_used_fee_value_usdt += order_fee_value_usdt

        if order_side == "BUY":

            change_type = "REDUCE"
            change_profit = Decimal((entry_price -avg_price ) * executed_qty)

            futures_globals.trade_coin_balance += executed_qty

            pending_short_base_coin_investment = futures_globals.short_base_coin_investment
            pending_short_trade_coin_investment = futures_globals.short_trade_coin_investment

            futures_globals.short_base_coin_investment += released_margin
            futures_globals.short_base_coin_investment -= order_fee_value_usdt

            futures_globals.base_coin_investment += released_margin
            futures_globals.base_coin_investment -= order_fee_value_usdt

            futures_globals.base_coin_balance += released_margin
            futures_globals.base_coin_balance -= order_fee_value_usdt

        else:
            change_type = "ADD"
            change_profit = Decimal("0")

            futures_globals.base_coin_balance -= used_margin
            futures_globals.base_coin_balance -= order_fee_value_usdt
            futures_globals.trade_coin_balance -= executed_qty


            pending_short_base_coin_investment = futures_globals.short_base_coin_investment
            pending_short_trade_coin_investment = futures_globals.short_trade_coin_investment

            futures_globals.base_coin_investment -= order_fee_value_usdt
            futures_globals.short_base_coin_investment -= order_fee_value_usdt

            futures_globals.trade_coin_investment -= executed_qty
            futures_globals.short_trade_coin_investment -= executed_qty


        self.account_asset_dao.update_by_id(futures_globals.current_strategy_uid,
                                            trade_coin_investment=futures_globals.trade_coin_investment,
                                            base_coin_investment=futures_globals.base_coin_investment,
                                            base_coin_balance=futures_globals.base_coin_balance,
                                            trade_coin_balance=futures_globals.trade_coin_balance,
                                            total_used_fee=futures_globals.total_fees,
                                            total_used_fee_value_usdt=futures_globals.total_used_fee_value_usdt,
                                            fee_balance=futures_globals.fee_balance
                                            )

        self.trade_records_futures_dao.update_by_strategy_position(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.short_position_id,
            position_mode=futures_globals.position_mode,
            order_id=order_id,

            position_side=position_side,
            client_order_id=client_order_id,
            symbol=futures_globals.symbol,
            side=side,
            order_type=order_type,
            status=status,
            executed_qty=executed_qty,
            avg_price=avg_price,
            cummulative_quote_qty=cummulative_quote_qty,  # 这个是实际消耗金额
            pending_short_base_coin_investment=pending_short_base_coin_investment,
            pending_short_trade_coin_investment=pending_short_trade_coin_investment,
            now_short_base_coin_investment=futures_globals.short_base_coin_investment,
            now_short_trade_coin_investment=futures_globals.short_trade_coin_investment,
            grid_status='FILLED',
            fee=order_fee_total,
            fee_coin=order_fee_coin,
            fee_rate=order_fee_rate,
            fee_value_usdt=order_fee_value_usdt,
            fee_coin_price=order_fee_coin_price,
            order_role=order_role,
            role_action_side=role_action_side,
            profit=profit,
        )

        # 记录起始仓位信息
        self.futures_positions_dao.update_fields_by_uid(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.short_position_id,
            symbol=futures_globals.symbol,
            position_side=position_side,
            position_amt=position_amt,
            entry_price=entry_price,
            break_even_price=break_even_price,
            mark_price=mark_price,
            liquidation_price=liquidation_price,
            notional_value=notional_value,
            unrealized_profit=unrealized_pnl,
            position_margin=position_margin,
            isolated_margin=isolated_margin,
            isolated_wallet=isolated_wallet,
            maint_margin=maint_margin,
            leverage=futures_globals.leverage,
            adl=adl,
            ask_notional=ask_notional,
            bid_notional=bid_notional,
            open_order_initial_margin=open_order_initial_margin,
            margin_ratio=calculated_margin_ratio,
            update_ts=futures_update_time,
            short_base_coin_investment=futures_globals.short_base_coin_investment,
            short_trade_coin_investment=futures_globals.short_trade_coin_investment,
            position_status=position_status,
        )

        self.futures_positions_history_dao.add(
            strategy_uid=futures_globals.current_strategy_uid,
            position_uid=futures_globals.short_position_id,
            adl=adl,
            symbol=symbol,
            position_side=position_side,
            margin_type=MARGIN_TYPE_ISOLATED,
            leverage=futures_globals.leverage,
            position_mode=futures_globals.position_mode,
            position_amt=position_amt,
            entry_price=entry_price,
            mark_price=mark_price,
            liquidation_price=liquidation_price,
            unrealized_profit=unrealized_pnl,
            notional_value=notional_value,
            position_margin=position_margin,
            isolated_wallet=isolated_wallet,
            change_type=change_type,
            change_order_id=order_id,
            change_qty=executed_qty,
            change_profit=change_profit,  # 这个利润计算方式  多头里是（卖出价-开仓均价）* 成交数量 空头里是（开仓均价 - 买入价）* 成交数量  注意是不用考虑手续费的
            change_fee_asset=order_fee_coin,
            change_fee=order_fee_total
        )