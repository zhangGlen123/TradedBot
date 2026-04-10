from decimal import Decimal

from fastapi import APIRouter, Body
from utils.logger import logger
from config.coin_futures_globals import  position_side
from services.account_manager import AccountManager
from services.coin_futures_api.api_client_utils import ApiClientUtils
from services.coin_futures_api.api_grid_params import GridParams

router = APIRouter()
@router.get("/hello_world")
async def print_hello():
    print("========= 收到请求：Hello World =========")
    return {"status": "success", "message": "Hello World from Controller"}

@router.get("/get_account_assets")
async def get_account_assets(account_name: str, tradeCategory: str, futuresType: str = None):
    try:
        # 1. 创建客户端
        api_utils = ApiClientUtils()
        client = api_utils.new_client(account_name, tradeCategory, futuresType)

        # 2. 获取余额逻辑
        # account_manager = AccountManager()
        assets = api_utils.get_balances(client, tradeCategory, futuresType)

        # 3. 返回给前端
        return {
            "code": 200,
            "msg": "success",
            "data": assets  # 这是一个列表，前端可以直接 v-for 循环
        }
    except Exception as e:
        logger.error(f"获取资产失败: {str(e)}")
        return {
            "code": 500,
            "msg": f"获取资产失败: {str(e)}",
            "data": []
        }


@router.get("/get_symbols")
async def get_symbols(account_name: str, tradeCategory: str, futuresType: str = None):
    try:
        # 1. 创建客户端
        api_utils = ApiClientUtils()
        client = api_utils.new_client(account_name, tradeCategory, futuresType)

        # 2. 获取交易对
        symbols = api_utils.get_all_trading_symbols(client)

        # ✅ 必须有 return 语句，否则前端收不到数据
        return {
            "code": 200,
            "msg": "success",
            "data": symbols
        }
    except Exception as e:
        logger.error(f"接口获取交易对失败: {e}")
        return {
            "code": 500,
            "msg": str(e),
            "data": []
        }


@router.get("/get_symbol_price")
async def get_symbol_price(account_name: str, tradeCategory: str, futuresType: str = None, symbol: str = None):
    try:
        api_utils = ApiClientUtils()
        client = api_utils.new_client(account_name, tradeCategory, futuresType)
        # 调用之前写好的 get_symbol_price 方法
        price = api_utils.get_market_price(client, symbol)
        return {
            "code": 200,
            "msg": "success",
            "data": str(price)  # 转为字符串确保 JSON 序列化成功
        }
    except Exception as e:
        return {"code": 500, "msg": str(e), "data": None}


@router.get("/get_mark_price")
async def get_mark_price(account_name: str, tradeCategory: str, futuresType: str = None, symbol: str = None):
    try:
        if tradeCategory != "futures":
            return {"code": 400, "msg": "现货没有标记价格", "data": None}

        api_utils = ApiClientUtils()
        client = api_utils.new_client(account_name, tradeCategory, futuresType)
        # 调用之前写好的 get_mark_price 方法
        price = api_utils.get_mark_price(client, symbol)
        return {
            "code": 200,
            "msg": "success",
            "data": str(price)
        }
    except Exception as e:
        return {"code": 500, "msg": str(e), "data": None}

@router.get("/get_symbol_rules")
async def get_symbol_rules(account_name,strategy_name,symbol):
    api_client_utils = ApiClientUtils
    client = api_client_utils.create_client(account_name,strategy_name)
    rules = api_client_utils.get_trading_rules(client,symbol)

    return {"status": "success", "message": "Hello World from Controller", "rules": rules}

