from pydantic import BaseModel
from typing import Optional

# 1. 定义前端传参的数据模型 (根据你之前的页面需求)
class BaseStrategyConfig(BaseModel):
    strategyId: str             # 策略id
    strategyName: str           # 策略名称
    accountName: str            # 账户名
    tradeCategory:str           # 交易类型  现货还是期货
    futuresType: str            # 期货类型  u本位还是币本位
    marginMode: str             # 保证金模式 逐仓还是全仓

    symbol: str                 # 交易对
    gridMode: str               # 网格价格模式，等差还是等比
    quantityMode: str           # 网格交易数量模式 要能统一一个数量，也能接受动态增减数量
    priceUpper: float           # 网格最大值
    priceLower: float           # 网格最小值
    gridCount: int              # 网格总数
    baseQuantity: int           # 每个价格点交易数量
    leverage: str               # 杠杆倍数
    positionMode: str           # 仓位模式
    positionSide: str           # 仓位方向

    # futuresName: str            #

    # contractCategory: str       # 合约类别 币本位还是U本位
    # contractType: str           # 交易类型  永续还是交割




    # quantityRate：float

    investment: float           # 投资额

    marginType: str             # 保证金类型
    leverage: int               # 杠杆倍数
    positionMode: str           # 仓位模式
    positionSide: str           # 仓位方向


    triggerPrice: Optional[float] = 0.0     # 触发价
    takeProfitPrice: Optional[float] = None # 止盈价格
    stopLossPrice: Optional[float] = None   # 止损价格
    liquidationPrice: Optional[float] = None # 强平价格


