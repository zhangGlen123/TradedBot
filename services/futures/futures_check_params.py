import copy
import decimal
import sys
import time, random
from datetime import datetime
from decimal import Decimal

from repositories.account_asset_dao import AccountAssetDAO
from repositories.grid_prices_dao import GridPricesDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from services.account_manager import AccountManager
from services.investment_manager import InvestmentManager

from utils.client_utils import ClientUtils
from utils.enums import *
from utils.general_utils import GeneralUtils
from utils.json_utils import JsonUtils
from utils.logger import logger
from config import futures_globals
from utils.task_registry_utils import TaskRegistry


class FuturesCheckParams:

    def __init__(self):
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.account_asset_dao = AccountAssetDAO()
        self.investment_manager =  InvestmentManager()

        self.account_manager = AccountManager()
        self.grid_prices_dao = GridPricesDAO()

    def generate_strategy_uid(self):
        ts = int(time.time() * 1000)
        rand = random.randint(1000, 9999)
        return f"F{ts}{rand}"  # S+毫秒时间戳+4位随机数

    async def check_params(self, strategy_params):

        # 策略名称
        strategy_name = strategy_params.get("strategy_name")
        futures_globals.current_strategy_uid = self.generate_strategy_uid()
        futures_globals.current_strategy_name = strategy_name

        # 注册任务，为了重启任务
        futures_globals.task_registry = TaskRegistry()

        try:
            # 账户名称
            futures_globals.account_name = strategy_params.get("account_name")
            futures_globals.base_coin = strategy_params.get("base_coin")
            futures_globals.trade_coin = strategy_params.get("trade_coin")
            futures_globals.symbol = strategy_params.get("symbol")

            futures_globals.each_buy_amount = strategy_params.get("each_buy_amount")    # 每个价格点投入多少资金
            futures_globals.each_trade_quantity = strategy_params.get("each_trade_quantity") # 每个价格点交易多少数量
            futures_globals.trigger_price = strategy_params.get("trigger_price")        # 触发价格
            futures_globals.base_coin_investment = strategy_params.get("base_coin_investment")     # 投资额
            futures_globals.init_base_coin_investment = strategy_params.get("base_coin_investment")
            futures_globals.trade_coin_investment = Decimal("0")
            futures_globals.init_trade_coin_investment = Decimal("0")

            futures_globals.position_mode = strategy_params.get("position_mode")        # 仓位模式  （单向/对冲）
            futures_globals.margin_type = strategy_params.get("margin_type")            # 保证金模式（全仓/逐仓）
            futures_globals.leverage = strategy_params.get("leverage")                  # 杠杆倍数
            futures_globals.position_side = strategy_params.get("position_side")        # 仓位方向  （单向模式生效）


            # 获取交易对的交易规则 比如：SOLUSDT
            rules = ClientUtils.get_trading_rules(futures_globals.symbol)
            if not rules:
                logger.error("❌ 获取规则失败，无法继续下单")
                raise ValueError("Invalid trading rules")
            else:
                logger.info(f"✅ 获取到交易对 {futures_globals.symbol} 的完整信息：")
            # 将余额字典里的数据转换成字符串格式的，方便存储到json格式的字段
            symbol_order_rules = JsonUtils.rules_to_json(rules)
            # 初始化交易规则的全局变量
            self.init_rules_param(rules)


            # 分配仓位资金
            temp_position_mode = strategy_params.get("position_mode")
            temp_base_coin_investment = strategy_params.get("base_coin_investment")
            temp_position_side = strategy_params.get("position_side")

            half_investment = GeneralUtils.decimal_round(
                (temp_base_coin_investment / Decimal("2")),
                futures_globals.price_precision,
                decimal.ROUND_HALF_UP
            )
            remaining_investment = Decimal(temp_base_coin_investment - half_investment)

            if temp_position_mode in POSITION_MODE_HEDGE:
                # 输入账号名，初始化客户端
                futures_globals.client = self.account_manager.init_client(futures_globals.account_name, strategy_name)
                # 查询账号状态,应提前设置为双向模式,不然不能对冲
                info = futures_globals.client.get_position_mode()
                # print(info)
                # Hedge mode = dualSidePosition = true
                # One-way mode = dualSidePosition = false
                is_hedge = info.get("dualSidePosition")
                if not is_hedge:
                    futures_globals.client.change_position_mode(dualSidePosition="true")

                futures_globals.long_base_coin_investment = half_investment
                futures_globals.init_long_base_coin_investment = half_investment
                futures_globals.short_base_coin_investment = remaining_investment
                futures_globals.init_short_base_coin_investment = remaining_investment
                futures_globals.long_trade_coin_investment = Decimal("0")
                futures_globals.init_long_trade_coin_investment = Decimal("0")
                futures_globals.short_trade_coin_investment = Decimal("0")
                futures_globals.init_short_trade_coin_investment = Decimal("0")

            elif temp_position_mode in POSITION_MODE_SINGLE and temp_position_side == POSITION_SIDE_LONG:

                # 输入账号名，初始化客户端
                futures_globals.client = self.account_manager.init_client(futures_globals.account_name, strategy_name)
                # 查询账号状态,应提前设置为双向模式,不然不能对冲
                info = futures_globals.client.get_position_mode()
                # print(info)
                if info.get("dualSidePosition") is True:
                    futures_globals.client.change_position_mode(dualSidePosition="false")
                    logger.info("已切换到单向模式")
                else:
                    logger.info("本来就是单向模式")

                futures_globals.long_base_coin_investment = temp_base_coin_investment
                futures_globals.init_long_base_coin_investment = temp_base_coin_investment
                futures_globals.short_base_coin_investment = Decimal("0")
                futures_globals.init_short_base_coin_investment = Decimal("0")
                futures_globals.long_trade_coin_investment = Decimal("0")
                futures_globals.init_long_trade_coin_investment = Decimal("0")
                futures_globals.short_trade_coin_investment = Decimal("0")
                futures_globals.init_short_trade_coin_investment = Decimal("0")
            elif temp_position_mode in POSITION_MODE_SINGLE and temp_position_side == POSITION_SIDE_SHORT:
                # 输入账号名，初始化客户端
                futures_globals.client = self.account_manager.init_client(futures_globals.account_name, strategy_name)
                # 查询账号状态,应提前设置为双向模式,不然不能对冲
                info = futures_globals.client.get_position_mode()
                # print(info)
                if info.get("dualSidePosition") is True:
                    futures_globals.client.change_position_mode(dualSidePosition="false")
                    logger.info("已切换到单向模式")
                else:
                    logger.info("本来就是单向模式")

                futures_globals.long_base_coin_investment = Decimal("0")
                futures_globals.init_long_base_coin_investment = Decimal("0")
                futures_globals.short_base_coin_investment = temp_base_coin_investment
                futures_globals.init_short_base_coin_investment = temp_base_coin_investment
                futures_globals.long_trade_coin_investment = Decimal("0")
                futures_globals.init_long_trade_coin_investment = Decimal("0")
                futures_globals.short_trade_coin_investment = Decimal("0")
                futures_globals.init_short_trade_coin_investment = Decimal("0")
            else:
                pass

            # ✅ 2. 设置保证金模式
            try:
                futures_globals.client.change_margin_type(symbol=futures_globals.symbol, marginType=futures_globals.margin_type)
                logger.info(f"{futures_globals.symbol} 保证金模式已设置为 {futures_globals.margin_type}")
            except Exception as e:
                # -4046 → 已经是该模式，不是错误
                if "No need to change margin type" in str(e) or "-4046" in str(e):
                    logger.info(f"{futures_globals.symbol} 已是 {futures_globals.margin_type} 模式，无需修改")
                else:
                    logger.error(f"{futures_globals.symbol} 设置保证金模式失败: {e}")
                    raise


            # ✅ 3. 设置杠杆
            try:
                futures_globals.client.change_leverage(symbol=futures_globals.symbol, leverage=futures_globals.leverage)
                logger.info(f"{futures_globals.symbol} 杠杆倍数已设置为 {futures_globals.leverage}x")
            except Exception as e:
                logger.error(f"{futures_globals.symbol} 设置杠杆失败: {e}")
                raise

            # 网格参数处理
            grid_json = self.grid_parameters_handle(strategy_params)
            futures_globals.grid_parameters_history.append(grid_json)

            # 获取当前账户可用资产
            account_balance_data = self.account_manager.get_futures_account_balance()
            # 获取当前账户可用资产币种
            all_coins_list = list(account_balance_data.keys())
            logger.info(f"账户持有的所有币种:{all_coins_list}")
            # 控制台打印资产
            self.account_manager.print_account_balance(futures_globals.client)
            # 提取可用余额字典      从账户余额数据中提取 币种:可用余额 的字典
            available_balances = self.account_manager.get_available_balances(account_balance_data)
            # 将余额字典里的数据转换成字符串格式的，方便存储到json格式的字段
            initial_assets = JsonUtils.serialize_balances(available_balances)
            # 从数据库读取已有 JSON
            # existing_json = current_strategy_record.initial_assets
            # # 追加历史快照
            # updated_json = JsonUtils.append_snapshot(existing_json, initial_assets)
            # 检查投资额的合理性
            self.check_investment_amount(all_coins_list, available_balances, strategy_params)

            # 保存策略参数
            self.strategy_parameter_dao.add(strategy_uid=futures_globals.current_strategy_uid,
                                            strategy_name=strategy_name,
                                            account_name=futures_globals.account_name,
                                            base_coin=futures_globals.base_coin,
                                            trade_coin=futures_globals.trade_coin,
                                            symbol=futures_globals.symbol,
                                            each_buy_amount=futures_globals.each_buy_amount,
                                            each_trade_quantity=futures_globals.each_trade_quantity,
                                            trigger_price=futures_globals.trigger_price,
                                            grid_parameters=futures_globals.grid_parameters_history,
                                            long_grid_parameters=futures_globals.grid_parameters_history,
                                            short_grid_parameters=futures_globals.grid_parameters_history,
                                            initial_assets=initial_assets,
                                            symbol_order_rules=symbol_order_rules,
                                            base_coin_investment=futures_globals.base_coin_investment,
                                            trade_coin_investment=futures_globals.trade_coin_investment,
                                            init_base_coin_investment=futures_globals.base_coin_investment,
                                            init_trade_coin_investment=futures_globals.trade_coin_investment,
                                            margin_type=futures_globals.margin_type,
                                            leverage=futures_globals.leverage,
                                            position_mode=futures_globals.position_mode,
                                            position_side=futures_globals.position_side,
                                            status="running")


            return futures_globals.current_strategy_uid

        except Exception as e:
            logger.info(e)
            sys.exit(1)  # 非零状态码表示异常退出






    def grid_parameters_handle(self,strategy_params):
        grid_parameters = strategy_params.get("grid_parameters")

        # 1️⃣ 复制一份，不影响原参数
        new_grid_parameters = copy.deepcopy(grid_parameters)

        futures_globals.grid_min_price = grid_parameters.get("grid_min_price")
        futures_globals.grid_max_price = grid_parameters.get("grid_max_price")
        futures_globals.grid_count = grid_parameters.get("grid_count")
        futures_globals.grid_prices = grid_parameters.get("grid_prices")
        futures_globals.grid_prices_ratio = grid_parameters.get("grid_prices_ratio")
        futures_globals.grid_move_direction = grid_parameters.get("grid_move_direction")
        futures_globals.grid_move_count = grid_parameters.get("grid_move_count")

        grid_mode = strategy_params.get("grid_mode")
        if grid_mode == "Arithmetic":
            futures_globals.grid_prices, futures_globals.grid_prices_ratio = self.investment_manager.calculate_grid_prices_arithmetic(
                futures_globals.grid_min_price,
                futures_globals.grid_max_price,
                futures_globals.grid_count,
                futures_globals.tick_size
            )
        else: # 模式为 geometric 等差
            futures_globals.grid_prices, futures_globals.grid_prices_step_size = self.investment_manager.calculate_grid_prices_geometric(
                futures_globals.grid_min_price,
                futures_globals.grid_max_price,
                futures_globals.grid_count,
                futures_globals.tick_size
            )

        # 生成一个和 grid_prices 长度一致的列表
        futures_globals.grid_qtys = [futures_globals.each_trade_quantity] * len(futures_globals.grid_prices)

        position_mode = strategy_params.get("position_mode")
        position_side = strategy_params.get("position_side")
        if position_mode in POSITION_MODE_HEDGE:
            self.grid_prices_dao.insert_prices(
                futures_globals.grid_prices,
                futures_globals.current_strategy_uid,
                position_mode,
                POSITION_SIDE_LONG,
                futures_globals.grid_qtys
            )
            self.grid_prices_dao.insert_prices(
                futures_globals.grid_prices,
                futures_globals.current_strategy_uid,
                position_mode,
                POSITION_SIDE_SHORT,
                futures_globals.grid_qtys
            )

        elif position_mode in POSITION_MODE_SINGLE and position_side == POSITION_SIDE_LONG:
            self.grid_prices_dao.insert_prices(
                futures_globals.grid_prices,
                futures_globals.current_strategy_uid,
                position_mode,
                POSITION_SIDE_LONG,
                futures_globals.grid_qtys
            )
        elif position_mode in POSITION_MODE_SINGLE and position_side == POSITION_SIDE_SHORT:
            self.grid_prices_dao.insert_prices(
                futures_globals.grid_prices,
                futures_globals.current_strategy_uid,
                position_mode,
                POSITION_SIDE_SHORT,
                futures_globals.grid_qtys
            )
        else:
            pass

        futures_globals.long_grid_min_price = grid_parameters.get("grid_min_price")
        futures_globals.long_grid_max_price = grid_parameters.get("grid_max_price")
        futures_globals.long_grid_count = grid_parameters.get("grid_count")
        futures_globals.long_grid_move_direction = grid_parameters.get("grid_move_direction")
        futures_globals.long_grid_move_count = grid_parameters.get("grid_move_count")
        futures_globals.long_grid_prices = futures_globals.grid_prices
        futures_globals.long_grid_prices_ratio = futures_globals.grid_prices_ratio

        futures_globals.short_grid_min_price = grid_parameters.get("grid_min_price")
        futures_globals.short_grid_max_price = grid_parameters.get("grid_max_price")
        futures_globals.short_grid_count = grid_parameters.get("grid_count")
        futures_globals.short_grid_move_direction = grid_parameters.get("grid_move_direction")
        futures_globals.short_grid_move_count = grid_parameters.get("grid_move_count")
        futures_globals.short_grid_prices = futures_globals.grid_prices
        futures_globals.short_rid_prices_ratio = futures_globals.grid_prices_ratio


        # **是幂运算的符号 幂运算的优先级比乘除高
        levels = 4
        futures_globals.levels = levels

        """委托价格只有在以限价单进行平仓的时候才有效，如果是以市价单进行平仓，那么当达到触发价格后就会以最优市价进行平仓操作 """
        # 止盈触发价格
        # futures_globals.take_profit_trigger_price = GeneralUtils.decimal_round(
        #     (futures_globals.grid_max_price * futures_globals.grid_prices_ratio),
        #     futures_globals.price_precision)

        # 止盈委托价格
        futures_globals.take_profit_order_price = GeneralUtils.decimal_round(
            (futures_globals.grid_max_price * futures_globals.grid_prices_ratio ** levels),
            futures_globals.price_precision)

        # futures_globals.take_profit_order_price = Decimal(178)

        # 止损触发价格
        # futures_globals.stop_loss_trigger_price = GeneralUtils.decimal_round(
        #     (futures_globals.grid_min_price / futures_globals.grid_prices_ratio),
        #     futures_globals.price_precision)
        # 止损委托价格
        futures_globals.stop_loss_order_price = GeneralUtils.decimal_round(
            (futures_globals.grid_min_price / futures_globals.grid_prices_ratio ** levels),
            futures_globals.price_precision)
        # futures_globals.stop_loss_order_price = Decimal(90)

        # 2️⃣ 更新新副本的值（futures_globals 计算结果）
        new_grid_parameters["grid_prices"] = futures_globals.grid_prices
        new_grid_parameters["grid_prices_ratio"] = futures_globals.grid_prices_ratio
        new_grid_parameters["timestamp"] = datetime.now().isoformat()  # UTC时间，也可用本地时间 datetime.now().isoformat()

        # 3️⃣ 转换为 JSON
        grid_json = JsonUtils.grid_params_to_json(new_grid_parameters)
        return grid_json

    def check_investment_amount(self,all_coins_list,available_balances,strategy_params):
        # 检查并获取基础货币可用余额
        fee_coin = "BNB"
        if fee_coin in all_coins_list:
            fee_coin_available = available_balances[fee_coin]
            # 获取当前手续费币种的账户余额
            futures_globals.fee_balance = fee_coin_available
            futures_globals.init_fee_balance = fee_coin_available
            # 获取初始BNB的价格
            futures_globals.init_fee_coin_price = ClientUtils.update_market_price( "BNBUSDT")
            logger.info(f"手续费币种货币 {fee_coin} 可用余额: {fee_coin_available}")
        else:
            fee_coin_available = None
            # futures_globals.fee_balance = futures_globals.base_coin_investment
            # futures_globals.init_fee_balance = futures_globals.base_coin_investment
            logger.info(f"手续费货币 {fee_coin} 不存在于账户余额中")

        # 检查并获取基础货币可用余额
        if futures_globals.base_coin in all_coins_list:
            base_available = available_balances[futures_globals.base_coin]
            if base_available < futures_globals.base_coin_investment :
                logger.info(f"策略参数 -- base_coin_investment 不合理，"
                            f"当前账户可用余额 {base_available} "
                            f"小于预期投资额 {futures_globals.base_coin_investment}")
                sys.exit(1)  # 非零状态码表示异常退出

            futures_globals.base_coin_balance = base_available
            futures_globals.init_base_coin_balance = base_available

            logger.info(f"基础货币 {futures_globals.base_coin} 可用余额: {base_available}")
        else:
            logger.info(f"基础货币 {futures_globals.base_coin} 不存在于账户余额中")
            raise ValueError(f"基础货币 {futures_globals.base_coin} 不存在于账户余额中")

        if futures_globals.trade_coin in all_coins_list:
            trade_available = available_balances[futures_globals.trade_coin]
            if trade_available < futures_globals.trade_coin_investment:
                logger.info(f"策略参数 -- trade_coin_investment 不合理，"
                            f"当前账户可用余额 {trade_available} "
                            f"小于预期投资额 {futures_globals.trade_coin_investment}")
                sys.exit(1)  # 非零状态码表示异常退出

            futures_globals.trade_coin_balance = trade_available
            futures_globals.init_trade_coin_balance = trade_available
            # 获取当前交易币的价格
            futures_globals.init_trade_coin_price = ClientUtils.update_market_price(futures_globals.symbol)
            logger.info(f"交易货币 {futures_globals.trade_coin} 可用余额: {trade_available}")

        else:
            logger.info(f"交易货币 {futures_globals.trade_coin} 不存在于账户余额中")
            # raise ValueError(f"交易货币 {futures_globals.trade_coin} 不存在于账户余额中")

        init_investment_amount = Decimal(futures_globals.base_coin_investment + futures_globals.trade_coin_investment * futures_globals.init_trade_coin_price)
        self.account_asset_dao.add( strategy_uid=futures_globals.current_strategy_uid,
                                    account_name=futures_globals.account_name,
                                    base_coin=futures_globals.base_coin,
                                    base_coin_balance=futures_globals.init_base_coin_balance,
                                    init_base_coin_balance=futures_globals.init_base_coin_balance,
                                    base_coin_investment=futures_globals.base_coin_investment,
                                    init_base_coin_investment=futures_globals.base_coin_investment,
                                    init_base_coin_price = 1,# 当以币本位进行交易时，应该记录价格，现在U本位先设置成1好了
                                    trade_coin=futures_globals.trade_coin,
                                    trade_coin_balance=futures_globals.init_trade_coin_balance,
                                    init_trade_coin_balance=futures_globals.init_trade_coin_balance,
                                    trade_coin_investment=futures_globals.trade_coin_investment,
                                    init_trade_coin_investment=futures_globals.trade_coin_investment,
                                    init_trade_coin_price=futures_globals.init_trade_coin_price,
                                    fee_coin = fee_coin,
                                    fee_balance = futures_globals.fee_balance,
                                    init_fee_balance=futures_globals.init_fee_balance,
                                    init_fee_coin_price=futures_globals.init_fee_coin_price,
                                    investment_amount=init_investment_amount
                                   )


    def init_rules_param(self,rules):

        # 数量规则（针对交易币种，如 SOL）
        lot_size = rules['lot_size']
        futures_globals.min_qty = lot_size['min_qty'].normalize()  # 最小交易数量
        futures_globals.max_qty = lot_size['max_qty'].normalize()  # 最大交易数量
        futures_globals.step_size = lot_size['step_size'].normalize()  # 数量步长（精度）

        logger.info(f"针对交易币种数量规则：(比如：CRV)")
        logger.info(f"  min_qty = {futures_globals.min_qty} (最小交易数量)")
        logger.info(f"  max_qty = {futures_globals.max_qty} (最大交易数量)")
        logger.info(f"  step_size = {futures_globals.step_size} (数量步长)")

        # 价格规则（针对计价币种，如 USDT）
        price_filter = rules['price_filter']
        futures_globals.min_price = price_filter['min_price'].normalize()  # 最小单价
        futures_globals.max_price = price_filter['max_price'].normalize()  # 最大单价
        futures_globals.tick_size = price_filter['tick_size'].normalize()  # 价格步长（精度）

        logger.info(f"针对计价币种数量规则：(比如：CSDT)")
        logger.info(f"  min_price = {futures_globals.min_price:f} (最小单价)")
        logger.info(f"  max_price = {futures_globals.max_price} (最大单价)")
        logger.info(f"  tick_size = {futures_globals.tick_size:f} (价格步长)")

        # 最小交易金额（如 10 USDT）
        futures_globals.min_notional = rules['min_notional'].normalize()

        logger.info(f"  min_notional = {futures_globals.min_notional} (最小交易金额)")

        # 先计算交易币种所需的精度长度
        futures_globals.quantity_precision = GeneralUtils.get_decimal_places(futures_globals.step_size)
        futures_globals.price_precision = GeneralUtils.get_decimal_places(futures_globals.tick_size)
        logger.info(f"  quantity_precision = {futures_globals.quantity_precision} (交易币数量精度)")
        logger.info(f"  price_precision = {futures_globals.price_precision} (交易币价格精度)")
