from sqlalchemy import Column, Integer, String, Enum, DECIMAL, JSON, DateTime
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

class TradeRecordsCoinFutures(Base):
    __tablename__ = 'trade_records_coin_futures'

    id = Column("id", Integer, primary_key=True, autoincrement=True)
    strategy_uid = Column("strategy_uid", String(255), nullable=True)
    position_uid = Column("position_uid", String(255), nullable=True)
    position_side = Column("position_side", String(255), nullable=True)
    position_mode = Column("position_mode", String(255), nullable=True)
    # position_mode = Column(
    #     "position_mode",
    #     Enum('ONEWAY', 'SINGLE', 'BOTH', 'HEDGE'),
    #     nullable=True,
    #     comment="仓位模式：单向/对冲"
    # )


    order_id = Column("order_id", String(255), nullable=True)
    client_order_id = Column("client_order_id", String(255), nullable=True)
    symbol = Column("symbol", String(45), nullable=True)

    side = Column("side", Enum('BUY', 'SELL'), nullable=True)
    order_type = Column("order_type", String(20), nullable=True)
    order_margin = Column("order_margin", DECIMAL(20, 9), nullable=True)
    status = Column("status", Enum('NEW','PARTIALLY_FILLED','FILLED','CANCELED','EXPIRED','REJECTED'), nullable=True)

    original_qty = Column("original_qty", DECIMAL(20, 9), nullable=True)
    executed_qty = Column("executed_qty", DECIMAL(20, 9), nullable=True)
    original_price = Column("original_price", DECIMAL(20, 9), nullable=True)
    avg_price = Column("avg_price", DECIMAL(20, 9), nullable=True)
    cummulative_quote_qty = Column("cummulative_quote_qty", DECIMAL(20, 9), nullable=True)
    net_quote_qty = Column("net_quote_qty", DECIMAL(20, 9), nullable=True)
    entry_price = Column("entry_price", DECIMAL(20, 9), nullable=True)
    used_margin = Column("used_margin", DECIMAL(20, 9), nullable=True)
    released_margin = Column("released_margin", DECIMAL(20, 9), nullable=True)


    fee = Column("fee", DECIMAL(20, 9), nullable=True)
    fee_coin = Column("fee_coin", String(255), nullable=True)
    fee_rate = Column("fee_rate", DECIMAL(20, 9), nullable=True)
    fee_value_usdt = Column("fee_value_usdt", DECIMAL(20, 9), nullable=True)
    fee_coin_price = Column("fee_coin_price", DECIMAL(20, 9), nullable=True)

    fills = Column("fills", JSON, nullable=True)

    pair_order_id = Column("pair_order_id", String(255), nullable=True)
    profit = Column("profit", DECIMAL(20, 9), nullable=True)

    grid_status = Column("grid_status", Enum('ACTIVE','FILLED','CANCELED'), nullable=True)

    pending_long_base_coin_investment = Column("pending_long_base_coin_investment", DECIMAL(20,9), nullable=True)
    pending_long_trade_coin_investment = Column("pending_long_trade_coin_investment", DECIMAL(20,9), nullable=True)
    now_long_base_coin_investment = Column("now_long_base_coin_investment", DECIMAL(20,9), nullable=True)
    now_long_trade_coin_investment = Column("now_long_trade_coin_investment", DECIMAL(20,9), nullable=True)

    pending_fee_coin_investment = Column("pending_fee_coin_investment", DECIMAL(20,9), nullable=True)
    now_fee_coin_investment = Column("now_fee_coin_investment", DECIMAL(20,9), nullable=True)

    pending_short_base_coin_investment = Column("pending_short_base_coin_investment", DECIMAL(20,9), nullable=True)
    pending_short_trade_coin_investment = Column("pending_short_trade_coin_investment", DECIMAL(20,9), nullable=True)
    now_short_base_coin_investment = Column("now_short_base_coin_investment", DECIMAL(20,9), nullable=True)
    now_short_trade_coin_investment = Column("now_short_trade_coin_investment", DECIMAL(20,9), nullable=True)

    create_time = Column("create_time", DateTime, default=datetime.now)
    update_time = Column("update_time", DateTime, default=datetime.now, onupdate=datetime.now)

    reduce_only = Column("reduce_only", Integer, nullable=True)
    close_position = Column("close_position", Integer, nullable=True)

    stop_price = Column("stop_price", DECIMAL(20, 9), nullable=True)
    working_type = Column("working_type", String(255), nullable=True)
    order_role = Column("order_role", String(45), nullable=True)
    role_action_side = Column("role_action_side", String(45), nullable=True)

    def __repr__(self):
        return (
            f"<TradeRecordsCoinFutures(id={self.id}, strategy_uid='{self.strategy_uid}', "
            f"order_id='{self.order_id}', client_order_id='{self.client_order_id}', "
            f"symbol='{self.symbol}', side='{self.side}', order_type='{self.order_type}', "
            f"status='{self.status}', original_qty={self.original_qty}, executed_qty={self.executed_qty}, "
            f"original_price={self.original_price}, avg_price={self.avg_price}, "
            f"cummulative_quote_qty={self.cummulative_quote_qty}, fee={self.fee}, "
            f"fee_coin='{self.fee_coin}', grid_status='{self.grid_status}')>"
        )
