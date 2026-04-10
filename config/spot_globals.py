from decimal import Decimal

# 任务注册
task_registry = None
# 连接币安的实例对象
client = None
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

# 网格上每个价格点投入多少基础货币
each_buy_amount = Decimal("0")
# 网格触发价格
trigger_price = Decimal("0")
# 网格价格历史记录
grid_parameters_history = []


# 交易对的交易规则
min_qty = Decimal("0")
max_qty = Decimal("0")
step_size = Decimal("0")

min_price = Decimal("0")
max_price = Decimal("0")
tick_size = Decimal("0")

min_notional = Decimal("0")

# 交易币数量精度
quantity_precision = 3
# 交易币价格精度
price_precision = 2


# 基础币的初始投资额
base_coin_investment = Decimal("0")
# 初始基础币的初始投资额
init_base_coin_investment = Decimal("0")
# 基础币余额
base_coin_balance = Decimal("0")
# 初始基础币余额
init_base_coin_balance = Decimal("0")

# 交易币的初始投资额
trade_coin_investment = Decimal("0")
# 初始交易币的初始投资额
init_trade_coin_investment = Decimal("0")
# 初始交易币价格
init_trade_coin_price = Decimal("0")
# 初始交易币余额
init_trade_coin_balance = Decimal("0")
# 交易币余额
trade_coin_balance = Decimal("0")

# 手续费币种余额
fee_balance = Decimal("0")
# 初始手续费币种余额
init_fee_balance = Decimal("0")
# 初始手续费币种价格
init_fee_coin_price = Decimal("0")
# 总手续费
total_fees = Decimal("0")
# 总手续费的usdt价值
total_used_fee_value_usdt = Decimal("0")

# 是否让网格上下移动
is_enable_dynamic = None

# 网格价格等比系数
grid_prices_ratio = Decimal("0")
# 网格最低价格
grid_min_price = Decimal("0")
# 网格最高价格
grid_max_price = Decimal("0")
# 网格总数
grid_count = Decimal("0")
# 网格价格点的价格
grid_prices = []
# 网格移动次数
grid_move_count = 0



# 活跃订单
active_orders = {}

