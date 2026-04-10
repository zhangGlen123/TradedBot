import json
from decimal import Decimal

from binance.cm_futures import CMFutures
from binance.error import ClientError, ServerError
from binance.spot import Spot

from binance.um_futures import UMFutures


from repositories.account_dao import AccountDAO
from utils.general_utils import GeneralUtils
from utils.logger import logger



class ApiClientUtils:
    """Binance客户端工具类（纯工具类，无实例状态依赖）"""
    # def __init__(self,ctx):
    #     self.ctx = ctx

    def get_balances(self, client, trade_category, futures_type=None):
        """
        统一获取余额的方法
        """
        if trade_category == "spot":
            return self._get_spot_balance(client)
        elif trade_category == "futures":
            # 币安 SDK 中，UM 和 CM 的 account() 返回结构高度相似，但字段可能略有差异
            return self._get_futures_balance(client)
        else:
            raise ValueError("不支持的交易类型")


    def api_to_decimal(self,value, default="0"):
        """安全转换 Decimal 的工具方法"""
        try:
            if value is None or value == "":
                return Decimal(default)
            # 强制转为字符串再处理，防止浮点数精度干扰
            return Decimal(str(value))
        except:
            return Decimal(default)

    def _get_spot_balance(self, client):
        account_info = client.account()
        balance_list = []
        if "balances" in account_info:
            for balance in account_info["balances"]:
                # 使用安全转换
                free = self.api_to_decimal(balance.get("free"))
                locked = self.api_to_decimal(balance.get("locked"))
                total = free + locked

                if total > Decimal("0.00000001"):
                    balance_list.append({
                        "asset": balance.get("asset"),
                        "total": "{:.8f}".format(total),  # 使用字符串格式化更安全
                        "available": "{:.8f}".format(free),
                        "locked": "{:.8f}".format(locked),
                        "type": "Spot"
                    })
        return balance_list

    def _get_futures_balance(self, client):
        account_info = client.account()
        balance_list = []
        if "assets" in account_info:
            for asset in account_info["assets"]:
                # 使用安全转换：从 walletBalance 和 availableBalance 获取
                total = self.api_to_decimal(asset.get("walletBalance"))
                available = self.api_to_decimal(asset.get("availableBalance"))
                used = total - available

                if total > Decimal("0.00000001"):
                    balance_list.append({
                        "asset": asset.get("asset"),
                        "total": "{:.8f}".format(total),
                        "available": "{:.8f}".format(available),
                        "locked": "{:.8f}".format(used),
                        "type": "Futures"
                    })
        return balance_list


    def new_client_low(self,account_name,tradeCategory,futuresType):
        account_dao = AccountDAO()
        account = account_dao.get_account_by_name(account_name)

        if  tradeCategory == "spot":
            client = Spot(api_key=account.api_key, api_secret=account.api_secret)
        elif tradeCategory == "futures":
            if futuresType == "um":
                client = UMFutures(key=account.api_key, secret=account.api_secret)
            elif futuresType == "cm":
                client = CMFutures(key=account.api_key, secret=account.api_secret)
        else:
            client = CMFutures(key=account.api_key, secret=account.api_secret)

        return client

    def new_client(self,account_name, tradeCategory, futuresType):
        account_dao = AccountDAO()
        account = account_dao.get_account_by_name(account_name)
        if not account:
            raise Exception(f"未找到账户配置: {account_name}")

        if tradeCategory == "spot":
            # 现货使用 Spot 库
            return Spot(api_key=account.api_key, api_secret=account.api_secret)
        elif tradeCategory == "futures":
            if futuresType == "um":
                return UMFutures(key=account.api_key, secret=account.api_secret)
            elif futuresType == "cm":
                return CMFutures(key=account.api_key, secret=account.api_secret)

        raise ValueError(f"无效的交易分类或合约类型: {tradeCategory} - {futuresType}")


    def create_client(self,account_name,strategy_name):
        account_dao = AccountDAO()
        account = account_dao.get_account_by_name(account_name)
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

    def get_market_price(self, client, symbol: str) -> Decimal:
        """
        获取交易对最新价格 (兼容 现货、U本位合约、币本位合约)

        :param client: Spot, UMFutures 或 CMFutures 客户端实例
        :param symbol: 交易对名称 (如 BTCUSDT, BTCUSD_PERP 等)
        :return: Decimal 格式的最新价格
        """
        try:
            # 调用币安 SDK 统一接口 ticker_price
            # 注意：某些 SDK 版本中 CMFutures 可能需要使用 ticker_price(symbol=symbol)
            res = client.ticker_price(symbol=symbol)

            # 1. 结构兼容性处理：
            # 币本位 (CM) 通常返回列表: [{"symbol": "...", "price": "..."}]
            # 现货 (Spot) 和 U本位 (UM) 通常返回字典: {"symbol": "...", "price": "..."}
            if isinstance(res, list):
                if not res:
                    raise ValueError(f"交易对 {symbol} 返回数据为空")
                data = res[0]
            else:
                data = res

            # 2. 提取价格字段
            price_str = data.get("price")

            if price_str is None:
                # 兼容性备选：某些极少数接口可能会返回 "lastPrice"
                price_str = data.get("lastPrice")

            if price_str is None:
                raise KeyError(f"接口返回数据中未找到 'price' 字段: {res}")

            # 3. 安全转换为 Decimal (先转 str 防止浮点精度问题)
            return Decimal(str(price_str))

        except Exception as e:
            # 建议换成你项目中的 logger.error(f"获取价格失败: {e}")
            print(f"获取交易对 {symbol} 最新价格失败: {str(e)}")
            raise e

    def get_mark_price(self, client, symbol: str) -> Decimal:
        """
        获取标记价格 (兼容 U本位 和 币本位)

        :param client: UMFutures 或 CMFutures 客户端实例
        :param symbol: 交易对名称 (如 BTCUSDT 或 BTCUSD_PERP)
        :return: Decimal 格式的标记价格
        """
        try:
            # 调用币安 SDK 接口
            res = client.mark_price(symbol=symbol)

            # 1. 兼容性处理：
            # 币本位 (CM) 通常返回的是 List[Dict] -> [{...}]
            # U本位 (UM) 通常返回的是 Dict -> {...}
            if isinstance(res, list):
                if len(res) == 0:
                    raise ValueError(f"未找到交易对 {symbol} 的数据")
                # 取匹配 symbol 的数据，或者直接取第一个（因为传了 symbol 参数）
                data = res[0]
            else:
                data = res

            # 2. 提取标记价格字段
            mark_price_str = data.get("markPrice")

            if mark_price_str is None:
                raise KeyError(f"接口返回数据中未找到 'markPrice' 字段: {res}")

            # 3. 转换为 Decimal
            return Decimal(str(mark_price_str))

        except Exception as e:
            # 此处可以替换为你项目中的 logger.error
            print(f"获取 {symbol} 标记价格异常: {str(e)}")
            raise e

    def get_trading_rules(self,client,symbol):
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
            exchange_info = client.exchange_info()  # 获取所有交易对信息
            symbol_info = next((s for s in exchange_info['symbols'] if s['symbol'] == symbol), None)
            if not symbol_info:
                raise ValueError(f"未找到交易对 {symbol} 的信息")

            # 初始化规则字典
            rules = {
                'symbol': symbol,
                "pair":symbol_info.get('pair', ""),   # 标的交易对
                'contract_size': int(symbol_info.get('contractSize', 1)),  # 币本位面值
                'price_precision': int(symbol_info.get('pricePrecision', 0)),  # 价格位精度
                'quantity_precision': int(symbol_info.get('quantityPrecision', 0)),  # 数量位精度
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


    def update_market_price(self,client,symbol,strategy_name) -> Decimal:
        """
        获取最新市场价格（静态方法，无实例依赖）

        参数:
            client: Binance客户端实例
            symbol: 交易对（如"BTCUSDT"）

        返回:
            Decimal: 最新价格
        """

        try:
            # 根据策略选择不同客户端方法
            if strategy_name == "futures_grid_trading":
                # Futures API (binance-futures-connector)
                ticker = client.ticker_price(symbol=symbol)  # UMFutures / CMFutures 都有 ticker_price
                result = Decimal(ticker['price'])
            elif strategy_name == "coin_futures_grid_trading":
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

    def get_all_trading_symbols(self, client):
        """
        获取所有交易中的交易对名称列表 (兼容现货、UM、CM)
        """
        try:
            # 调用交易所接口
            exchange_info = client.exchange_info()

            symbols = []
            for s in exchange_info.get('symbols', []):
                # 1. 获取状态 (兼容 Spot/UM/CM)
                status = s.get('status') or s.get('contractStatus')

                if status == 'TRADING':
                    symbol_name = s.get('symbol')

                    # 2. 获取合约类型 (现货没有这个字段，返回 None)
                    contract_type = s.get('contractType')

                    # 💡 逻辑判断：
                    # 如果没有 contractType（说明是现货），直接添加
                    # 如果有 contractType 且是 PERPETUAL（永续），才添加
                    if not contract_type or contract_type == 'PERPETUAL':
                        symbols.append(symbol_name)

            # 排序
            symbols.sort()

            logger.info(f"成功获取有效交易对数量: {len(symbols)}")
            return symbols

        except Exception as e:
            logger.error(f"从交易所获取交易对列表失败: {str(e)}", exc_info=True)
            raise



if __name__ == '__main__':
    coin_client = CMFutures(key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H", secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")
    spot_client = Spot(api_key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H", api_secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")


    ac = ApiClientUtils()
    # symbol = ac.get_all_trading_symbols(client)
    # mark_price = ac.get_mark_price(client,"SOLUSD_PERP")
    # print(mark_price)
    price = ac.get_market_price(coin_client, "SOLUSD_PERP")
    print(price)
    spot_price = ac.get_market_price(spot_client, "SOLUSDT")
    print(spot_price)

