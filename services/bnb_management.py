from decimal import Decimal
from binance.error import ClientError
from utils.client_utils import ClientUtils
from utils.enums import SIDE_BUY, ORDER_TYPE_MARKET
from utils.logger import logger


class BNBManagement():

    def __init__(self):
        self.total_fees = Decimal('0')

    def check_and_buy_bnb(self):
        """检查BNB余额并自动补仓"""

        client = ClientUtils.create_client()

        accet = "BNB"
        symbol= accet + "USDT"

        # 获取BNB可用余额
        bnb_balance = self.get_asset_balance(client, accet)

        if bnb_balance is None:
            logger.warning("获取BNB余额失败，跳过补仓逻辑")
            return None
        elif bnb_balance < Decimal("0.02"):

            try:
                order = client.new_order(
                    symbol=symbol,
                    side=SIDE_BUY,
                    type=ORDER_TYPE_MARKET,
                    quantity=Decimal("0.02")  # 或 quoteOrderQty=Decimal("10") 用 10 USDT 买
                )
                if order['status'] == 'FILLED':
                    if order and 'fills' in order:
                        # 累加所有填充的手续费
                        for fill in order['fills']:
                            commission = Decimal(fill.get('commission', '0'))
                            self.total_fees += commission  # 加上购买bnb的bnb手续费

                    return order.get("orderId")
            except ClientError as e:
                # 官方SDK异常类型
                if "insufficient balance" in str(e).lower():
                    logger.warning("⚠️ 账户余额不足，无法补仓BNB！请充值USDT后重试。")
                else:
                    logger.error(f"❌ BNB补仓失败（ClientError）: {e}")
            except Exception as e:
                logger.info(f"❌ BNB补仓失败: {e}")

    def get_asset_balance(self, client, asset):
        """获取资产余额"""
        try:
            account_info = client.account()  # Spot官方方法
            for b in account_info['balances']:
                if b['asset'] == asset:
                    return Decimal(b.get('free', '0'))
            logger.warning(f"⚠️ 未在账户中找到资产 {asset}，可能是拼写错误或账户未激活此币种")
            return None
        except ClientError as e:
            if e.status_code == 429:
                logger.warning("接口限频，请稍后重试")
            else:
                logger.error(f"币安接口错误: {e}")
            return None
        except Exception as e:
            logger.error(f"获取{asset}余额失败: {e}")
            return None

