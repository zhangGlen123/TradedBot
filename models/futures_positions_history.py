from sqlalchemy import Column, BigInteger, String, Enum, DECIMAL, Integer, DateTime
from datetime import datetime
from config.db_connect_session import Base


class FuturesPositionsHistory(Base):
    __tablename__ = "futures_positions_history"

    id = Column("id", BigInteger, primary_key=True, autoincrement=True)

    strategy_uid = Column("strategy_uid", String(255), nullable=True)
    position_uid = Column("position_uid", String(255), nullable=True, comment="仓位唯一 UID（同一仓位会有多条变化记录）")
    symbol = Column("symbol", String(20), nullable=True)

    position_mode = Column(
        "position_mode",
        Enum('ONEWAY', 'SINGLE', 'BOTH', 'HEDGE'),
        nullable=True,
        comment="持仓模式"
    )
    position_side = Column(
        "position_side",
        Enum('LONG', 'SHORT', 'BOTH'),
        nullable=True,
        comment="持仓方向"
    )
    margin_type = Column(
        "margin_type",
        Enum('CROSSED', 'ISOLATED'),
        nullable=True,
        comment="保证金模式"
    )

    leverage = Column("leverage", Integer, default=1)

    position_amt = Column("position_amt", DECIMAL(20, 9), default=0, comment="变化后的持仓数量")
    entry_price = Column("entry_price", DECIMAL(20, 9), default=0, comment="变化后的开仓均价")
    mark_price = Column("mark_price", DECIMAL(20, 9), nullable=True)
    liquidation_price = Column("liquidation_price", DECIMAL(20, 9), nullable=True)
    unrealized_profit = Column("unrealized_profit", DECIMAL(20, 9), default=0)
    notional_value = Column("notional_value", DECIMAL(20, 9), nullable=True)
    margin_ratio = Column("margin_ratio", DECIMAL(20, 9), nullable=True)
    position_margin = Column("position_margin", DECIMAL(20, 9), nullable=True)
    isolated_wallet = Column("isolated_wallet", DECIMAL(20, 9), nullable=True)

    adl = Column("adl", Integer, nullable=True, comment="自动减仓等级")

    change_type = Column(
        "change_type",
        Enum('OPEN', 'ADD', 'REDUCE', 'CLOSE', 'LIQUIDATION', 'FUNDING_FEE', 'MARK_UPDATE', 'SYSTEM_UPDATE'),
        nullable=True,
        comment=(
            "记录变化类型：\n"
            "OPEN=开仓\nADD=加仓\nREDUCE=部分平仓\nCLOSE=完全平仓\n"
            "LIQUIDATION=强平\nFUNDING_FEE=资金费扣除\n"
            "MARK_UPDATE=标记价格波动\nSYSTEM_UPDATE=系统快照"
        )
    )

    change_order_id = Column("change_order_id", String(255), nullable=True, comment="产生本次变化的订单 ID")
    change_qty = Column("change_qty", DECIMAL(20, 9), nullable=True, comment="本次变化数量（正=加仓，负=减仓）")
    change_profit = Column("change_profit", DECIMAL(20, 9), nullable=True, comment="本次释放收益（平仓时）")
    change_fee_asset = Column("change_fee_asset", String(255), nullable=True, comment="交易手续费币种")
    change_fee = Column("change_fee", DECIMAL(20, 9), nullable=True, comment="交易手续费")
    change_timestamp = Column("change_timestamp", BigInteger, nullable=True, comment="事件时间（毫秒）")

    update_ts = Column("update_ts", BigInteger, nullable=True, comment="来自 Binance 的 update time")

    created_at = Column("created_at", DateTime, default=datetime.now, comment="入库时间")

    def __repr__(self):
        return (
            f"<FuturesPositionsHistory(id={self.id}, symbol='{self.symbol}', "
            f"position_side='{self.position_side}', change_type='{self.change_type}', "
            f"position_amt={self.position_amt}, entry_price={self.entry_price}, "
            f"change_qty={self.change_qty}, change_profit={self.change_profit})>"
        )
