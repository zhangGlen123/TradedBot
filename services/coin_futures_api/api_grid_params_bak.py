from decimal import Decimal, ROUND_HALF_UP
from utils.logger import logger
import time
from binance.error import ClientError, ServerError


class GridParams:

    def __init__(self):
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

    def calculate_liq_price(
            self,
            position_side,  # 'long' 或 'short' (网格通常为 'long')
            max_grid_qtys,  # 网格全成交时的总张数 (max_qty)
            expected_entry_price,  # 网格全成交后的预估均价 (avg_price)
            contract_size,  # 合约面值 (USD)
            qty_investment_coin,  # 你投入网格的总币数 (wallet_balance)
            mmr  # 维持保证金率 (maintenance margin rate)
    ):
        """
        计算币本位合约的预估强平价格 (满仓状态下)
        """
        total_qty = Decimal(str(max_grid_qtys))
        entry_p = Decimal(str(expected_entry_price))
        c_size = Decimal(str(contract_size))
        invest_coin = Decimal(str(qty_investment_coin))  # 这里是投入的总币数
        mmr = Decimal(str(mmr))

        if total_qty == 0:
            return Decimal('0')  # 无持仓，无强平价

        # 总名义价值 (USD)
        total_value_usd = total_qty * c_size

        if position_side.lower() == 'long':
            # 做多强平公式 (币本位)
            # 分母 = 钱包余额(币) + 持仓币数价值
            # 持仓币数价值 = (总张数 * 面值) / 均价
            denominator = invest_coin + (total_value_usd / entry_p)

            if denominator <= 0:  # 理论上不会为负，但防止除以0或极小负数
                return Decimal('0')  # 这种情况意味着资金非常充足，理论上不会强平

            # 分子 = 总名义价值 * (1 + MMR)
            numerator = total_value_usd * (Decimal('1') + mmr)

            liq_price = numerator / denominator

        elif position_side.lower() == 'short':
            # 做空强平公式 (币本位)
            # 分母 = 钱包余额(币) - 持仓币数价值
            denominator = invest_coin - (total_value_usd / entry_p)

            if denominator <= 0:  # 此时仓位极其安全，理论上无法被强平
                return Decimal('0')

            # 分子 = 总名义价值 * (1 - MMR)
            numerator = total_value_usd * (Decimal('1') - mmr)

            liq_price = numerator / denominator
        else:
            raise ValueError("持仓方向 (position_side) 必须是 'long' 或 'short'")

        return liq_price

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
        bracket_data = client.leverage_brackets(symbol=symbol, pair=pair)

        # 初始化返回字典
        result = {
            "is_valid": False,
            "msg": "",
            "data": None
        }

        if not bracket_data or 'brackets' not in bracket_data[0]:
            result["msg"] = "获取交易所数据失败，请检查网络或交易对名称"
            return result

        brackets = bracket_data[0]['brackets']

        # 2. 匹配阶梯
        matched_bracket = None
        for b in brackets:
            if max_qtys > b['qtyFloor'] and max_qtys <= b['qtyCap']:
                matched_bracket = b
                break

        # 情况 A: 超过最大持仓上限
        if matched_bracket is None and max_qtys > brackets[-1]['qtyCap']:
            result["msg"] = f"持仓规模过大！预估最大持仓 {max_qtys} 张，超过上限 {brackets[-1]['qtyCap']} 张"
            result["data"] = self._format_bracket(brackets[-1])
            return result

        # 情况 B: 默认匹配首个阶梯
        if matched_bracket is None:
            matched_bracket = brackets[0]

        # 提取阶梯详细信息供后续使用
        bracket_info = self._format_bracket(matched_bracket)

        # 情况 C: 杠杆设置过高
        if target_leverage > matched_bracket['initialLeverage']:
            result[
                "msg"] = f"杠杆设置不合理！当前规模最高允许 {matched_bracket['initialLeverage']} 倍，您设置了 {target_leverage} 倍"
            result["data"] = bracket_info  # 即使不合理也返回数据，方便前端展示上限
            return result

        # 情况 D: 校验通过
        result["is_valid"] = True
        result["msg"] = "杠杆设置合理"
        result["data"] = bracket_info
        return result

    def _format_bracket(self, b):
        """格式化返回的字段"""
        return {
            'bracket': b['bracket'],
            'initialLeverage': b['initialLeverage'],
            'qtyCap': b['qtyCap'],
            'qtyFloor': b['qtyFloor'],
            'maintMarginRatio': b['maintMarginRatio']
        }

    @staticmethod
    def calculate_investment(trade_category, leverage, grid_plan, contract_size, current_price):
        """
        统一计算初始保证金需求
        返回: (coin_inv, usd_inv)
        """
        lev = Decimal(str(leverage))
        c_size = Decimal(str(contract_size))
        curr_p = Decimal(str(current_price))
        total_margin_usd = Decimal('0')

        for item in grid_plan:
            p = Decimal(str(item['price']))
            q = Decimal(str(item['qty']))
            if trade_category == "spot":
                total_margin_usd += p * q  # 现货简单全额
            elif trade_category == "futures_um":
                # UM公式: (张数 * 价格) / 杠杆  (注：这里qty通常就是币数)
                total_margin_usd += (q * p) / lev
            else:  # cm
                # CM公式: (张数 * 面值) / (价格 * 杠杆)
                total_margin_usd += (q * c_size) / (p * lev) * curr_p  # 转为U

        # 计算币数
        coin_inv = total_margin_usd / curr_p
        return coin_inv, total_margin_usd


    def calculate_qty_investment_coin(
            self,
            leverage,
            grid_plan,  # 格式: [{"price": p, "qty": q}, ...]
            contract_size  # 币本位：单个合约面值 (USD)
    ):
        """
        计算为了支撑网格所有挂单，账户中至少需要持有的“币”的数量
        """
        lev = Decimal(str(leverage))
        c_size = Decimal(str(contract_size))
        total_coin = Decimal('0')

        # 遍历网格计划，累加每一层挂单所需的保证金
        for item in grid_plan:
            price = Decimal(str(item['price']))
            qty = Decimal(str(item['qty']))

            if price <= 0:
                continue

            # 币本位公式: 保证金(币) = (张数 * 面值) / (价格 * 杠杆)
            margin_in_coin = (qty * c_size) / (price * lev)
            total_coin += margin_in_coin

        return total_coin

    def calculate_qty_investment_usd(
            self,
            current_symbol_price,
            leverage,
            grid_plan,
            contract_size
    ):
        """
        将计算出的“币数”投资额，按当前市场价折算成“U”的数量
        """
        # 1. 先调用币数计算方法
        total_coin = self.calculate_qty_investment_coin(

            leverage=leverage,
            grid_plan=grid_plan,
            contract_size=contract_size
        )

        # 2. 乘以当前价格换算成 USD
        curr_price = Decimal(str(current_symbol_price))
        total_usd = total_coin * curr_price

        return total_usd

    def calculate_min_investment_coin(self, grid_prices, leverage, contract_size):
        """
        【币本位专用】仅计算并返回最小投入的“币”数量
        """
        lev = Decimal(str(leverage))
        c_size = Decimal(str(contract_size))
        total_coin = Decimal('0')

        for p in grid_prices:
            price = Decimal(str(p))
            if price <= 0: continue
            # 币本位公式：保证金 = 面值 / (价格 * 杠杆)
            total_coin += c_size / (price * lev)

        return total_coin

    def calculate_min_investment_usd(self, grid_prices, current_symbol_price, leverage, contract_size):
        """
        【币本位专用】仅计算并返回最小投入的“U”数量 (按当前市价折算)
        """
        # 1. 先获取币的数量
        total_coin = self.calculate_min_investment_coin(grid_prices, leverage, contract_size)

        # 2. 折算为 U
        curr_p = Decimal(str(current_symbol_price))
        total_usd = total_coin * curr_p

        return total_usd

    def _generate_prices(self, grid_min_price, grid_max_price, grid_count, grid_price_mode):
        """
        [内部辅助] 根据模式生成价格点列表
        """
        min_p = Decimal(str(grid_min_price))
        max_p = Decimal(str(grid_max_price))
        count = int(grid_count)

        if grid_price_mode.lower() == 'arithmetic':
            # 等差逻辑
            price_step = (max_p - min_p) / Decimal(count)
            return [min_p + (price_step * i) for i in range(count + 1)]

        elif grid_price_mode.lower() == 'geometric':
            # 等比逻辑
            ratio = (max_p / min_p) ** (Decimal('1') / Decimal(count))
            return [min_p * (ratio ** i) for i in range(count + 1)]

        else:
            raise ValueError("grid_price_mode 必须是 'arithmetic' 或 'geometric'")

    def calculate_min_investment_coin_new(
            self,
            grid_min_price,
            grid_max_price,
            grid_count,
            grid_price_mode,
            leverage,
            contract_size
    ):
        """
        【币本位】仅计算并返回最小投资的“币”数量
        """
        # 1. 生成价格点
        grid_prices = self._generate_prices(grid_min_price, grid_max_price, grid_count, grid_price_mode)

        # 2. 计算币数总和
        lev = Decimal(str(leverage))
        c_size = Decimal(str(contract_size))
        total_coin = Decimal('0')

        for p in grid_prices:
            if p <= 0: continue
            # 保证金(币) = 面值 / (价格 * 杠杆)
            total_coin += c_size / (p * lev)

        return total_coin

    def calculate_min_investment_usd_new(
            self,
            grid_min_price,
            grid_max_price,
            grid_count,
            grid_price_mode,
            current_symbol_price,
            leverage,
            contract_size
    ):
        """
        【币本位】仅计算并返回最小投资的“U”数量
        """
        # 1. 直接复用上面的方法获取币数
        total_coin = self.calculate_min_investment_coin_new(
            grid_min_price,
            grid_max_price,
            grid_count,
            grid_price_mode,
            leverage,
            contract_size
        )

        # 2. 乘上当前价换算成 U
        curr_p = Decimal(str(current_symbol_price))
        return total_coin * curr_p


    #这个是直接根据网格信息来计算的
    def calculate_min_investment_all_new(
            self,
            grid_min_price,
            grid_max_price,
            grid_count,
            grid_price_mode,  # 'arithmetic' (等差) 或 'geometric' (等比)
            current_symbol_price,
            leverage,
            contract_size
    ):
        """
        根据网格模式动态计算币本位最小投资额
        """
        # 1. 类型转换
        min_p = Decimal(str(grid_min_price))
        max_p = Decimal(str(grid_max_price))
        count = int(grid_count)
        curr_p = Decimal(str(current_symbol_price))
        lev = Decimal(str(leverage))
        c_size = Decimal(str(contract_size))

        if count < 1:
            return Decimal('0'), Decimal('0')

        # 2. 生成价格序列 (内部逻辑)
        grid_prices = []

        if grid_price_mode.lower() == 'arithmetic':
            # --- 等差网格逻辑 ---
            # 价格间距 = (最高价 - 最低价) / 区间数
            price_step = (max_p - min_p) / Decimal(count)
            grid_prices = [min_p + (price_step * i) for i in range(count + 1)]

        elif grid_price_mode.lower() == 'geometric':
            # --- 等比网格逻辑 ---
            # 公比 = (最高价 / 最低价) ^ (1 / 区间数)
            ratio = (max_p / min_p) ** (Decimal('1') / Decimal(count))
            grid_prices = [min_p * (ratio ** i) for i in range(count + 1)]

        else:
            raise ValueError("grid_price_mode 必须是 'arithmetic' 或 'geometric'")

        # 3. 计算所有格点总共需要的币数
        total_coin_needed = Decimal('0')
        for p in grid_prices:
            if p <= 0: continue
            # 币本位：保证金 = 面值 / (价格 * 杠杆)
            # 假设每个价格点至少挂 1 张单
            total_coin_needed += c_size / (p * lev)

        # 4. 加上安全系数 (5% 冗余)
        # buffer = Decimal('1.05')
        # min_investment_coin = total_coin_needed * buffer
        min_investment_coin = total_coin_needed

        # 5. 换算成 U 数值
        min_investment_usd = min_investment_coin * curr_p

        return min_investment_usd, min_investment_coin

    def calculate_min_investment_all(
            self,
            grid_prices,
            current_symbol_price,
            leverage,
            contract_size
    ):
        """
        计算币本位网格最小投资额 (全 Decimal 保持高精度)
        """
        # 1. 确保所有输入都是 Decimal
        curr_price = Decimal(str(current_symbol_price))
        lev = Decimal(str(leverage))
        c_size = Decimal(str(contract_size))

        total_coin_needed = Decimal('0')

        # 2. 核心逻辑：遍历每个价格点
        # 币本位最小投资额 = sum(每张合约在对应格点价格下的币数)
        for p in grid_prices:
            # 确保 p 是 Decimal (虽然外面传进来应该是，这里做一层保险)
            price = Decimal(str(p))
            if price <= 0:
                continue

            # 币本位公式: 保证金(币) = (面值 * 张数) / (价格 * 杠杆)
            # 假设每个格点至少下 1 张
            margin_at_price = c_size / (price * lev)
            total_coin_needed += margin_at_price

        # 3. 加上缓冲系数 (Buffer)
        # 币本位由于涉及币价波动和手续费，建议保留 5% 冗余
        # buffer = Decimal('1.05')
        # min_investment_coin = total_coin_needed * buffer

        min_investment_coin = total_coin_needed

        # 4. 换算成 U 数值 (按当前价格计算)
        min_investment_usd = min_investment_coin * curr_price

        # 5. 返回 Decimal 类型的结果
        # 这里不对小数位做最终限定，保留原始高精度 Decimal，由外部逻辑自行决定 quantize
        return min_investment_usd, min_investment_coin

    def calculate_grid_qty(self,grid_prices,grid_base_quantity):
        # 生成一个和 grid_prices 长度一致的列表
        grid_qtys = [grid_base_quantity] * len(grid_prices)

        return grid_qtys


    def calculate_grid_prices_geometric(self, grid_min_price, grid_max_price, grid_count, tick_size):

        # 确保类型一致
        grid_min_price = Decimal(grid_min_price)
        grid_max_price = Decimal(grid_max_price)
        grid_count = int(grid_count)  # 保证后面 range 可用
        # 检查价格区间是否合法
        if grid_max_price <= grid_min_price:
            raise ValueError("价格最大值必须大于最小值")

        # 计算等比系数
        ratio = (grid_max_price / grid_min_price) ** (Decimal(1) / Decimal(grid_count))
        # 生成等比数列的网格价格
        grid_prices = [
            (grid_min_price * (ratio ** i)).quantize(
                Decimal(str(tick_size)),
                rounding=ROUND_HALF_UP
            )
            for i in range(grid_count + 1)
        ]

        # 验证价格序列的单调性
        for i in range(1, len(grid_prices)):
            if grid_prices[i] <= grid_prices[i - 1]:
                grid_prices[i] = grid_prices[i - 1] + Decimal(str(tick_size))

        return grid_prices, ratio


    def calculate_grid_prices_arithmetic(self, grid_min_price, grid_max_price, grid_count, tick_size):
        # 类型处理
        grid_min_price = Decimal(grid_min_price)
        grid_max_price = Decimal(grid_max_price)
        grid_count = int(grid_count)

        # 异常检查
        if grid_max_price <= grid_min_price:
            raise ValueError("价格最大值必须大于最小值")

        # 计算等差间距
        step = (grid_max_price - grid_min_price) / Decimal(grid_count)

        # 生成等差网格价格
        grid_prices = [
            (grid_min_price + step * i).quantize(
                Decimal(str(tick_size)),
                rounding=ROUND_HALF_UP
            )
            for i in range(grid_count + 1)
        ]

        # 单调性校验（避免因 tick_size rounding 出现重复价格）
        for i in range(1, len(grid_prices)):
            if grid_prices[i] <= grid_prices[i - 1]:
                grid_prices[i] = grid_prices[i - 1] + Decimal(str(tick_size))

        return grid_prices, step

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
