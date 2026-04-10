from sqlalchemy import Column, BigInteger, String, DateTime, DECIMAL
from datetime import datetime
from config.db_connect_session import Base


class AccountAsset(Base):
    __tablename__ = "accounts_assets"

    id = Column("id", BigInteger, primary_key=True, autoincrement=True)
    strategy_uid = Column("strategy_uid", String(255))
    account_name = Column("account_name", String(45))
    timestamp = Column("timestamp", DateTime)
    base_coin = Column("base_coin", String(20))
    base_coin_balance = Column("base_coin_balance", DECIMAL(30, 10))
    init_base_coin_balance = Column("init_base_coin_balance", DECIMAL(20, 9))
    base_coin_investment = Column("base_coin_investment", DECIMAL(20, 9))
    init_base_coin_investment = Column("init_base_coin_investment", DECIMAL(20, 9))
    init_base_coin_price = Column("init_base_coin_price", DECIMAL(20, 9))
    trade_coin = Column("trade_coin", String(20))
    trade_coin_balance = Column("trade_coin_balance", DECIMAL(30, 10))
    init_trade_coin_balance = Column("init_trade_coin_balance", DECIMAL(20, 9))
    trade_coin_investment = Column("trade_coin_investment", DECIMAL(20, 9))
    init_trade_coin_investment = Column("init_trade_coin_investment", DECIMAL(20, 9))
    init_trade_coin_price = Column("init_trade_coin_price", DECIMAL(20, 9))
    fee_coin = Column("fee_coin", String(20))
    fee_balance = Column("fee_balance", DECIMAL(30, 10))
    init_fee_balance = Column("init_fee_balance", DECIMAL(20, 9))
    init_fee_coin_price = Column("init_fee_coin_price", DECIMAL(20, 9))
    total_used_fee =Column("total_used_fee", DECIMAL(20, 9))
    total_used_fee_value_usdt = Column("total_used_fee_value_usdt", DECIMAL(20, 9))
    investment_amount = Column("investment_amount", DECIMAL(30, 10))
    cost_including_fee = Column("cost_including_fee", DECIMAL(30, 10))
    cost_excluding_fee = Column("cost_excluding_fee", DECIMAL(30, 10))
    avg_cost = Column("avg_cost", DECIMAL(30, 10))
    profit_loss = Column("profit_loss", DECIMAL(30, 10))
    grid_profit = Column("grid_profit", DECIMAL(20, 9))
    matched_order_id = Column("matched_order_id", String(45))
    created_at = Column("created_at", DateTime, default=datetime.now)

    def __repr__(self):
        return (
            f"<AccountAsset(id={self.id}, strategy_uid='{self.strategy_uid}', "
            f"base_coin='{self.base_coin}', trade_coin='{self.trade_coin}', "
            f"profit_loss={self.profit_loss}, created_at={self.created_at})>"
        )
