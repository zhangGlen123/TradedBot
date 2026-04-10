import time
from decimal import Decimal

from binance.cm_futures import CMFutures

from services.coin_futures_api.api_grid_params import GridParams

client = CMFutures(key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H", secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")
symbol="SOLUSD_PERP"
pair="SOLUSD"

# 获取杠杆倍数相关规则
# leverage_rules = client.leverage_brackets(symbol="SOLUSD_PERP", pair="SOLUSD")
# print(leverage_rules)

# 获取交易币对的标记价格
# mark_price = client.mark_price(symbol="SOLUSD_PERP")
# print(mark_price)

# result = client.mark_price(symbol="SOLUSD_PERP")
# item = next(x for x in result if x["symbol"] == "SOLUSD_PERP")
# print( Decimal(item["markPrice"]))

# 获取当前交易对的交易规则
# res = client.exchange_info()
# print(res)

api_grid_params = GridParams()

limit_n = api_grid_params.cal_max_grid_count(
            Decimal("65"),
            Decimal("132.65"),
            Decimal("0.005"),
            Decimal("0.0005")
        )
print(limit_n)

qty_n = api_grid_params.cal_qty_per_grid(
            Decimal("5.8"),
            Decimal("12"),
            Decimal("119"),
            Decimal("65")
        )
print(qty_n)

# limit_n = api_grid_params.cal_max_grid_count()

