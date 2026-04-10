from binance.cm_futures import CMFutures

client = CMFutures(key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H",
                   secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")

class FundingSignal:
    def fetch_klines_df(self, symbol, interval):
        pass


    def get_funding_data(self, symbol):
        # https://developers.binance.com/docs/zh-CN/derivatives/coin-margined-futures/market-data/rest-api/Get-Funding-Rate-History-of-Perpetual-Futures#http%E8%AF%B7%E6%B1%82
        funding_fee_data = client.funding_rate(symbol)
        # https://developers.binance.com/docs/zh-CN/derivatives/coin-margined-futures/market-data/rest-api/Index-Price-and-Mark-Price#http%E8%AF%B7%E6%B1%82
        funding_data = client.mark_price(symbol)

        for funding_data_info in funding_data:
            symbol = funding_data_info.get("symbol")        # 交易对
            pair = funding_data_info.get("pair")            # 基础标的
            mark_price = funding_data_info.get("markPrice")  # 标记价格
            index_price = funding_data_info.get("indexPrice")    # 指数价格
            estimated_settle_price = funding_data_info.get("estimatedSettlePrice")  # 预估结算价,仅在交割开始前最后一小时有意义
            last_funding_rate = funding_data_info.get("lastFundingRate")  # 最近更新的资金费率,只对永续合约有效，其他合约返回""
            interes_rate = funding_data_info.get("interestRate")        # 标的资产基础利率,只对永续合约有效，其他合约返回""
            next_funding_time = funding_data_info.get("nextFundingTime")  # 下次资金费时间，只对永续合约有效，其他合约返回0
            time = funding_data_info.get("time")  # 更新时间


        for funding_fee_data_info in funding_fee_data:
            symbol = funding_fee_data_info.get("symbol")                # 交易对
            funding_time = funding_fee_data_info.get("fundingTime")     # 资金费时间
            funding_rate = funding_fee_data_info.get("fundingRate")     # 资金费率


if __name__ == '__main__':

    funding_signal = FundingSignal()
    funding_signal.get_funding_data(symbol="SOLUSD_PERP")