from sqlalchemy import Column, Integer, String, DateTime, Enum, JSON, DECIMAL, Boolean, Computed, text,UniqueConstraint
from datetime import datetime
from config.db_connect_session import Base


class StrategyParameter(Base):
    __tablename__ = 'strategy_parameter'  # 与 MySQL 表名一致
    __table_args__ = (
        UniqueConstraint('running_account', 'running_symbol', name='uniq_running_strategy'),
    )


    id = Column("id", Integer, primary_key=True, autoincrement=True)
    strategy_uid = Column("strategy_uid", String(255), nullable=True)
    strategy_name = Column("strategy_name", String(255), nullable=True)
    account_name = Column("account_name", String(100), nullable=True)
    grid_parameters = Column("grid_parameters", JSON, nullable=True)  # 对应 MySQL JSON 字段
    long_grid_parameters = Column("long_grid_parameters", JSON, nullable=True)  # 对应 MySQL JSON 字段
    short_grid_parameters = Column("short_grid_parameters", JSON, nullable=True)  # 对应 MySQL JSON 字段
    base_coin = Column("base_coin", String(45), nullable=True)
    trade_coin = Column("trade_coin", String(45), nullable=True)
    symbol = Column("symbol", String(45), nullable=True)
    initial_assets = Column("initial_assets", JSON, nullable=True)
    final_assets = Column("final_assets", JSON, nullable=True)
    status = Column("status", Enum('running','stopped','paused'), nullable=True)
    create_time = Column("create_time", DateTime, nullable=True, default=datetime.now)
    strategy_start_time = Column("strategy_start_time", DateTime, nullable=True, default=datetime.now)
    strategy_end_time = Column("strategy_end_time", DateTime, nullable=True, default=datetime.now)

    # 新增字段，根据你的表
    # initialized = Column("initialized", Boolean, default=False, nullable=True, comment='是否已初始化')
    initialized = Column(
        "initialized",
        Boolean,
        nullable=True,
        server_default=text("0"),
        comment="是否已初始化"
    )
    base_coin_investment = Column("base_coin_investment", DECIMAL(20, 9), nullable=True)
    trade_coin_investment = Column("trade_coin_investment", DECIMAL(20, 9), nullable=True)
    init_base_coin_investment = Column("init_base_coin_investment", DECIMAL(20, 9), nullable=True)
    init_trade_coin_investment = Column("init_trade_coin_investment", DECIMAL(20, 9), nullable=True)
    each_buy_amount = Column("each_buy_amount", DECIMAL(20, 9), nullable=True)
    each_trade_quantity = Column("each_trade_quantity", DECIMAL(20, 9), nullable=True)
    trigger_price = Column("trigger_price", DECIMAL(20, 9), nullable=True)
    symbol_order_rules = Column("symbol_order_rules", JSON, nullable=True)  # 表里就是拼错了，可以保留

    # 期货U本位使用到的字段
    leverage = Column("leverage", String(45), nullable=True)
    margin_type = Column("margin_type", String(45), nullable=True)
    position_mode =  Column(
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

    # ✅ 新增：是否运行态（用于唯一性约束）
    is_running = Column(
        "is_running",
        Boolean,
        nullable=False,
        server_default=text("0"),
        comment="仅用于唯一性约束：是否处于运行态"
    )

    # ✅ 新增：生成列（只读）
    running_account = Column(
        "running_account",
        String(255),
        Computed("IF((`is_running` = 1), `account_name`, NULL)", persisted=True)
    )

    running_symbol = Column(
        "running_symbol",
        String(255),
        Computed("IF((`is_running` = 1), `symbol`, NULL)", persisted=True)
    )

    def __repr__(self):
        return (
            f"<StrategyParameter(id={self.id}, strategy_uid='{self.strategy_uid}', "
            f"strategy_name='{self.strategy_name}', status='{self.status}', initialized={self.initialized})>"
        )
