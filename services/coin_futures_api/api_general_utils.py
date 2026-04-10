
class ApiGeneralUtils:
    def __init__(self):
        # self.margin_mode = None
        # self.symbol = None
        pass



    def parse_symbol(self,symbol: str) -> dict:
        """
        解析交易对信息（支持 币本位 / U本位 / 现货）

        Returns:
            {
                trade_coin: 交易币 (SOL)
                quote_coin: 计价币 (USDT/USD/BTC...)
                margin_coin: 保证金币种
                is_coin_m: 是否币本位
            }
        """
        symbol = symbol.upper()

        # ===== 币本位 COIN-M =====
        if symbol.endswith("USD_PERP"):
            trade_coin = symbol[:-8]  # SOLUSD_PERP -> SOL
            quote_coin = "USD"
            margin_coin = trade_coin  # 币本位用标的币做保证金
            is_coin_m = True

        # ===== USDT =====
        elif symbol.endswith("USDT"):
            trade_coin = symbol[:-4]
            quote_coin = "USDT"
            margin_coin = "USDT"
            is_coin_m = False

        # ===== USDC =====
        elif symbol.endswith("USDC"):
            trade_coin = symbol[:-4]
            quote_coin = "USDC"
            margin_coin = "USDC"
            is_coin_m = False

        # ===== FDUSD =====
        elif symbol.endswith("FDUSD"):
            trade_coin = symbol[:-5]
            quote_coin = "FDUSD"
            margin_coin = "FDUSD"
            is_coin_m = False

        # ===== 兜底（BTC/ETH/BNB等）=====
        else:
            trade_coin = symbol[:-3]
            quote_coin = symbol[-3:]
            margin_coin = quote_coin
            is_coin_m = False

        return {
            "trade_coin": trade_coin,
            "quote_coin": quote_coin,
            "margin_coin": margin_coin,
            "is_coin_m": is_coin_m,
        }

    def parse_fee_rates(self,trade_category,futures_type):
        if trade_category == "futures" and futures_type == "cm":
            """
            币本位合约 挂单方/吃单方   币本位没有bnb的打折
            0.02000%/0.05000%
            """
            fee_rates = 0.0005
        elif trade_category == "futures" and futures_type == "um":
            """
            U本位合约 挂单方/吃单方
            0.02000% / 0.05000%
            0.01800% / 0.04500%     BNB折扣
            """
            fee_rates = 0.0005
        elif trade_category == "spot":
            """
            挂单方/吃单方
            0.10000% / 0.10000%
            0.07500% / 0.07500%     BNB折扣
            """
            fee_rates = 0.005
        else:
            fee_rates = 0.0

        return fee_rates