@router.get("/check_leverage")
async def check_leverage(account_name: str,strategy_name: str,symbol: str,leverage: int,max_grid_qtys: int = 100):
    # 建议把这个max_grid_qtys也传进来，或者从前端传
    try:
        api_client_utils = ApiClientUtils
        client = api_client_utils.create_client(account_name, strategy_name)

        # 获取交易规则
        rules = api_client_utils.get_trading_rules(client, symbol)
        if not rules:
            return {"success": False, "message": "未找到交易规则", "data": None}

        pair = rules['pair']

        # 调用具体的校验逻辑
        api_grid_params = GridParams()
        # 注意：这里需要传入 max_grid_qtys，这是校验阶梯持仓的关键
        check_result = api_grid_params.check_leverage_validity(
            client, symbol, pair, leverage, max_grid_qtys
        )

        # 根据校验逻辑的 is_valid 决定返回
        if check_result["is_valid"]:
            return {
                "success": True,
                "is_valid": True,
                "message": "杠杆校验通过",
                "data": check_result["data"]
            }
        else:
            return {
                "success": True,  # 请求本身是成功的
                "is_valid": False,  # 但业务校验没通过
                "message": check_result["msg"],
                "data": check_result["data"]  # 依然返回阶梯数据，方便前端显示上限是多少
            }

    except Exception as e:
        return {
            "success": False,
            "is_valid": False,
            "message": f"服务器内部错误: {str(e)}",
            "data": None
        }



@router.post("/cal_grid_parameter")
async def cal_grid_parameter(data: dict = Body(...)):
    try:
        api_utils = ApiClientUtils()
        grid_utils = GridParams()

        # 定义一个内部安全转换函数
        def s_dec(key, default="0"):
            val = data.get(key)
            if val is None or str(val).strip() == "" or str(val).strip() == "--":
                return Decimal(default)
            try:
                return Decimal(str(val))
            except:
                return Decimal(default)

        # 1. 提取并安全转换参数
        account_name = data.get("accountName")
        trade_category = data.get("tradeCategory")
        futures_type = data.get("futuresType")
        symbol = data.get("symbol")

        # 校验 symbol 是否存在
        if not symbol:
            return {"code": 400, "msg": "未选择交易对"}

        grid_price_mode = data.get("gridMode")
        grid_qty_mode = data.get("quantityMode")
        grid_count = int(data.get("gridCount") or 0)

        # 使用安全转换
        grid_max_price = s_dec("priceUpper")
        grid_min_price = s_dec("priceLower")
        grid_base_quantity = s_dec("baseQuantity")
        leverage = int(data.get("leverage") or 1)
        current_symbol_price = s_dec("triggerPrice")
        position_side = data.get("positionSide", "long")

        # 校验基础参数，防止后续除以0
        if grid_count <= 0:
            return {"code": 400, "msg": "网格数量必须大于0"}
        if grid_min_price <= 0:
            return {"code": 400, "msg": "价格区间下限必须大于0"}

        # 2. 初始化连接与规则获取
        client = api_utils.new_client(account_name, trade_category, futures_type)
        rules = api_utils.get_trading_rules(client, symbol)
        tick_size = rules['price_filter']['tick_size']
        contract_size = rules['contract_size']
        pair = rules['pair']

        # 3. 计算价格点
        # 注意：此处确保传入的是已经转换好的 Decimal
        if grid_price_mode == "等差":
            grid_prices, ratio = grid_utils.calculate_grid_prices_arithmetic(
                grid_min_price, grid_max_price, grid_count, tick_size
            )
        else:
            grid_prices, ratio = grid_utils.calculate_grid_prices_geometric(
                grid_min_price, grid_max_price, grid_count, tick_size
            )

        # 4. 生成计划
        grid_qtys = grid_utils.calculate_grid_qty(grid_prices, grid_base_quantity)
        # 注意：这里计算 plan 时，网格挂单通常是 grid_count 个区间，所以取前 grid_count 个
        grid_plan = [{"price": grid_prices[i], "qty": grid_qtys[i]} for i in range(grid_count)]
        max_grid_qtys = sum(grid_qtys[:grid_count])

        # 5. 计算投资额
        category_key = f"{trade_category}_{futures_type}" if trade_category == "futures" else "spot"
        qty_investment_coin, qty_investment_usd = grid_utils.calculate_investment(
            category_key, leverage, grid_plan, contract_size, current_symbol_price
        )

        # 6. 杠杆校验与强平
        mmr = Decimal('0.025')
        liq_price = Decimal('0')
        expected_entry_price = Decimal('0')
        is_leverage_valid = True
        leverage_tips = "校验通过"

        if trade_category == "futures":
            res = grid_utils.check_leverage_validity(client, symbol, pair, leverage, max_grid_qtys)
            is_leverage_valid = res["is_valid"]
            leverage_tips = res["msg"]

            # 获取维持保证金率
            if res["data"]:
                mmr = Decimal(str(res["data"]["maintMarginRatio"]))

            expected_entry_price = grid_utils.calculate_expected_entry_price(grid_plan, contract_size)
            liq_price = grid_utils.calculate_liq_price(
                category_key, position_side, max_grid_qtys, expected_entry_price,
                contract_size, qty_investment_usd, mmr, current_symbol_price
            )

        # 7. 返回结果
        return {
            "code": 200,
            "data": {
                "grid_prices": [str(p) for p in grid_prices],
                "grid_qtys": [str(q) for q in grid_qtys],
                "ratio": str(ratio),
                "max_grid_qtys": str(max_grid_qtys),
                "qty_investment_usd": "{:.2f}".format(qty_investment_usd),
                "qty_investment_coin": "{:.8f}".format(qty_investment_coin),
                "mmr": str(mmr),
                "expected_entry_price": "{:.2f}".format(expected_entry_price),
                "liq_price": "{:.2f}".format(liq_price),
                "is_leverage_valid": is_leverage_valid,
                "leverage_tips": leverage_tips
            }
        }
    except Exception as e:
        import traceback
        logger.error(traceback.format_exc())
        return {"code": 500, "msg": f"计算失败: {str(e)}"}



