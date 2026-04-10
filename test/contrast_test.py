from binance.cm_futures import CMFutures
from binance.spot import Spot
from binance.um_futures import UMFutures

coin_client = CMFutures(key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H",
                        secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")
spot_client = Spot(api_key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H",
                   api_secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")
futures_client = UMFutures(key="X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H",
                   secret="cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr")


