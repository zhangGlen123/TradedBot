from decimal import Decimal
import asyncio
from datetime import datetime
from utils.logger import logger


class CoinFuturesContext:
    """
    策略上下文类：
    每个实例代表一个独立运行的策略（比如 SOLUSDT 策略或 BTCUSDT 策略）。
    它替代了原来的 coin_futures_globals.py。
    """

    def __init__(self):
        
        # 任务注册
        self.task_registry = None

        # --- 1. 锁 (用于保证资产更新的安全) ---
        self.lock = asyncio.Lock()
  
        # 连接币安的实例对象
        self.client = None
        # 策略启动时间（或者是仓位开仓时间）
        self.start_time = None
  
        # 账户名称
        self.account_name = None
        self.account_api_key = None
        self.account_api_secret = None

        # 当前执行策略的uid
        self.strategy_uid = None
        # 当前执行策略名称
        self.strategy_name = None
        # 当前执行策略的记录对象
        self.strategy_record = None

        # 交易大类，现货还是期货
        self.trade_category = None
        # 期货类型
        self.futures_type = None

        # 保证金模式 判断是全仓还是逐仓
        self.margin_mode = None
        # 判断是全仓还是逐仓
        # self.margin_type = None

        # 交易对 （如：SOLUSDT）
        self.symbol = None
        # 标的交易对
        self.pair = None
        # 基础币 被交易的标的
        self.base_asset = None  # 原self.trade_coin 交易币种（如：SOL）
        # 计价币/报价币 支付用货币
        self.quote_asset = None # 原self.base_coin 用来购买交易币的基础货币币种 （如：USDT）

        self.base_balance = None          # 现货:持有SOL数量 期货：永远0（不用）
        self.quote_balance = Decimal("0") # 现货: USDT余额 期货：保证金余额

        self.base_position = None # 期货多了一个概念 现货:相当于base_balance 期货: 持仓数量（正多负空）

        self.net_base = self.base_balance + self.base_position

        # ===== 静态统计（永远不变）=====
        self.initial_base = Decimal("0")
        self.initial_quote = Decimal("0")

        self.strategy_budget = 2000
        self.strategy_equity = 2000

        # 多头仓位唯一id
        self.position_id = None

        # 仓位模式，单向还是对冲
        self.position_mode = None
        # 仓位方向，只有是单向模式的时候才用的到
        self.position_side = None

        # 杠杆倍数
        self.leverage = None

        # 网格触发价格
        self.trigger_price = Decimal("0")

        # 初始交易币价格
        self.init_trade_coin_price = Decimal("0")

        self.fee_balance = Decimal("0")
        self.init_fee_balance = Decimal("0")
        self.init_fee_coin_price = Decimal("0")
        self.total_fees = Decimal("0")
        self.total_used_fee_value_usdt = Decimal("0")


        # 网格上每个价格点投入多少基础货币
        self.each_buy_amount = Decimal("0")
        # 网格上每个价格点交易多少交易币
        self.each_trade_quantity = Decimal("0")



        # 网格交易数量模式，统一数量 or 动态增减
        self.quantity_mode = None
        # 每个价格点交易数量 也是动态增减的基础值
        self.base_quantity: int

        # 网格模式，等差还是等比
        self.grid_mode = ""
        # 网格参数历史记录
        self.grid_parameters_history = []
        # 网格最低价格
        self.grid_min_price = Decimal("0")
        # 网格最高价格
        self.grid_max_price = Decimal("0")
        # 网格总数
        self.grid_count = Decimal("0")
        # 网格价格点的价格
        self.grid_prices = []
        # 网格价格点的数量
        self.grid_qtys = []
        # 网格价格和数量的键值对
        self.grid_map = None
        # 网格价格等比系数
        self.grid_prices_ratio = Decimal("0")
        # 网格价格等差步长
        self.grid_prices_step_size = Decimal("0")

        # 网格移动次数
        self.grid_move_count = 0
        # 网格移动方向
        self.grid_move_direction = None

        # 网格参数历史记录
        self.long_grid_parameters_history = []
        # 网格最低价格
        self.long_grid_min_price = Decimal("0")
        # 网格最高价格
        self.long_grid_max_price = Decimal("0")
        # 网格总数
        self.long_grid_count = Decimal("0")
        # 网格价格点的价格
        self.long_grid_prices = []
        # 网格价格等比系数
        self.long_grid_prices_ratio = Decimal("0")
        # 网格移动次数 应该根据方向来
        self.long_grid_move_count = 0
        # 网格移动方向
        self.long_grid_move_direction = None

        # 网格参数历史记录
        self.short_grid_parameters_history = []
        # 网格最低价格
        self.short_grid_min_price = Decimal("0")
        # 网格最高价格
        self.short_grid_max_price = Decimal("0")
        # 网格总数
        self.short_grid_count = Decimal("0")
        # 网格价格点的价格
        self.short_grid_prices = []
        # 网格价格等比系数
        self.short_grid_prices_ratio = Decimal("0")
        # 网格移动次数
        self.short_grid_move_count = 0
        # 网格移动方向
        self.short_grid_move_direction = None

        # 交易币数量精度
        self.quantity_precision = Decimal("0")
        # 交易币价格精度
        self.price_precision = Decimal("0")

        # 交易对的交易规则
        self.min_qty = Decimal("0")
        self.max_qty = Decimal("0")
        self.step_size = Decimal("0")

        self.min_price = Decimal("0")
        self.max_price = Decimal("0")
        self.tick_size = Decimal("0")

        self.min_notional = Decimal("0")
        # 币本位合约每张最小面值
        self.contract_size = 0

        # 多头仓位的活跃订单
        self.long_active_orders = {}
        # 空头舱位的活跃订单
        self.short_active_orders = {}

        # 止盈触发价格
        self.take_profit_trigger_price = Decimal("0")
        # 止盈委托价格
        self.take_profit_order_price = Decimal("0")
        # 止损触发价格
        self.stop_loss_trigger_price = Decimal("0")
        # 止损委托价格
        self.stop_loss_order_price = Decimal("0")

        self.long_position_trailing_up = True
        self.long_position_trailing_down = True
        self.short_position_trailing_up = True
        self.short_position_trailing_down = True

