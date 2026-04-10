from sqlalchemy import Column, BigInteger, String, DateTime, DECIMAL, Enum, JSON
from datetime import datetime
from config.db_connect_session import Base


class FuturesFundingHistory(Base):
    __tablename__ = "futures_funding_history"

    id = Column("id", BigInteger, primary_key=True, autoincrement=True)

    strategy_uid = Column("strategy_uid", String(255))
    position_uid = Column("position_uid", String(255))

    symbol = Column("symbol", String(20))
    position_side = Column(
        "position_side",
        Enum("LONG", "SHORT", "BOTH", name="position_side_enum")
    )

    # ===== Binance 资金费核心字段 =====
    tran_id = Column(
        String(255),
        unique=True,
        nullable=False,
        comment="Binance income tranId，用于幂等"
    )

    income = Column(
        DECIMAL(20, 9),
        nullable=False,
        comment="Binance 原始 income（资金费实际入账金额）"
    )

    fee_direction = Column(
        Enum("PAY", "RECEIVE", name="futures_funding_fee_direction_enum"),
        nullable=False,
        comment="PAY=支付资金费（余额减少），RECEIVE=收取资金费（余额增加）"
    )



    funding_rate = Column("funding_rate", DECIMAL(18, 8))
    funding_time = Column("funding_time", DateTime)
    funding_timestamp = Column("funding_timestamp", BigInteger)

    income_time = Column(
        DateTime,
        comment="资金费实际入账时间（UTC）"
    )
    income_timestamp = Column(
        BigInteger,
        comment="资金费实际入账时间（UTC）"
    )

    # ===== 仓位快照（用于回算 / 审计）=====
    position_size = Column("position_size", DECIMAL(20, 9))
    mark_price = Column("mark_price", DECIMAL(20, 9))
    position_margin = Column("position_margin", DECIMAL(20, 9))

    # ===== 系统计算结果 =====
    funding_fee = Column("funding_fee", DECIMAL(18, 8))
    balance_before = Column("balance_before", DECIMAL(18, 8))
    balance_after = Column("balance_after", DECIMAL(18, 8))
    # ===== 计算 & 批次信息 =====
    calc_rule_version = Column(
        String(255),
        comment="资金费计算规则版本"
    )

    settlement_batch_id = Column(
        String(255),
        comment="结算批次ID（定时任务 / 回算 / 灾难恢复）"
    )

    # ===== 原始数据留档 =====
    raw_payload = Column(
        JSON,
        comment="Binance 返回的原始 income JSON（最终审计保险）"
    )
    create_time = Column("create_time", DateTime, default=datetime.now)

    def __repr__(self):
        return (
            f"<FuturesFundingHistory(id={self.id}, strategy_uid='{self.strategy_uid}', "
            f"symbol='{self.symbol}', position_side='{self.position_side}', "
            f"funding_fee={self.funding_fee}, funding_time={self.funding_time})>"
        )
