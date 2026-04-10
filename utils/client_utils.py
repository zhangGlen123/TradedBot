from decimal import Decimal

from binance.cm_futures import CMFutures
from binance.error import ClientError, ServerError
from binance.spot import Spot

from binance.um_futures import UMFutures

from config import spot_globals, coin_futures_globals
from config import futures_globals
from utils.general_utils import GeneralUtils
from utils.logger import logger



class ClientUtils:
    """Binance客户端工具类（纯工具类，无实例状态依赖）"""

    @staticmethod
    def update_market_price(symbol) -> Decimal:
        """
        获取最新市场价格（静态方法，无实例依赖）

        参数:
            client: Binance客户端实例
            symbol: 交易对（如"BTCUSDT"）

        返回:
            Decimal: 最新价格
        """
        client = ClientUtils.create_client()
        try:
            # 根据策略选择不同客户端方法
            if futures_globals.current_strategy_name == "futures_grid_trading":
                # Futures API (binance-futures-connector)
                ticker = client.ticker_price(symbol=symbol)  # UMFutures / CMFutures 都有 ticker_price
                result = Decimal(ticker['price'])
            elif coin_futures_globals.current_strategy_name == "coin_futures_grid_trading":
                # Futures API (binance-futures-connector)
                ticker = client.ticker_price(symbol=symbol)
                # 取第一个元素
                first_item = ticker[0]
                result= Decimal(first_item['price'])
            else:
                # Spot API (binance-connector)
                # ticker = client.get_symbol_ticker(symbol=symbol)  # Spot 有 get_symbol_ticker
                ticker = client.ticker_price(symbol=symbol)
                result = Decimal(ticker['price'])

            return result

        except (ClientError, ServerError, TimeoutError, ConnectionResetError, ConnectionError) as e:
            # tenacity 会处理重试
            logger.error(f"获取当前交易币最新市场价格的时候出错,错误原因{e}")
            raise e

    @staticmethod
    def create_client():
        try:
            if futures_globals.current_strategy_name == "futures_grid_trading":
                client = UMFutures(key=futures_globals.account_api_key, secret=futures_globals.account_api_secret,base_url="https://fapi.binance.com")# 强制 Futures 正确 endpoint
            elif coin_futures_globals.current_strategy_name == "coin_futures_grid_trading":
                client = CMFutures(key=coin_futures_globals.account_api_key, secret=coin_futures_globals.account_api_secret)
            elif spot_globals.current_strategy_name == "grid_trading":
                client = Spot(api_key=spot_globals.account_api_key, api_secret=spot_globals.account_api_secret)
            else:
                client = UMFutures(key=futures_globals.account_api_key, secret=futures_globals.account_api_secret,base_url="https://fapi.binance.com" )# 强制 Futures 正确 endpoint

            if client:
                # logger.info(f"已登录账户: {ACCOUNTS_NAME}")
                pass
            else:
                logger.info("创建币安对象失败")

            return client  # 成功后直接返回，无需 break
        except ValueError as ve:
            logger.info(f"输入错误: {ve}，请重新输入...")
        except Exception as e:
            # 捕获其他客户端初始化相关错误（如网络问题、密钥无效等）
            logger.info(f"客户端初始化失败: {e}，请重试...")


    @staticmethod
    def get_trading_rules(symbol):
        """
        获取指定交易对的交易规则（步长、最小数量、最大数量等）

        参数:
            symbol: 交易对（如 'CRVUSDT'）

        返回:
            字典，包含交易对的关键规则：
            {
                'lot_size': {                # 数量相关规则
                    'min_qty': 最小交易数量,
                    'max_qty': 最大交易数量,
                    'step_size': 数量步长（精度）
                },
                'price_filter': {            # 价格相关规则
                    'min_price': 最小单价,
                    'max_price': 最大单价,
                    'tick_size': 价格步长（精度）
                },
                'min_notional': 最小交易金额  # 如 10 USDT（部分交易所）
            }
        """
        try:
            # 调用交易所API获取交易对信息
            client = ClientUtils.create_client()
            exchange_info = client.exchange_info()  # 获取所有交易对信息
            symbol_info = next((s for s in exchange_info['symbols'] if s['symbol'] == symbol), None)
            if not symbol_info:
                raise ValueError(f"未找到交易对 {symbol} 的信息")

            # 初始化规则字典
            rules = {
                'lot_size': {},
                'price_filter': {},
                'min_notional': Decimal('0')
            }

            # 解析过滤器规则
            for filter_item in symbol_info.get('filters', []):
                filter_type = filter_item.get('filterType')

                # 处理数量规则（LOT_SIZE）
                if filter_type == 'LOT_SIZE':
                    rules['lot_size'] = {

                        'min_qty': GeneralUtils.to_decimal(filter_item.get('minQty', 0), 8),
                        'max_qty': GeneralUtils.to_decimal(filter_item.get('maxQty', 0), 9),
                        'step_size': GeneralUtils.to_decimal(filter_item.get('stepSize', 0), 9),
                    }

                # 处理价格规则（PRICE_FILTER）
                elif filter_type == 'PRICE_FILTER':
                    rules['price_filter'] = {

                        'min_price': GeneralUtils.to_decimal(filter_item.get('minPrice', 0), 9),
                        'max_price': GeneralUtils.to_decimal(filter_item.get('maxPrice', 0), 9),
                        'tick_size': GeneralUtils.to_decimal(filter_item.get('tickSize', 0), 9),
                    }

                # 处理最小交易金额（NOTIONAL）
                elif filter_type in ('NOTIONAL', 'MIN_NOTIONAL'):
                    # rules['min_notional'] = float(filter_item.get('minNotional', 0))
                    rules['max_notional'] = GeneralUtils.to_decimal(filter_item.get('maxNotional', 0), 9)
                    rules['min_notional'] = GeneralUtils.to_decimal(filter_item.get('minNotional', 0), 9)

            # 验证关键规则是否存在
            if not rules['lot_size']:
                logger.warning(f"交易对 {symbol} 未找到 LOT_SIZE 规则")
            if not rules['price_filter']:
                logger.warning(f"交易对 {symbol} 未找到 PRICE_FILTER 规则")

            logger.info(f"成功获取交易对 {symbol} 的交易规则")
            return rules

        except Exception as e:
            logger.error(f"获取交易对 {symbol} 规则失败: {str(e)}", exc_info=True)
            raise
