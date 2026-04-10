import decimal
from decimal import Decimal

from binance.cm_futures import CMFutures
from binance.spot import Spot
from binance.um_futures import UMFutures

from repositories.account_dao import AccountDAO
from utils.client_utils import ClientUtils
from utils.logger import logger
from api.context.coin_futures_context import CoinFuturesContext
from api.web_schemas.BaseStrategyConfig import BaseStrategyConfig
from utils.enums import *
from utils.general_utils import GeneralUtils

class GridStrategyAdapter:

    def __init__(self,ctx):
        self.ctx = ctx


    def creat_client(self,accounts_name,strategy_name):
        account_dao = AccountDAO()
        account = account_dao.get_account_by_name(accounts_name)
        # account_api_key = account.api_key
        # account_api_secret = account.api_secret
        if strategy_name == "futures_grid_trading":
            client = UMFutures(key=account.api_key, secret=account.api_secret)
        elif strategy_name == "grid_trading":
            client = Spot(api_key=account.api_key, api_secret=account.api_secret)
        elif strategy_name == "coin_futures_grid_trading":
            client = CMFutures(key=account.api_key, secret=account.api_secret)
        else:
            client = Spot(api_key=account.api_key, api_secret=account.api_secret)
        return client




    def to_internal_config(self,req: BaseStrategyConfig) -> CoinFuturesContext:
        """
        核心方法：将前端传来的 DTO 转换为 内部业务对象
        """
        # coin_futures_context = CoinFuturesContext()

        # 字段映射和单位转换
        self.ctx.current_strategy_uid = req.strategyId # 策略id
        self.ctx.current_strategy_name = req.strategyName # 策略名字
        self.ctx.account_name = req.accountName # 账户名
        self.ctx.symbol = req.symbol        # 交易对
        self.ctx.margin_type = req.marginType # 保证金类型 全仓:"CROSS" ,逐仓: "ISOLATED"
        self.ctx.leverage = req.leverage  # 杠杆倍数
        self.ctx.position_mode = req.positionMode # 仓位模式
        self.ctx.position_side = req.direction # 仓位方向
        self.ctx.grid_mode = req.gridMode       # 网格模式，等差还是等比
        self.ctx.grid_count = req.gridCount     # 网格总数
        self.ctx.grid_max_price = Decimal(req.priceUpper)   # 网格最大价格
        self.ctx.grid_min_price = Decimal(req.priceLower)    # 网格最小价格
        self.ctx.quantity_mode = req.quantityMode  # 网格交易数量模式 要能统一一个数量，也能接受动态增减数量
        self.ctx.base_quantity = req.baseQuantity  # 每个价格点交易数量


        self.ctx.trigger_price = req.triggerPrice # 网格触发价格
        self.ctx.take_profit_order_price = req.takeProfitPrice # 网格止盈价
        self.ctx.stop_loss_order_price = req.stopLossPrice # 网格止损价

        symbol = req.symbol

        if symbol.endswith("USD_PERP"):
            # --- 币本位永续 (COIN-M) ---
            self.ctx.trade_coin = symbol[:-8]  # "SOLUSD_PERP" -> "SOL"
            self.ctx.base_coin = self.ctx.trade_coin

        elif symbol.endswith("USDT"):
            # --- U本位/现货 USDT ---
            self.ctx.trade_coin = symbol[:-4]  # "SOLUSDT" -> "SOL"
            self.ctx.base_coin = "USDT"

        elif symbol.endswith("USDC"):
            # --- U本位/现货 USDC ---
            self.ctx.trade_coin = symbol[:-4]  # "SOLUSDC" -> "SOL"
            self.ctx.base_coin = "USDC"

        elif symbol.endswith("FDUSD"):
            # --- 现货/U本位 FDUSD (币安主力) ---
            self.ctx.trade_coin = symbol[:-5]  # "SOLFDUSD" -> "SOL"
            self.ctx.base_coin = "FDUSD"

        else:
            # --- 兜底逻辑：处理 BTC/ETH 计价的现货 (如 SOLBTC) ---
            # 如果不是上述主流稳定币，通常最后 3 位是计价币 (BTC/ETH/BNB/EUR)
            self.ctx.trade_coin = symbol[:-3]
            self.ctx.base_coin = symbol[-3:]

        self.ctx.base_coin_investment = req.investment  # 初始投资额
        self.ctx.trade_coin_investment = Decimal(0)  # 合约张数，初始为 0

        self.ctx = self.allocate_investment(self.ctx)
        

        return self.ctx

    # 分配投资额
    @staticmethod
    def allocate_investment(self):
        # 分配仓位资金
        temp_position_mode = self.ctx.position_mode
        temp_base_coin_investment = self.ctx.base_coin_investment
        temp_position_side = self.ctx.position_side


        half_investment = GeneralUtils.decimal_round(
            (temp_base_coin_investment / Decimal("2")),
            self.ctx.price_precision,
            decimal.ROUND_HALF_UP
        )
        remaining_investment = Decimal(temp_base_coin_investment - half_investment)
        # self.ctx.client = ClientUtils.create_client()
        account_api_key = ""
        account_api_secret = ""

        self.ctx.client = CMFutures(key=account_api_key, secret=account_api_secret)

        if temp_position_mode in POSITION_MODE_HEDGE:


            # 查询账号状态,应提前设置为双向模式,不然不能对冲
            info = self.ctx.client.get_position_mode()
            # print(info)
            # Hedge mode = dualSidePosition = true
            # One-way mode = dualSidePosition = false
            is_hedge = info.get("dualSidePosition")
            if not is_hedge:
                self.ctx.client.change_position_mode(dualSidePosition="true")

            self.ctx.long_base_coin_investment = half_investment
            self.ctx.init_long_base_coin_investment = half_investment
            self.ctx.short_base_coin_investment = remaining_investment
            self.ctx.init_short_base_coin_investment = remaining_investment
            self.ctx.long_trade_coin_investment = Decimal("0")
            self.ctx.init_long_trade_coin_investment = Decimal("0")
            self.ctx.short_trade_coin_investment = Decimal("0")
            self.ctx.init_short_trade_coin_investment = Decimal("0")

        elif temp_position_mode in POSITION_MODE_SINGLE and temp_position_side == POSITION_SIDE_LONG:

            # 输入账号名，初始化客户端
            # coin_futures_context.client = self.account_manager.init_client(coin_futures_context.account_name,
            #                                                                strategy_name)
            # 查询账号状态,应提前设置为双向模式,不然不能对冲
            info = self.ctx.client.get_position_mode()
            # print(info)
            if info.get("dualSidePosition") is True:
                self.ctx.client.change_position_mode(dualSidePosition="false")
                logger.info("已切换到单向模式")
            else:
                logger.info("本来就是单向模式")

            self.ctx.long_base_coin_investment = temp_base_coin_investment
            self.ctx.init_long_base_coin_investment = temp_base_coin_investment
            self.ctx.short_base_coin_investment = Decimal("0")
            self.ctx.init_short_base_coin_investment = Decimal("0")
            self.ctx.long_trade_coin_investment = Decimal("0")
            self.ctx.init_long_trade_coin_investment = Decimal("0")
            self.ctx.short_trade_coin_investment = Decimal("0")
            self.ctx.init_short_trade_coin_investment = Decimal("0")

        elif temp_position_mode in POSITION_MODE_SINGLE and temp_position_side == POSITION_SIDE_SHORT:
            # 输入账号名，初始化客户端
            # coin_futures_context.client = self.account_manager.init_client(coin_futures_context.account_name,
            #                                                                strategy_name)
            # 查询账号状态,应提前设置为双向模式,不然不能对冲
            info = self.ctx.client.get_position_mode()
            # print(info)
            if info.get("dualSidePosition") is True:
                self.ctx.client.change_position_mode(dualSidePosition="false")
                logger.info("已切换到单向模式")
            else:
                logger.info("本来就是单向模式")

            self.ctx.long_base_coin_investment = Decimal("0")
            self.ctx.init_long_base_coin_investment = Decimal("0")
            self.ctx.short_base_coin_investment = temp_base_coin_investment
            self.ctx.init_short_base_coin_investment = temp_base_coin_investment
            self.ctx.long_trade_coin_investment = Decimal("0")
            self.ctx.init_long_trade_coin_investment = Decimal("0")
            self.ctx.short_trade_coin_investment = Decimal("0")
            self.ctx.init_short_trade_coin_investment = Decimal("0")

        else:
            pass

        return self.ctx


        
