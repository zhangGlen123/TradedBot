from sqlalchemy import Column, BigInteger, String, Enum, DECIMAL, Integer, DateTime
from datetime import datetime
from config.db_connect_session import Base


class FuturesPositions(Base):
    __tablename__ = "futures_positions"

    id = Column("id", BigInteger, primary_key=True, autoincrement=True)

    strategy_uid = Column("strategy_uid", String(255), nullable=True)
    position_uid = Column("position_uid", String(255), nullable=True)
    symbol = Column("symbol", String(20), nullable=True)
    position_margin = Column("position_margin", DECIMAL(20, 9), nullable=True)
    position_mode = Column(
        "position_mode",
        Enum('ONEWAY', 'SINGLE', 'BOTH', 'HEDGE'),
        nullable=True,
        comment="仓位模式：单向/对冲"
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
    position_amt = Column("position_amt", DECIMAL(20, 9), default=0)
    entry_price = Column("entry_price", DECIMAL(20, 9), default=0)
    unrealized_profit = Column("unrealized_profit", DECIMAL(20, 9), default=0)
    isolated_margin = Column("isolated_margin", DECIMAL(20, 9), nullable=True)

    position_status = Column(
        "position_status",
        Enum('OPEN', 'CLOSED'),
        nullable=True
    )

    update_ts = Column("update_ts", BigInteger, nullable=True)

    created_at = Column("created_at", DateTime, default=datetime.now)
    updated_at = Column(
        "updated_at",
        DateTime,
        default=datetime.now,
        onupdate=datetime.now
    )

    # ✅ 补全你新增的字段：
    long_base_coin_investment = Column("long_base_coin_investment", DECIMAL(20, 9), nullable=True)
    short_base_coin_investment = Column("short_base_coin_investment", DECIMAL(20, 9), nullable=True)
    init_long_base_coin_investment = Column("init_long_base_coin_investment", DECIMAL(20, 9), nullable=True)
    init_short_base_coin_investment = Column("init_short_base_coin_investment", DECIMAL(20, 9), nullable=True)

    long_trade_coin_investment = Column("long_trade_coin_investment", DECIMAL(20, 9), nullable=True)
    init_long_trade_coin_investment = Column("init_long_trade_coin_investment", DECIMAL(20, 9), nullable=True)
    short_trade_coin_investment = Column("short_trade_coin_investment", DECIMAL(20, 9), nullable=True)
    init_short_trade_coin_investment = Column("init_short_trade_coin_investment", DECIMAL(20, 9), nullable=True)

    liquidation_price = Column("liquidation_price", DECIMAL(20, 9), nullable=True, comment="强平价格")
    mark_price = Column("mark_price", DECIMAL(20, 9), nullable=True, comment="标记价格")
    margin_ratio = Column("margin_ratio", DECIMAL(20, 9), nullable=True, comment="保证金率")
    # wallet_balance = Column("wallet_balance", DECIMAL(20, 9), nullable=True, comment="逐仓钱包余额")
    notional_value = Column("notional_value", DECIMAL(20, 9), nullable=True, comment="最大名义价值")

    margin_asset = Column("margin_asset", String(45), nullable=True, comment="保证金币种")
    initial_position_margin = Column("initial_position_margin", DECIMAL(20, 9), nullable=True, comment="初始仓位保证金")
    isolated_wallet = Column("isolated_wallet", DECIMAL(20, 9), nullable=True, comment="逐仓钱包余额")
    maint_margin = Column("maint_margin", DECIMAL(20, 9), nullable=True, comment="维持保证金")
    break_even_price = Column("break_even_price", DECIMAL(20, 9), nullable=True, comment="保本价格")
    open_order_initial_margin = Column("open_order_initial_margin", DECIMAL(20, 9), nullable=True, comment="挂单冻结保证金")

    adl = Column("adl", Integer, nullable=True, comment="ADL 自动减仓等级")
    ask_notional = Column("ask_notional", DECIMAL(20, 9), nullable=True, comment="盘口挂卖订单的名义价值")
    bid_notional = Column("bid_notional", DECIMAL(20, 9), nullable=True, comment="盘口挂买订单的名义价值")



    def __repr__(self):
        return (
            f"<FuturesPositions(id={self.id}, symbol='{self.symbol}', "
            f"position_side='{self.position_side}', leverage={self.leverage}, "
            f"position_amt={self.position_amt}, entry_price={self.entry_price}, "
            f"unrealized_profit={self.unrealized_profit}, status='{self.position_status}')>"
        )
