import decimal
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, Context, Inexact, localcontext
from utils.logger import logger
from config import spot_globals

class GeneralUtils:

    @staticmethod
    def get_current_time():
        """获取当前时间，精确到时分秒，格式：YYYY-MM-DD HH:MM:SS"""
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    @staticmethod
    def get_strategy_current_time():
        """获取当前时间，返回 datetime 对象"""
        return datetime.now()

    @staticmethod
    def to_decimal(value, decimal_places=2):
        """将输入值转为指定小数位数的 Decimal"""
        # 构建正确的 Decimal 格式
        # 对于8位小数，应该是 '0.00000001' 而不是通过字符串拼接可能产生的错误格式
        decimal_format = Decimal(10) ** (-decimal_places)
        try:
            # 处理字符串值，清除可能的特殊字符
            if isinstance(value, str):
                # 只保留数字、小数点和负号
                cleaned_value = re.sub(r'[^\d.-]', '', value)
                if not cleaned_value:  # 如果清理后为空
                    raise ValueError("清理后的值为空")
                str_value = cleaned_value
            else:
                str_value = str(value)

            # 直接转换为Decimal
            decimal_value = Decimal(str_value)

            # 处理可能的精度问题：先进行舍入再量化
            # 创建上下文，允许不精确的转换（舍入）
            context  = Context(prec=20, rounding=ROUND_HALF_UP)
            # 用上下文处理 Decimal，得到舍入后的结果（会遵循上下文规则）
            with localcontext(context):
                return decimal_value.quantize(decimal_format, rounding=ROUND_HALF_UP)

        except InvalidOperation as e:
            # 处理 Decimal 转换相关的错误
            error_msg = (
                f"Decimal转换错误: 无法将值 '{value}' (类型: {type(value)}) 转换为有效的Decimal\n"
                f"清理后的值: '{str_value if 'str_value' in locals() else '未处理'}'\n"
                f"目标小数位数: {decimal_places}\n"
                f"错误详情: {str(e)}\n"
            )
            logger.info(error_msg)
            raise  # 如果你想继续抛出异常让上层处理，保留这行；否则可以返回默认值
        except Inexact as e:
            # 处理不精确转换错误
            error_msg = (
                f"Decimal舍入错误: 值 '{str_value}' 无法精确转换为{decimal_places}位小数\n"
                f"错误详情: {str(e)}\n"
            )
            logger.info(error_msg)
            # 强制舍入并返回结果
            return decimal_value.quantize(decimal_format, rounding=ROUND_HALF_UP)
        except Exception as e:
            # 处理其他可能的错误
            error_msg = (
                f"转换过程发生意外错误: 处理值 '{value}' (类型: {type(value)}) 时出错\n"
                f"错误类型: {type(e).__name__}\n"
                f"错误详情: {str(e)}\n"
            )
            logger.info(error_msg)
            raise  # 同上，根据需要决定是否继续抛出

    @staticmethod
    def decimal_round (value, precision, rounding_mode=decimal.ROUND_DOWN):
        """
        对数值进行向下取整，支持精度参数为小数（如0.0001表示保留4位小数）

        :param value: 要转换的数值（支持int、float、Decimal类型）
        :param precision: 精度值（可以是小数如0.0001，也可以是整数表示小数位数）
        :param rounding_mode: 取整模式（默认decimal.ROUND_DOWN向下取整，可选decimal.ROUND_UP向上取整）
        :return: 向下取整后的Decimal类型数值
        :raises ValueError: 当precision为非正数或无法解析时抛出
        :raises TypeError: 当value为不支持的类型时抛出
        """
        # 验证取整模式合法性
        valid_modes = {decimal.ROUND_DOWN, decimal.ROUND_UP,decimal.ROUND_CEILING,decimal.ROUND_HALF_UP}
        if rounding_mode not in valid_modes:
            raise ValueError(f"不支持的取整模式，请使用 {valid_modes}")

        # 处理精度参数，将其转换为小数位数
        if isinstance(precision, (int, float, Decimal)):
            # 确保精度为正数
            if precision <= 0:
                raise ValueError("精度必须是正数")

            # 转换为Decimal以便精确处理
            precision_decimal = Decimal(str(precision)) if not isinstance(precision, Decimal) else precision

            # 如果是整数，直接作为小数位数
            if precision_decimal == precision_decimal.to_integral_value():
                decimal_places = int(precision_decimal)  # 整数精度直接作为小数位数
            else:
                # 从小数值解析小数位数（如0.0001 → 4）
                # 将精度转换为10的负幂形式（如0.0001 = 10^-4）
                exponent = precision_decimal.as_tuple().exponent
                decimal_places = -exponent  # 指数的绝对值即为小数位数
        else:
            raise TypeError("精度参数必须是数值类型（int、float、Decimal）")

        # 验证小数位数为非负整数
        if not isinstance(decimal_places, int) or decimal_places < 0:
            raise ValueError(f"无法解析精度值 {precision} 为有效的小数位数")

        # 处理输入数值
        if isinstance(value, Decimal):
            decimal_value = value
        elif isinstance(value, (int, float)):
            decimal_value = Decimal(str(value))  # 先转字符串避免浮点数精度丢失
        else:
            raise TypeError("不支持的数值类型，仅支持int、float、Decimal")

        # 执行取整操作
        # with decimal.localcontext() as ctx:
        #     # ctx.rounding = decimal.ROUND_DOWN
        #     ctx.rounding = rounding_mode  # 应用自定义取整模式
        #     quantizer = Decimal('10') ** (-decimal_places) # 构建精度格式
        #     return decimal_value.quantize(quantizer)

            # 执行取整操作
        with decimal.localcontext() as ctx:
            # 【关键修复】：设置一个足够大的上下文精度（例如 50 位）
            # 否则如果结果位数超过默认的 28 位或被修改过的极小值，会抛出 InvalidOperation
            ctx.prec = 50
            ctx.rounding = rounding_mode

            # 使用更稳健的方式生成量化器
            if decimal_places >= 0:
                quantizer = Decimal(1).scaleb(-decimal_places)
            else:
                quantizer = Decimal(1)  # 或者根据业务逻辑处理负数位

            try:
                return decimal_value.quantize(quantizer)
            except decimal.InvalidOperation:
                # 如果还是失败，尝试先对原值进行粗略舍入再量化
                logger.warning(f"量化失败，尝试强制转换: value={decimal_value}, places={decimal_places}")
                return decimal_value.quantize(quantizer, context=decimal.Context(prec=60))


    @staticmethod
    def get_decimal_places(
            number,
            strict_mode: bool = False,
    ) -> int:
        """
        获取数字的小数位数（支持科学计数法，可选是否保留末尾0）

        :param number: 输入数字（int/float/str/Decimal）
        :param strict_mode: 是否严格保留末尾0（默认False）
        :return: 小数位数
        :raises: ValueError 如果输入不是有效数字
        """
        try:
            # 统一转为 Decimal（兼容科学计数法）
            if isinstance(number, (int, float)):
                dec = Decimal(str(number))
            elif isinstance(number, str):
                dec = Decimal(number)
            elif isinstance(number, Decimal):
                dec = number
            else:
                raise ValueError("输入必须是 int/float/str/Decimal")

            # 获取小数点后的位数（严格模式直接返回）
            exponent = dec.as_tuple().exponent
            decimal_places = -exponent if exponent < 0 else 0

            if strict_mode:
                return decimal_places
            else:
                # 非严格模式：去除末尾的0
                if '.' in str(dec):  # 如果有小数点
                    # 转换为字符串并去除末尾0
                    dec_str = format(dec, 'f').rstrip('0')
                    return len(dec_str.split('.')[1]) if '.' in dec_str else 0
                else:
                    return 0
        except InvalidOperation:
            raise ValueError("无效的数字格式")

    @staticmethod
    def map_grid_level(price):
        """确定价格所在的网格层级"""
        for i, p in enumerate(spot_globals.grid_prices):
            if price <= p:
                return i
        return len(spot_globals.grid_prices) - 1