from binance.cm_futures import CMFutures

client = CMFutures()

klines = client.klines(
                "SOLUSD_PERP",
                "4h",
                limit=20
            )

print(klines)