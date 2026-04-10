from repositories.account_dao import AccountDAO
from utils.client_utils import ClientUtils
from utils.logger import logger
from utils.general_utils import GeneralUtils
from binance.spot import Spot
from binance.um_futures import UMFutures
from binance.cm_futures import CMFutures
from config import spot_globals, coin_futures_globals
from config import futures_globals

class AccountManager:

    def init_client(self, ACCOUNTS_NAME,strategy_name):
        account_dao = AccountDAO()
        account = account_dao.get_account_by_name(ACCOUNTS_NAME)
        try:
            # 校验 api_key 和 api_secret 是否存在
            if not account.api_key or not account.api_secret:
                logger.info(f"账户 {ACCOUNTS_NAME} 的 api_key 或 api_secret 不完整")
                raise ValueError(f"账户 {ACCOUNTS_NAME} 的 api_key 或 api_secret 不完整")

            if strategy_name == "futures_grid_trading":
                futures_globals.account_api_key = account.api_key
                futures_globals.account_api_secret = account.api_secret
                client = UMFutures(key=account.api_key, secret=account.api_secret)
            elif strategy_name == "grid_trading":
                spot_globals.account_api_key = account.api_key
                spot_globals.account_api_secret = account.api_secret
                client = Spot(api_key=account.api_key, api_secret=account.api_secret)
            elif strategy_name == "coin_futures_grid_trading":
                coin_futures_globals.account_api_key = account.api_key
                coin_futures_globals.account_api_secret = account.api_secret
                client = CMFutures(key=account.api_key, secret=account.api_secret)
            else:
                client = Spot(api_key=account.api_key, api_secret=account.api_secret)

            if client:
                logger.info(f"已登录账户: {ACCOUNTS_NAME}")
            else:
                logger.info("创建币安对象失败")
            # 同步时间
            # self.sync_time(client)
            return client  # 成功后直接返回，无需 break
        except ValueError as ve:
            logger.info(f"输入错误: {ve}，请重新输入...")
        except Exception as e:
            # 捕获其他客户端初始化相关错误（如网络问题、密钥无效等）
            logger.info(f"客户端初始化失败: {e}，请重试...")


    def get_spot_account_balance(self):
        """
        获取当前账户的所有资产余额信息

        :param client: 交易所客户端实例
        :return: 字典格式的余额信息，结构为字典嵌套字典，asset_name是虚拟币的名称，比如：BTC、USDT等
        {
            "asset_name": {
                "total": 总余额(Decimal),
                "available": 可用余额(Decimal),
                "locked": 冻结余额(Decimal)
            },
            ...
        }
        :raises: 目前会抛出所有异常，未来可调整为部分异常不抛出
        """
        try:
            client = ClientUtils.create_client()
            # 调用交易所API获取账户信息
            account_info = client.account() # 官方写法

            # 初始化余额存储字典
            balance_data = {}

            # 处理API返回的余额数据（兼容主流交易所格式）
            if "balances" in account_info:
                for balance in account_info["balances"]:
                    asset = balance.get("asset")
                    if not asset:
                        continue  # 跳过无资产名称的记录

                    # 使用GeneralUtils.to_decimal()转换为Decimal类型，保留8位小数
                    free = GeneralUtils.to_decimal(balance.get("free", "0"), 8)
                    locked = GeneralUtils.to_decimal(balance.get("locked", "0"), 8)
                    total = free + locked  # Decimal类型直接相加

                    # 只记录有实际余额的资产（大于极小数值）
                    if total > GeneralUtils.to_decimal(1e-8, 8):
                        balance_data[asset] = {
                            "total": total,
                            "available": free,
                            "locked": locked
                        }

            logger.info(f"成功获取账户余额，共 {len(balance_data)} 种有效资产")
            return balance_data

        except Exception as e:
            error_msg = f"获取账户余额失败: {str(e)}"
            logger.opt(exception=True).error(error_msg)  # 使用error级别更合适
            raise  # 抛出所有异常，中断程序执行

    def get_futures_account_balance(self):
        """
        获取期货账户的所有资产余额信息 (USDT 永续)

        返回结构：
        {
            "USDT": {
                "total": 总余额(Decimal),
                "available": 可用余额(Decimal),
                "used": 已用保证金(Decimal)
            },
            ...
        }
        """

        try:
            client = ClientUtils.create_client()
            account_info = client.account()  # 获取账户信息
            balance_data = {}

            if "assets" in account_info:
                for asset in account_info["assets"]:
                    asset_name = asset.get("asset")
                    if not asset_name:
                        continue

                    total = GeneralUtils.to_decimal(asset.get("walletBalance", 0), 8)
                    available = GeneralUtils.to_decimal(asset.get("availableBalance", 0), 8)
                    used = total - available

                    if total > GeneralUtils.to_decimal(1e-8, 8):
                        balance_data[asset_name] = {
                            "total": total,
                            "available": available,
                            "used": used
                        }

            logger.info(f"成功获取期货账户余额，共 {len(balance_data)} 种有效资产")
            return balance_data

        except Exception as e:
            error_msg = f"获取期货账户余额失败: {str(e)}"
            logger.opt(exception=True).error(error_msg)
            raise

    def print_account_balance(self,client):
        """
        获取当前账户余额并直接打印在控制台

        :param client: 交易所客户端实例
        """
        try:
            # 调用交易所API获取账户信息
            account_info = client.account()

            # 筛选有实际余额的资产
            valid_assets = []
            if "balances" in account_info:
                for balance in account_info["balances"]:
                    asset = balance.get("asset")
                    if not asset:
                        continue  # 跳过无资产名称的记录

                    # 计算各类余额
                    free = float(balance.get("free", 0))
                    locked = float(balance.get("locked", 0))
                    total = free + locked

                    # 只保留有实际价值的资产（大于极小值）
                    if total > 1e-8:
                        valid_assets.append({
                            "asset": asset,
                            "total": round(total, 8),
                            "available": round(free, 8),
                            "locked": round(locked, 8)
                        })

            # 打印结果
            print("\n" + "=" * 50)
            print(f"账户资产信息 - 共 {len(valid_assets)} 种有效资产")
            print("-" * 50)
            print(f"{'资产名称':<10} | {'总余额':<15} | {'可用余额':<15} | {'冻结余额':<15}")
            print("-" * 50)

            for asset in valid_assets:
                print(f"{asset['asset']:<10} | {asset['total']:<15} | {asset['available']:<15} | {asset['locked']:<15}")

            print("=" * 50 + "\n")

        except Exception as e:
            print(f"\n获取账户余额失败: {str(e)}\n")

    def get_available_balances(self,account_balance_data):
        """提取各币种可用余额"""
        available_balances = {
            asset: details["available"]
            for asset, details in account_balance_data.items()
        }

        return available_balances

    def get_locked_balances(self,account_balance_data) -> dict:
        """提取各币种冻结金额"""
        locked_balances = {
            asset: details["locked"]
            for asset, details in account_balance_data.items()
        }

        return locked_balances

    def get_total_balances(self,account_balance_data) -> dict:
        """提取各币种总金额"""
        total_balances = {
            asset: details["total"]
            for asset, details in account_balance_data.items()
        }

        return total_balances

    def print_balances(self, available=None, locked=None, total=None):
        """打印三类余额"""

        if available is not None:
            print("各币种可用余额：")
            for asset, balance in available.items():
                print(f"{asset}: {balance}")
            print()

        if locked is not None:
            print("冻结金额：")
            for asset, balance in locked.items():
                print(f"{asset}: {balance}")
            print()

        if total is not None:
            print("总金额：")
            for asset, balance in total.items():
                print(f"{asset}: {balance}")
            print()
