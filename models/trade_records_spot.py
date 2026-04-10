from sqlalchemy import Column, Integer, String, Enum, DECIMAL, JSON, DateTime
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

class TradeRecordsSpot(Base):
    __tablename__ = 'trade_records_spot'

    id = Column("id", Integer, primary_key=True, autoincrement=True)
    strategy_uid = Column("strategy_uid", String(255), nullable=True)
    order_id = Column("order_id", String(255), nullable=False)
    client_order_id = Column("client_order_id", String(255), nullable=True)
    symbol = Column("symbol", String(45), nullable=True)
    side = Column("side", Enum('BUY', 'SELL'), nullable=True)
    order_type = Column("order_type", String(20), nullable=True)
    status = Column("status", Enum('NEW','PARTIALLY_FILLED','FILLED','CANCELED','EXPIRED','REJECTED'), nullable=True)
    # 挂单数量
    original_qty = Column("original_qty", DECIMAL(20, 9), nullable=True)
    # 实际成交数量
    executed_qty = Column("executed_qty", DECIMAL(20, 9), nullable=True)
    # 挂单价格
    original_price = Column("original_price", DECIMAL(20, 9), nullable=True)
    # 平均价格（也是实际成交价格）
    avg_price = Column("avg_price", DECIMAL(20, 9), nullable=True)
    # 总成交数量
    cummulative_quote_qty = Column("cummulative_quote_qty", DECIMAL(20, 9), nullable=True)
    # 挂单时的基础币投资额
    pending_base_coin_investment = Column("pending_base_coin_investment", DECIMAL(20, 9), nullable=True)
    # 挂单时的交易币投资额
    pending_trade_coin_investment = Column("pending_trade_coin_investment", DECIMAL(20, 9), nullable=True)
    # 当前剩余的基础币投资额
    now_base_coin_investment = Column("now_base_coin_investment", DECIMAL(20, 9), nullable=True)
    # 当前剩余的交易币投资额
    now_trade_coin_investment = Column("now_trade_coin_investment", DECIMAL(20, 9), nullable=True)

    pending_fee_coin_investment = Column("pending_fee_coin_investment",DECIMAL(20, 9), nullable=True)

    now_fee_coin_investment = Column("now_fee_coin_investment",DECIMAL(20, 9), nullable=True)

    # 配对订单号（如买单对应的卖单）
    pair_order_id = Column("pair_order_id",String(255), nullable=True)
    # 利润
    profit = Column("profit",DECIMAL(20, 9), nullable=True)

    fee = Column("fee", DECIMAL(20, 9), nullable=True)
    fee_coin = Column("fee_coin", String(255), nullable=True)
    # 手续费率
    fee_rate = Column("fee_rate",DECIMAL(20, 9), nullable=True)
    # 手续费折算USDT值
    fee_value_usdt = Column("fee_value_usdt",DECIMAL(20, 9), nullable=True)
    fee_coin_price = Column("fee_coin_price",DECIMAL(20, 9), nullable=True)
    fills = Column("fills", JSON, nullable=True)
    grid_status = Column("grid_status",Enum('ACTIVE', 'FILLED', 'CANCELED'),default='ACTIVE', nullable=True, comment='网格订单状态')
    create_time = Column("create_time", DateTime, default=datetime.now)
    update_time = Column("update_time", DateTime, default=datetime.now, onupdate=datetime.now)

    def __repr__(self):
        return (
            f"<TradeRecordsSpot(id={self.id}, strategy_uid='{self.strategy_uid}', "
            f"order_id='{self.order_id}', client_order_id='{self.client_order_id}', "
            f"symbol='{self.symbol}', side='{self.side}', order_type='{self.order_type}', "
            f"status='{self.status}', original_qty={self.original_qty}, executed_qty={self.executed_qty}, "
            f"original_price={self.original_price}, avg_price={self.avg_price}, "
            f"cummulative_quote_qty={self.cummulative_quote_qty}, fee={self.fee}, "
            f"fee_coin='{self.fee_coin}', grid_status='{self.grid_status}')>"
        )