# @router.post("/cal_grid_parameter_basic")
# async def cal_grid_parameter_basic(data: dict = Body(...)):
#
#     grid_params = GridParams
#     api_client_utils = ApiClientUtils
#
#
#
#     account_name = data.get("accountName")
#     trade_category = data.get("tradeCategory")
#     futures_type = data.get("futuresType")
#
#     strategy_name = data.get("strategyName")
#     symbol = data.get("symbol")
#     grid_price_mode = data.get("gridMode")
#     grid_qty_mode = data.get("quantityMode")
#     grid_count = data.get("gridCount")
#     grid_max_price = data.get("priceUpper")
#     grid_min_price = data.get("priceLower")
#     grid_base_quantity = data.get("baseQuantity")
#     leverage = data.get("leverage")
#     current_symbol_price = data.get("triggerPrice")
#     position_side = data.get("position_side")
#
#
#     # 创建连接客户端
#     # client = api_client_utils.create_client(account_name, strategy_name)
#     client = api_client_utils.new_client(account_name, trade_category,futures_type)
#     # 获取交易规则
#     rules = api_client_utils.get_trading_rules(client, symbol)
#     # 币本位投资的价格精度，既是计算价格点的精度，也是每个价格点会花费多少币的精度
#     tick_size = rules['tick_size']
#     # 标的交易对
#     pair = rules['pair']
#     # 合约面值
#     contract_size = rules['contract_size']
#
#     grid_prices = None
#     ratio = None
#
#     if grid_price_mode == "等比":
#         grid_prices, ratio = grid_params.calculate_grid_prices_geometric(
#             grid_min_price,
#             grid_max_price,
#             grid_count,
#             tick_size
#         )
#     elif grid_price_mode == "等差":
#         grid_prices, ratio = grid_params.calculate_grid_prices_arithmetic(
#             grid_min_price,
#             grid_max_price,
#             grid_count,
#             tick_size
#         )
#     else:
#         pass
#
#
#     grid_qtys = None
#     grid_plan = None
#     if grid_qty_mode == "统一数量":
#         grid_qtys = grid_params.calculate_grid_qty(grid_prices,grid_base_quantity)
#         # 核心：在这里合并成计划
#         grid_plan = [{"price": p, "qty": q} for p, q in zip(grid_prices, grid_qtys)]
#
#     else:
#
#         pass
#
#
#     # 最大持有总数量
#     max_grid_qtys = sum(grid_qtys)
#     # 计算最小投资额，以u为单位
#     qty_investment_usd = grid_params.calculate_qty_investment_usd(
#         current_symbol_price,  # 当前价格
#         leverage,
#         grid_plan,
#         contract_size  # 币本位传单个合约面值，u本位传的是最小资金投入
#     )
#     # 计算最小投资额，以币为单位
#     qty_investment_coin = grid_params.calculate_qty_investment_coin(
#         leverage,
#         grid_plan,
#         contract_size  # 币本位传单个合约面值，u本位传的是最小资金投入
#     )
#
#     # 校验杠杆倍数的合理性，同时获取维持保证金率
#     res = grid_params.check_leverage_validity(
#         client,
#         symbol,
#         pair,
#         leverage,
#         max_grid_qtys,  # 网格最大持仓数量
#         grid_min_price, # 网格最低价
#     )
#     # --- 接收并处理 ---
#
#     # 1. 根据标志位判断是否合理
#     if res["is_valid"]:
#         # 合理的情况：
#         print(f"✅ {res['msg']}")
#
#         # 既然合理，我们可以放心地使用 data 里的数据去进行下一步
#         bracket_info = res["data"]
#         # 维持保证金率
#         mmr = bracket_info["maintMarginRatio"]
#         max_allow = bracket_info["initialLeverage"]
#
#         print(f"正在使用 MMR: {mmr} 计算预估强平价...")
#         # 计算最大持仓时的开仓均价
#         expected_entry_price = grid_params.calculate_expected_entry_price(grid_plan,contract_size)
#         # 计算最大持仓时的强平价格
#         liq_price = grid_params.calculate_liq_price(
#             position_side,
#             max_grid_qtys,
#             expected_entry_price,
#             contract_size,
#             qty_investment_coin,
#             mmr)
#
#     else:
#         # 不合理的情况：
#         print(f"❌ 校验未通过: {res['msg']}")
#
#         # 如果不合理，我们依然可以从 res["data"] 获取一些参考信息（如果有的话）
#         if res["data"]:
#             max_allow = res["data"]["initialLeverage"]
#             print(f"提示：您当前持仓规模支持的最大杠杆其实是 {max_allow} 倍。")
#
#
#
#     # 最后我想要返回的内容有
#     """
#         grid_price_mode 网格价格模式
#         grid_prices 网格价格点，将每一个价格点都展示出来
#         grid_qty_mode   网格数量模式
#         grid_qtys   网格价格点对应的数量，也每一个价格点对应
#         ratio       等比系数或者是等差差额
#         max_grid_qtys   最大持仓数量
#         qty_investment_usd 最小投资额（U）
#         qty_investment_coin 最小投资额（币）
#         mmr     维持保证金率
#         expected_entry_price    预估最大持仓开仓均价
#         liq_price           强平价格
#
#     """


