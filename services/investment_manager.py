from decimal import Decimal, ROUND_HALF_UP

from binance.error import ClientError, ServerError

from utils.client_utils import ClientUtils
from utils.logger import logger
import time

class InvestmentManager:


    def calculate_grid_prices_arithmetic(self, grid_min_price, grid_max_price, grid_count,tick_size):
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

        return grid_prices,ratio

    def calculate_grid_prices_geometric(self, grid_min_price, grid_max_price, grid_count, tick_size):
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

    def wait_for_trigger_price(self,trigger_price,symbol):
        """等待价格达到触发价格"""
        # 添加触发时间记录
        trigger_time = None

        if trigger_price == Decimal('0') or trigger_price == None or trigger_price == "":
            return True
        else:
            while True:
                try:
                    current_price = ClientUtils.update_market_price(symbol)
                    if current_price <= trigger_price:
                        trigger_time = time.time()  # 记录触发时刻的时间戳
                        formatted_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(trigger_time))
                        logger.info(f"\n✅ 当前价格 {current_price} 已达到触发价格 {trigger_price}，开始启动网格交易...")
                        logger.info(f"触发时间: {formatted_time}")
                        return True
                    time.sleep(1)  # 每秒检查一次

                except (ClientError, ServerError) as e:
                    logger.info(f"\n获取价格失败: {e}")
                    time.sleep(5)

                except KeyboardInterrupt:
                    logger.info("\n用户中断等待")
                    raise ValueError("\n用户中断等待")

