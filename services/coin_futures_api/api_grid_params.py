import decimal
import math
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from utils.general_utils import GeneralUtils
from utils.logger import logger
import time
from binance.error import ClientError, ServerError


class GridParams:

    def __init__(self):
        pass

    def get_history_max_price(self, client, symbol, start_time, end_time=None):
        """
        :param start_time: 北京时间字符串 "2026-02-03 12:25:02"
        :param end_time: 北京时间字符串，不传则默认为现在
        """

        # 1. 转换本地时间为毫秒时间戳 (timestamp() 自动处理系统时区)
        dt = datetime.strptime(start_time, '%Y-%m-%d %H:%M:%S')
        current_start_ts = int(dt.timestamp() * 1000)

        if end_time:
            end_ts = int(datetime.strptime(end_time, '%Y-%m-%d %H:%M:%S').timestamp() * 1000)
        else:
            end_ts = int(time.time() * 1000)

        all_max_price = 0.0
        max_price_time_ms = 0

        # 2. 循环获取数据 (因为每次只能拿 1000 条)
        while current_start_ts < end_ts:
            # 调用你提供的 klines 方法
            # 注意：这里传的是 startTime，API 会从这个时间点【往后】抓 1000 条
            klines_data = client.klines(
                symbol=symbol,
                interval="1m",
                startTime=current_start_ts,
                endTime=end_ts,
                limit=1000
            )

            if not klines_data:
                break

            # 遍历这 1000 条数据
            for k in klines_data:
                high_p = float(k[2])
                if high_p > all_max_price:
                    all_max_price = high_p
                    max_price_time_ms = k[0]

            # 更新下一次循环的开始时间，设为最后一条 K 线的时间 + 1分钟
            last_k_time = klines_data[-1][0]
            current_start_ts = last_k_time + 60000

            # 如果已经抓到了 end_ts 之后，或者数据已经不再更新，跳出
            if len(klines_data) < 1000:
                break

            # 适当微休，防止请求过快 (可选)
            # time.sleep(0.1)

        # 3. 格式化输出
        max_time_str = datetime.fromtimestamp(max_price_time_ms / 1000.0).strftime('%Y-%m-%d %H:%M:%S')

        return all_max_price, max_time_str



    def cal_new_stop_loss__price(self,client):
        # 根据
        pass


    def cal_max_grid_count(self, min_price, max_price, target_profit, fee_rate):
        """
        方法一：计算满足利润目标的网格数量上限
        逻辑：网格越多，间距越小，单格利润越低。此方法计算的是不低于 target_profit 的最大格数。
        """
        # 计算单格所需的价格变动倍率 r
        # (r - 1) - 2 * fee_rate = target_profit
        r = target_profit + (2 * fee_rate) + 1

        # H = L * (r^n) -> n = log(H/L) / log(r)
        max_n = math.floor(math.log(max_price / min_price) / math.log(r))
        return int(max_n)

    def cal_qty_per_grid(self, initial_base, leverage, grid_count, min_price, contract_face_value=10):
        """
        方法二：根据选定的网格数，计算每格应交易多少张合约
        逻辑：基于币本位保证金安全线。在最低价时，如果网格全部成交，不能穿仓。
        """
        # 1. 计算理论最大总购买力（USD单位）
        # 币本位：总USD价值 = 币数 * 杠杆 * 价格
        # 我们用 min_price 计算，因为价格越低，同样的张数需要的币越多，这是最危险/最耗保证金的状态
        max_total_usd = initial_base * leverage * min_price

        # 2. 计算总共能持有的最大张数
        max_total_contracts = math.floor(max_total_usd / contract_face_value)

        # 3. 平摊到每个网格
        qty_per_grid = math.floor(max_total_contracts / grid_count)

        return int(qty_per_grid)

    def calculate_net_profit_estimate(self,ratio, tradeCategory: str, futuresType: str = None):

        pass

    def calculate_expected_entry_price(self, grid_plan, contract_size):
        """
        预估网格全成交时的持仓均价 (币本位调和平均)
        """
        c_size = Decimal(str(contract_size))
        total_qty = Decimal('0')
        total_coin_value = Decimal('0')

        for item in grid_plan:
            price = Decimal(str(item['price']))
            qty = Decimal(str(item['qty']))

            if price <= 0 or qty <= 0:
                continue

            # 1. 累计总张数
            total_qty += qty

            # 2. 累计持仓对应的币数价值 (张数 * 面值 / 价格)
            total_coin_value += (qty * c_size) / price

        if total_qty == 0 or total_coin_value == 0:
            return Decimal('0')

        # 3. 均价 = 总 USD 价值 / 总币数价值
        avg_entry_price = (total_qty * c_size) / total_coin_value

        return avg_entry_price


    def check_leverage_validity(
            self,
            client,
            symbol,
            pair,
            leverage,
            max_grid_qtys,
    ):
        """
        校验杠杆合理性
        返回格式: {
            "is_valid": bool,      # 合理与否的标志
            "msg": str,            # 提示或错误信息
            "data": dict or None   # 合理时返回的阶梯数据，不合理时返回参考数据或None
        }
        """
        target_leverage = int(leverage)
        max_qtys = int(max_grid_qtys)

        # 1. 获取阶梯数据
        try:
            bracket_data = client.leverage_brackets(symbol=symbol, pair=pair)
        except Exception as e:
            return {"is_valid": False, "msg": "接口调用失败，无法校验杠杆", "data": None}

        # 初始化返回字典
        result = {
            "is_valid": False,
            "msg": "",
            "data": None
        }

        if not bracket_data or 'brackets' not in bracket_data[0]:
            return {"is_valid": False, "msg": "未获取到阶梯杠杆数据", "data": None}

        brackets = bracket_data[0]['brackets']

        # 2. 匹配阶梯
        matched_bracket = None
        for b in brackets:
            if max_qtys >= b['qtyFloor'] and max_qtys <= b['qtyCap']:
                matched_bracket = b
                break

        if not matched_bracket:
            # 超过最大持仓限制
            return {
                "is_valid": False,
                "msg": f"持仓规模过大！最大允许 {brackets[-1]['qtyCap']} 张，当前 {max_qtys} 张",
                "data": self._format_bracket(brackets[-1])
            }

        # 情况 B: 默认匹配首个阶梯
        # if matched_bracket is None:
        #     matched_bracket = brackets[0]

        # 提取阶梯详细信息供后续使用
        bracket_info = self._format_bracket(matched_bracket)

        # 情况 C: 杠杆设置过高
        if target_leverage > matched_bracket['initialLeverage']:
            return {
                "is_valid": False,
                "msg": f"杠杆过高！当前规模持仓最高支持 {matched_bracket['initialLeverage']} 倍",
                "data": bracket_info
            }

        return {"is_valid": True, "msg": "杠杆设置合理", "data": bracket_info}

    def _format_bracket(self, b):
        """格式化返回的字段"""
        return {
            'bracket': b['bracket'],
            'initialLeverage': b['initialLeverage'],
            'qtyCap': b['qtyCap'],
            'maintMarginRatio': b['maintMarginRatio']
        }

    # @staticmethod
    def calculate_liq_price(self,trade_category, pos_side, total_qty, entry_p, c_size, margin_usd, mmr, curr_p):
        """
        预估强平价
        """
        entry_p = Decimal(str(entry_p))
        total_qty = Decimal(str(total_qty))
        margin_usd = Decimal(str(margin_usd))
        mmr = Decimal(str(mmr))
        c_size = Decimal(str(c_size))
        curr_p = Decimal(str(curr_p))

        if total_qty == 0 or entry_p == 0: return Decimal('0')

        if trade_category == "futures_um":
            # UM 强平公式: Entry - (Margin / Qty) + (Entry * MMR)
            # 简化版: Liq = (Margin - Side*Qty*Entry) / (Qty*MMR - Side*Qty)
            side = 1 if pos_side == 'long' else -1
            numerator = margin_usd - (side * total_qty * entry_p)
            denominator = (side * total_qty * mmr) - (side * total_qty)
            # return numerator / denominator

            res = numerator / denominator if (denominator != 0) else Decimal('0')
            return max(res, Decimal('0'))
        else:
            # CM 强平公式 (你之前的逻辑)
            total_val_usd = total_qty * c_size
            invest_coin = margin_usd / curr_p
            if pos_side == 'long':
                # return (total_val_usd * (1 + mmr)) / (invest_coin + (total_val_usd / entry_p))
                denominator = invest_coin + (total_val_usd / entry_p)
                return (total_val_usd * (1 + mmr)) / denominator if denominator != 0 else Decimal('0')
            else:
                # return (total_val_usd * (1 - mmr)) / (invest_coin - (total_val_usd / entry_p))
                denominator = invest_coin - (total_val_usd / entry_p)
                return (total_val_usd * (1 - mmr)) / denominator if denominator != 0 else Decimal('0')
    # @staticmethod
    def calculate_investment(self,trade_category, leverage, grid_plan, contract_size, current_price):
        """
        统一计算初始保证金需求
        返回: (coin_inv, usd_inv)
        """
        lev = Decimal(str(leverage))
        curr_p = Decimal(str(current_price))

        total_usd_inv = Decimal('0')
        total_coin_inv = Decimal('0')

        # 1. 现货 (Spot) - 核心是 USDT
        if trade_category == "spot":
            for item in grid_plan:
                p = Decimal(str(item['price']))
                q = Decimal(str(item['qty']))
                total_usd_inv += p * q
            # 现货不需要计算币数投资额，直接返回 0
            total_coin_inv = Decimal('0')

        # 2. U本位 (UM) - 核心是 USDT
        elif trade_category == "futures_um":
            for item in grid_plan:
                p = Decimal(str(item['price']))
                q = Decimal(str(item['qty']))
                # UM公式: (数量 * 价格) / 杠杆
                total_usd_inv += (q * p) / lev
            # UM也不需要显示币数投资额
            total_coin_inv = Decimal('0')

        # 3. 币本位 (CM) - 核心是 币 (Coin)
        elif trade_category == "futures_cm":
            c_size = Decimal(str(contract_size))
            for item in grid_plan:
                p = Decimal(str(item['price']))
                q = Decimal(str(item['qty']))
                # CM公式: 保证金(币) = (张数 * 面值) / (价格 * 杠杆)
                if p > 0:
                    total_coin_inv += (q * c_size) / (p * lev)

            # 为了方便用户理解，将币数按当前价折算成 USDT 价值
            total_usd_inv = total_coin_inv * curr_p

        return total_coin_inv, total_usd_inv

    def calculate_grid_qty(self,grid_prices,grid_base_quantity):
        # 生成一个和 grid_prices 长度一致的列表
        grid_qtys = [grid_base_quantity] * len(grid_prices)

        return grid_qtys

    def calculate_grid_prices_geometric(self, grid_min_price, grid_max_price, grid_count, tick_size):
        """等比网格 - 使用 GeneralUtils 修复精度崩溃"""
        # 统一转为字符串处理，确保 Decimal 安全
        grid_min_price = Decimal(str(grid_min_price))
        grid_max_price = Decimal(str(grid_max_price))
        grid_count = int(grid_count)

        if grid_max_price <= grid_min_price:
            raise ValueError("价格最大值必须大于最小值")

        # 核心修复：在计算 ratio 这种可能产生无限小数的步骤时，提升上下文精度
        with decimal.localcontext() as ctx:
            ctx.prec = 60  # 临时提升计算精度至60位
            ratio = (grid_max_price / grid_min_price) ** (Decimal(1) / Decimal(grid_count))

        # 生成价格列表
        grid_prices = []
        for i in range(grid_count + 1):
            if i == 0:
                raw_price = grid_min_price
            elif i == grid_count:
                raw_price = grid_max_price  # 最后一格强制对齐上限
            else:
                # 使用幂运算计算各点，避免使用 *= ratio 导致的误差累积
                raw_price = grid_min_price * (ratio ** i)
            # raw_price = grid_min_price * (ratio ** i)
            # 调用你的工具类方法进行取整，传入 tick_size (如 0.1 或 0.01)
            rounded_price = GeneralUtils.decimal_round(
                raw_price,
                tick_size,
                rounding_mode=decimal.ROUND_HALF_UP
            )
            grid_prices.append(rounded_price)

        # 验证价格序列的单调性 (防止因精度舍入导致的重复价格)
        t_size = Decimal(str(tick_size))
        for i in range(1, len(grid_prices)):
            if grid_prices[i] <= grid_prices[i - 1]:
                grid_prices[i] = grid_prices[i - 1] + t_size

        return grid_prices, str(ratio)

    def calculate_grid_prices_arithmetic(self, grid_min_price, grid_max_price, grid_count, tick_size):
        """等差网格 - 使用 GeneralUtils 修复精度崩溃"""
        grid_min_price = Decimal(str(grid_min_price))
        grid_max_price = Decimal(str(grid_max_price))
        grid_count = int(grid_count)

        if grid_max_price <= grid_min_price:
            raise ValueError("价格最大值必须大于最小值")

        # 计算步长
        step = (grid_max_price - grid_min_price) / Decimal(grid_count)

        # 生成等差价格
        grid_prices = []
        for i in range(grid_count + 1):
            raw_price = grid_min_price + step * i
            # 调用你的工具类方法进行取整
            rounded_price = GeneralUtils.decimal_round(
                raw_price,
                tick_size,
                rounding_mode=decimal.ROUND_HALF_UP
            )
            grid_prices.append(rounded_price)

        # 单调性校验
        t_size = Decimal(str(tick_size))
        for i in range(1, len(grid_prices)):
            if grid_prices[i] <= grid_prices[i - 1]:
                grid_prices[i] = grid_prices[i - 1] + t_size

        return grid_prices, str(step)
    # def calculate_grid_prices_geometric(self, grid_min_price, grid_max_price, grid_count, tick_size):
    #
    #     # 确保类型一致
    #     grid_min_price = Decimal(grid_min_price)
    #     grid_max_price = Decimal(grid_max_price)
    #     grid_count = int(grid_count)  # 保证后面 range 可用
    #     # 检查价格区间是否合法
    #     if grid_max_price <= grid_min_price:
    #         raise ValueError("价格最大值必须大于最小值")
    #
    #     # 计算等比系数
    #     ratio = (grid_max_price / grid_min_price) ** (Decimal(1) / Decimal(grid_count))
    #     # 生成等比数列的网格价格
    #     grid_prices = [
    #         (grid_min_price * (ratio ** i)).quantize(
    #             Decimal(str(tick_size)),
    #             rounding=ROUND_HALF_UP
    #         )
    #         for i in range(grid_count + 1)
    #     ]
    #
    #     # 验证价格序列的单调性
    #     for i in range(1, len(grid_prices)):
    #         if grid_prices[i] <= grid_prices[i - 1]:
    #             grid_prices[i] = grid_prices[i - 1] + Decimal(str(tick_size))
    #
    #     return grid_prices, ratio
    #
    #
    # def calculate_grid_prices_arithmetic(self, grid_min_price, grid_max_price, grid_count, tick_size):
    #     # 类型处理
    #     grid_min_price = Decimal(grid_min_price)
    #     grid_max_price = Decimal(grid_max_price)
    #     grid_count = int(grid_count)
    #
    #     # 异常检查
    #     if grid_max_price <= grid_min_price:
    #         raise ValueError("价格最大值必须大于最小值")
    #
    #     # 计算等差间距
    #     step = (grid_max_price - grid_min_price) / Decimal(grid_count)
    #
    #     # 生成等差网格价格
    #     grid_prices = [
    #         (grid_min_price + step * i).quantize(
    #             Decimal(str(tick_size)),
    #             rounding=ROUND_HALF_UP
    #         )
    #         for i in range(grid_count + 1)
    #     ]
    #
    #     # 单调性校验（避免因 tick_size rounding 出现重复价格）
    #     for i in range(1, len(grid_prices)):
    #         if grid_prices[i] <= grid_prices[i - 1]:
    #             grid_prices[i] = grid_prices[i - 1] + Decimal(str(tick_size))
    #
    #     return grid_prices, step

    # # @staticmethod
    # def calculate_grid_prices_arithmetic(self,grid_min_price, grid_max_price, grid_count, tick_size):
    #     """等差网格"""
    #     grid_min_price = Decimal(str(grid_min_price))
    #     grid_max_price = Decimal(str(grid_max_price))
    #     step = (grid_max_price - grid_min_price) / Decimal(grid_count)
    #
    #     prices = [
    #         (grid_min_price + step * i).quantize(Decimal(str(tick_size)), rounding=ROUND_HALF_UP)
    #         for i in range(grid_count + 1)
    #     ]
    #     return prices, str(step)
    #
    # # @staticmethod
    # def calculate_grid_prices_geometric(self,grid_min_price, grid_max_price, grid_count, tick_size):
    #     """等比网格"""
    #     grid_min_price = Decimal(str(grid_min_price))
    #     grid_max_price = Decimal(str(grid_max_price))
    #     ratio = (grid_max_price / grid_min_price) ** (Decimal(1) / Decimal(grid_count))
    #
    #     prices = [
    #         (grid_min_price * (ratio ** i)).quantize(Decimal(str(tick_size)), rounding=ROUND_HALF_UP)
    #         for i in range(grid_count + 1)
    #     ]
    #     return prices, str(ratio)

    # def wait_for_trigger_price(self,trigger_price,symbol):
    #     """等待价格达到触发价格"""
    #     # 添加触发时间记录
    #     trigger_time = None
    #
    #     if trigger_price == Decimal('0') or trigger_price == None or trigger_price == "":
    #         return True
    #     else:
    #         while True:
    #             try:
    #                 current_price = ClientUtils.update_market_price(symbol)
    #                 if current_price <= trigger_price:
    #                     trigger_time = time.time()  # 记录触发时刻的时间戳
    #                     formatted_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(trigger_time))
    #                     logger.info(f"\n✅ 当前价格 {current_price} 已达到触发价格 {trigger_price}，开始启动网格交易...")
    #                     logger.info(f"触发时间: {formatted_time}")
    #                     return True
    #                 time.sleep(1)  # 每秒检查一次
    #
    #             except (ClientError, ServerError) as e:
    #                 logger.info(f"\n获取价格失败: {e}")
    #                 time.sleep(5)
    #
    #             except KeyboardInterrupt:
    #                 logger.info("\n用户中断等待")
    #                 raise ValueError("\n用户中断等待")