# @router.post("/cal_grid_parameter")
# async def cal_grid_parameter(data: dict = Body(...)):
#     try:
#         # 1. 提取参数
#         account_name = data.get("accountName")
#         trade_category = data.get("tradeCategory")  # spot, futures
#         futures_type = data.get("futuresType")  # um, cm
#         symbol = data.get("symbol")
#         grid_price_mode = data.get("gridMode")  # 等比, 等差
#         grid_qty_mode = data.get("quantityMode")  # 统一数量
#         grid_count = int(data.get("gridCount", 0))
#         grid_max_price = data.get("priceUpper")
#         grid_min_price = data.get("priceLower")
#         grid_base_quantity = data.get("baseQuantity")
#         leverage = int(data.get("leverage", 1))
#         current_symbol_price = data.get("triggerPrice")
#         position_side = data.get("positionSide", "long")
#
#         # 2. 初始化工具
#         api_utils = ApiClientUtils()
#         grid_utils = GridParams()
#         client = api_utils.new_client(account_name, trade_category, futures_type)
#
#         # 3. 获取交易规则
#         rules = api_utils.get_trading_rules(client, symbol)
#         tick_size = rules['price_filter']['tick_size']
#         contract_size = rules['contract_size']
#         pair = rules['pair']
#
#         # 4. 计算价格点
#         if grid_price_mode == "arithmetic":
#             grid_prices, ratio = grid_utils.calculate_grid_prices_arithmetic(
#                 grid_min_price, grid_max_price, grid_count, tick_size
#             )
#         else:  # 等比
#             grid_prices, ratio = grid_utils.calculate_grid_prices_geometric(
#                 grid_min_price, grid_max_price, grid_count, tick_size
#             )
#
#         # 5. 生成网格计划 (N个区间对应N个单)
#         grid_qtys = [grid_base_quantity] * grid_count
#         grid_plan = [{"price": grid_prices[i], "qty": grid_qtys[i]} for i in range(grid_count)]
#         max_grid_qtys = sum(Decimal(str(q)) for q in grid_qtys)
#
#         # 6. 计算投资额
#         category_key = f"{trade_category}_{futures_type}" if trade_category == "futures" else "spot"
#         qty_investment_coin, qty_investment_usd = grid_utils.calculate_investment(
#             category_key, leverage, grid_plan, contract_size, current_symbol_price
#         )
#
#         # 7. 初始计算参数
#         mmr = Decimal('0')
#         liq_price = Decimal('0')
#         is_leverage_valid = True
#         leverage_tips = "参数校验通过"
#
#         # 无论如何先计算出均价
#         expected_entry_price = grid_utils.calculate_expected_entry_price(grid_plan, contract_size)
#
#         # 8. 针对期货进行杠杆校验
#         if trade_category == "futures":
#             res = grid_utils.check_leverage_validity(client, symbol, pair, leverage, max_grid_qtys)
#
#             is_leverage_valid = res["is_valid"]
#             leverage_tips = res["msg"]
#
#             if res["data"]:
#                 mmr = Decimal(str(res["data"]["maintMarginRatio"]))
#                 # 即使杠杆不合理，我们也尝试计算一个参考强平价
#                 liq_price = grid_utils.calculate_liq_price(
#                     category_key, position_side, max_grid_qtys, expected_entry_price,
#                     contract_size, qty_investment_usd, mmr, current_symbol_price
#                 )
#
#         # 9. 返回结果给前端
#         return {
#             "code": 200,
#             "data": {
#                 "grid_price_mode": grid_price_mode,
#                 "grid_prices": [str(p) for p in grid_prices],
#                 "grid_qtys": [str(q) for q in grid_qtys],
#                 "ratio": str(ratio),
#                 "max_grid_qtys": str(max_grid_qtys),
#                 "qty_investment_usd": "{:.2f}".format(qty_investment_usd),
#                 "qty_investment_coin": "{:.8f}".format(qty_investment_coin),
#                 "mmr": str(mmr),
#                 "expected_entry_price": "{:.2f}".format(expected_entry_price),
#                 "liq_price": "{:.2f}".format(liq_price),
#                 "is_leverage_valid": is_leverage_valid,  # 杠杆是否合规
#                 "leverage_tips": leverage_tips  # 不合规的原因描述
#             }
#         }
#     except Exception as e:
#         return {"code": 500, "msg": f"计算失败: {str(e)}"}

