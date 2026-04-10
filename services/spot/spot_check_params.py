import copy
import sys
import time,random
from decimal import Decimal

from repositories.account_asset_dao import AccountAssetDAO
from repositories.strategy_parameter_dao import StrategyParameterDAO
from services.account_manager import AccountManager
from services.investment_manager import InvestmentManager

from utils.client_utils import ClientUtils
from utils.general_utils import GeneralUtils
from utils.json_utils import JsonUtils
from utils.logger import logger
from config import spot_globals
from datetime import datetime

from utils.task_registry_utils import TaskRegistry


class SpotCheckParams:
    
    def __init__(self):
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.account_asset_dao = AccountAssetDAO()
        self.investment_manager = InvestmentManager()
        self.account_manager = AccountManager()
    
    def generate_strategy_uid(self):
        ts = int(time.time() * 1000)
        rand = random.randint(1000, 9999)
        return f"S{ts}{rand}"  # S+毫秒时间戳+4位随机数
    
    async def check_params(self,strategy_params):
        # 策略名称
        strategy_name = strategy_params.get("strategy_name")
        spot_globals.current_strategy_uid = self.generate_strategy_uid()
        spot_globals.current_strategy_name = strategy_name
        # 注册任务，为了重启任务
        spot_globals.task_registry = TaskRegistry()
        
        try:
            # 账户名称
            spot_globals.account_name = strategy_params.get("account_name")
            spot_globals.base_coin = strategy_params.get("base_coin")
            spot_globals.trade_coin = strategy_params.get("trade_coin")
            spot_globals.symbol = strategy_params.get("symbol")
            spot_globals.each_buy_amount = strategy_params.get("each_buy_amount")
            spot_globals.trigger_price = strategy_params.get("trigger_price")
            spot_globals.base_coin_investment = strategy_params.get("base_coin_investment")
            spot_globals.trade_coin_investment = strategy_params.get("trade_coin_investment")
            spot_globals.init_base_coin_investment = strategy_params.get("base_coin_investment")
            spot_globals.init_trade_coin_investment = strategy_params.get("trade_coin_investment")
            # 是否启用动态网格调整
            spot_globals.is_enable_dynamic = strategy_params.get("is_enable_dynamic",True)

            # 输入账号名，初始化客户端
            spot_globals.client = self.account_manager.init_client(spot_globals.account_name, strategy_name)

            # 获取交易对的交易规则 比如：SOLUSDT
            rules = ClientUtils.get_trading_rules(spot_globals.symbol)
            if not rules:
                logger.error("❌ 获取规则失败，无法继续下单")
                raise ValueError("Invalid trading rules")
            else:
                logger.info(f"✅ 获取到交易对 {spot_globals.symbol} 的完整信息：")

            # 将余额字典里的数据转换成字符串格式的，方便存储到json格式的字段
            symbol_order_rules = JsonUtils.rules_to_json(rules)
            # 初始化交易规则的全局变量
            self.init_rules_param(rules)
            
            # 网格参数处理
            grid_json = self.grid_parameters_handle(strategy_params)
            spot_globals.grid_parameters_history.append(grid_json)

            # 获取当前账户可用资产
            account_balance_data = self.account_manager.get_spot_account_balance()
            # 获取当前账户可用资产币种
            all_coins_list = list(account_balance_data.keys())
            logger.info(f"账户持有的所有币种:{all_coins_list}")

            # 控制台打印资产
            self.account_manager.print_account_balance(spot_globals.client)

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
            self.strategy_parameter_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                            strategy_name=strategy_name,
                                            account_name=spot_globals.account_name,
                                            base_coin=spot_globals.base_coin,
                                            trade_coin=spot_globals.trade_coin,
                                            symbol=spot_globals.symbol,
                                            each_buy_amount=spot_globals.each_buy_amount,
                                            trigger_price=spot_globals.trigger_price,
                                            grid_parameters=spot_globals.grid_parameters_history,
                                            initial_assets=initial_assets,
                                            symbol_order_rules=symbol_order_rules,
                                            init_base_coin_investment=spot_globals.base_coin_investment,
                                            init_trade_coin_investment=spot_globals.trade_coin_investment,
                                            status="running")

            return spot_globals.current_strategy_uid
        except Exception as e:
            logger.info(e)
            sys.exit(1)  # 非零状态码表示异常退出

    

    def grid_parameters_handle(self, strategy_params):
        grid_parameters = strategy_params.get("grid_parameters")
        # 1️⃣ 复制一份，不影响原参数
        new_grid_parameters = copy.deepcopy(grid_parameters)

        spot_globals.grid_min_price = grid_parameters.get("grid_min_price")
        spot_globals.grid_max_price = grid_parameters.get("grid_max_price")
        spot_globals.grid_count = grid_parameters.get("grid_count")
        spot_globals.grid_prices = grid_parameters.get("grid_prices")
        spot_globals.grid_prices_ratio = grid_parameters.get("grid_prices_ratio")
        spot_globals.grid_move_direction = grid_parameters.get("grid_move_direction")
        spot_globals.grid_move_count = grid_parameters.get("grid_move_count")

        spot_globals.grid_prices, spot_globals.grid_prices_ratio = self.investment_manager.calculate_grid_prices_arithmetic(
            spot_globals.grid_min_price,
            spot_globals.grid_max_price,
            spot_globals.grid_count,
            spot_globals.tick_size
        )

        # 2️⃣ 更新新副本的值（spot_globals 计算结果）
        new_grid_parameters["grid_prices"] = spot_globals.grid_prices
        new_grid_parameters["grid_prices_ratio"] = spot_globals.grid_prices_ratio
        new_grid_parameters["timestamp"] = datetime.now().isoformat()  # UTC时间，也可用本地时间 datetime.now().isoformat()

        # 3️⃣ 转换为 JSON
        grid_json = JsonUtils.grid_params_to_json(new_grid_parameters)
        return grid_json

    def check_investment_amount(self, all_coins_list, available_balances, strategy_params):
        # 检查并获取基础货币可用余额
        fee_coin = "BNB"
        if fee_coin in all_coins_list:
            fee_coin_available = available_balances[fee_coin]
            # 获取当前手续费币种的账户余额
            spot_globals.fee_balance = fee_coin_available
            spot_globals.init_fee_balance = fee_coin_available
            # 获取初始BNB的价格
            spot_globals.init_fee_coin_price = ClientUtils.update_market_price("BNBUSDT")
            logger.info(f"手续费币种货币 {fee_coin} 可用余额: {fee_coin_available}")
        else:
            logger.info(f"手续费货币 {fee_coin} 不存在于账户余额中")

        # 检查并获取基础货币可用余额
        if spot_globals.base_coin in all_coins_list:
            base_available = available_balances[spot_globals.base_coin]
            if base_available < spot_globals.base_coin_investment:
                logger.info(f"策略参数 -- base_coin_investment 不合理，"
                            f"当前账户可用余额 {base_available} "
                            f"小于预期投资额 {spot_globals.base_coin_investment}")
                # sys.exit(1)  # 非零状态码表示异常退出

            spot_globals.base_coin_balance = base_available
            spot_globals.init_base_coin_balance = base_available

            logger.info(f"基础货币 {spot_globals.base_coin} 可用余额: {base_available}")
        else:
            logger.info(f"基础货币 {spot_globals.base_coin} 不存在于账户余额中")
            raise ValueError(f"基础货币 {spot_globals.base_coin} 不存在于账户余额中")

        if spot_globals.trade_coin in all_coins_list:
            trade_available = available_balances[spot_globals.trade_coin]
            if trade_available < spot_globals.trade_coin_investment:
                logger.info(f"策略参数 -- trade_coin_investment 不合理，"
                            f"当前账户可用余额 {trade_available} "
                            f"小于预期投资额 {spot_globals.trade_coin_investment}")
                # sys.exit(1)  # 非零状态码表示异常退出

            spot_globals.trade_coin_balance = trade_available
            spot_globals.init_trade_coin_balance = trade_available
            # 获取当前交易币的价格
            spot_globals.init_trade_coin_price = ClientUtils.update_market_price(spot_globals.symbol)
            logger.info(f"交易货币 {spot_globals.trade_coin} 可用余额: {trade_available}")

        else:
            logger.info(f"交易货币 {spot_globals.trade_coin} 不存在于账户余额中")


        init_investment_amount = Decimal(
            spot_globals.base_coin_investment + spot_globals.trade_coin_investment * spot_globals.init_trade_coin_price)
        self.account_asset_dao.add(strategy_uid=spot_globals.current_strategy_uid,
                                   account_name=spot_globals.account_name,
                                   base_coin=spot_globals.base_coin,
                                   base_coin_balance=spot_globals.init_base_coin_balance,
                                   init_base_coin_balance=spot_globals.init_base_coin_balance,
                                   base_coin_investment=strategy_params.get("base_coin_investment"),
                                   init_base_coin_investment=strategy_params.get("base_coin_investment"),
                                   init_base_coin_price=0,  # 当以币本位进行交易时，应该记录价格，现在U本位先设置成0好了
                                   trade_coin=spot_globals.trade_coin,
                                   trade_coin_balance=spot_globals.init_trade_coin_balance,
                                   init_trade_coin_balance=spot_globals.init_trade_coin_balance,
                                   trade_coin_investment=strategy_params.get("trade_coin_investment"),
                                   init_trade_coin_investment=strategy_params.get("trade_coin_investment"),
                                   init_trade_coin_price=spot_globals.init_trade_coin_price,
                                   fee_coin=fee_coin,
                                   fee_balance=spot_globals.fee_balance,
                                   init_fee_balance=spot_globals.init_fee_balance,
                                   init_fee_coin_price=spot_globals.init_fee_coin_price,
                                   investment_amount=init_investment_amount
                                   )



    def init_rules_param(self, rules):

        # 数量规则（针对交易币种，如 SOL）
        lot_size = rules['lot_size']
        spot_globals.min_qty = lot_size['min_qty'].normalize()  # 最小交易数量
        spot_globals.max_qty = lot_size['max_qty'].normalize()  # 最大交易数量
        spot_globals.step_size = lot_size['step_size'].normalize()  # 数量步长（精度）

        logger.info(f"针对交易币种数量规则：(比如：CRV)")
        logger.info(f"  min_qty = {spot_globals.min_qty} (最小交易数量)")
        logger.info(f"  max_qty = {spot_globals.max_qty} (最大交易数量)")
        logger.info(f"  step_size = {spot_globals.step_size} (数量步长)")

        # 价格规则（针对计价币种，如 USDT）
        price_filter = rules['price_filter']
        spot_globals.min_price = price_filter['min_price'].normalize()  # 最小单价
        spot_globals.max_price = price_filter['max_price'].normalize()  # 最大单价
        spot_globals.tick_size = price_filter['tick_size'].normalize()  # 价格步长（精度）

        logger.info(f"针对计价币种数量规则：(比如：CSDT)")
        logger.info(f"  min_price = {spot_globals.min_price:f} (最小单价)")
        logger.info(f"  max_price = {spot_globals.max_price} (最大单价)")
        logger.info(f"  tick_size = {spot_globals.tick_size:f} (价格步长)")

        # 最小交易金额（如 10 USDT）
        spot_globals.min_notional = rules['min_notional'].normalize()

        logger.info(f"  min_notional = {spot_globals.min_notional} (最小交易金额)")

        # 先计算交易币种所需的精度长度
        # spot_globals.price_places = GeneralUtils.get_decimal_places(spot_globals.step_size)
        spot_globals.quantity_precision = GeneralUtils.get_decimal_places(spot_globals.step_size)
        spot_globals.price_precision = GeneralUtils.get_decimal_places(spot_globals.tick_size)
        logger.info(f"  quantity_precision = {spot_globals.quantity_precision} (交易币数量精度)")
        logger.info(f"  price_precision = {spot_globals.price_precision} (交易币价格精度)")


 