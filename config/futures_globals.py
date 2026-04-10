# 全局变量文件
from decimal import Decimal

# 连接币安的实例对象
client = None
# 任务注册
task_registry = None

# 账户名称
account_name =None
account_api_key = None
account_api_secret = None

# 当前执行策略的uid
current_strategy_uid = None
# 当前执行策略的记录对象
current_strategy_record = None
# 当前执行策略名称
current_strategy_name = None


# 用来购买交易币的基础货币币种 （如：USDT）
base_coin = None
# 交易币的币种
trade_coin = None # 交易币种（如：SOL）
# 交易对 （如：SOLUSDT）
symbol = None

# 基础币的初始投资额
base_coin_investment = Decimal("0")
init_base_coin_investment = Decimal("0")

# 基础币的初始投资额
long_base_coin_investment = Decimal("0")
init_long_base_coin_investment = Decimal("0")

short_base_coin_investment = Decimal("0")
init_short_base_coin_investment = Decimal("0")


# 交易币的初始投资额
trade_coin_investment = Decimal("0")
init_trade_coin_investment = Decimal("0")

# 交易币的初始投资额
long_trade_coin_investment = Decimal("0")
init_long_trade_coin_investment = Decimal("0")

short_trade_coin_investment = Decimal("0")
init_short_trade_coin_investment = Decimal("0")

base_coin_balance = Decimal("0")
init_base_coin_balance = Decimal("0")

trade_coin_balance = Decimal("0")
init_trade_coin_balance = Decimal("0")
# 初始交易币价格
init_trade_coin_price = Decimal("0")

fee_balance = Decimal("0")
init_fee_balance = Decimal("0")
init_fee_coin_price = Decimal("0")
total_fees = Decimal("0")
total_used_fee_value_usdt = Decimal("0")



# 多头仓位唯一id
long_position_id = None
# 空头仓位唯一id
short_position_id = None


# 仓位模式，单向还是对冲
position_mode = None
# 仓位方向，只有是单向模式的时候才用的到
position_side = None
# 判断是全仓还是逐仓
margin_type = None
# 杠杆倍数
leverage = None

# 网格上每个价格点投入多少基础货币
each_buy_amount = Decimal("0")
# 网格上每个价格点交易多少交易币
each_trade_quantity = Decimal("0")

# 网格触发价格
trigger_price = Decimal("0")


# 网格参数历史记录
grid_parameters_history = []
# 网格最低价格
grid_min_price = Decimal("0")
# 网格最高价格
grid_max_price = Decimal("0")
# 网格总数
grid_count = Decimal("0")
# 网格价格点的价格
grid_prices = []
# 网格价格点的数量
grid_qtys = []
# 网格价格等比系数
grid_prices_ratio = Decimal("0")
# 网格价格等差步长
grid_prices_step_size = Decimal("0")

# 网格移动次数
grid_move_count = 0
# 网格移动方向
grid_move_direction = None


# 网格参数历史记录
long_grid_parameters_history = []
# 网格最低价格
long_grid_min_price = Decimal("0")
# 网格最高价格
# 网格最高价格
long_grid_max_price = Decimal("0")
# 网格总数
long_grid_count = Decimal("0")
# 网格价格点的价格
long_grid_prices = []
# 网格价格等比系数
long_grid_prices_ratio = Decimal("0")
# 网格移动次数 应该根据方向来
long_grid_move_count = 0
# 网格移动方向
long_grid_move_direction = None

# 网格参数历史记录
short_grid_parameters_history = []
# 网格最低价格
short_grid_min_price = Decimal("0")
# 网格最高价格
short_grid_max_price = Decimal("0")
# 网格总数
short_grid_count = Decimal("0")
# 网格价格点的价格
short_grid_prices = []
# 网格价格等比系数
short_grid_prices_ratio = Decimal("0")
# 网格移动次数
short_grid_move_count = 0
# 网格移动方向
short_grid_move_direction = None


# 交易币数量精度
quantity_precision = Decimal("0")
# 交易币价格精度
price_precision = Decimal("0")

# 交易对的交易规则
min_qty = Decimal("0")
max_qty = Decimal("0")
step_size = Decimal("0")

min_price = Decimal("0")
max_price = Decimal("0")
tick_size = Decimal("0")

min_notional = Decimal("0")

# 多头仓位的活跃订单
long_active_orders = {}
# 空头舱位的活跃订单
short_active_orders = {}

# 止盈触发价格
take_profit_trigger_price = Decimal("0")
# 止盈委托价格
take_profit_order_price = Decimal("0")
# 止损触发价格
stop_loss_trigger_price = Decimal("0")
# 止损委托价格
stop_loss_order_price = Decimal("0")

long_position_trailing_up = True
long_position_trailing_down = True
short_position_trailing_up = True
short_position_trailing_down = True


long_take_profit_order_id = None
short_take_profit_order_id = None

long_stop_loss_order_id = None
short_stop_loss_order_id = None

levels = None
