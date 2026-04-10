class OrderTimeout(Exception):
    """Binance -1007 下单超时，订单状态不确定"""
    pass