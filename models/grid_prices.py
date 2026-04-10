from sqlalchemy import (
    Column, BigInteger, String, Enum, DECIMAL, DateTime
)
from datetime import datetime
from config.db_connect_session import Base


class GridPrices(Base):
    __tablename__ = "grid_prices"

    id = Column("id", BigInteger, primary_key=True, autoincrement=True)

    strategy_uid = Column("strategy_uid", String(255), nullable=True)
    position_uid = Column("position_uid", String(255), nullable=True)

    position_mode = Column(
        "position_mode",
        Enum("ONEWAY","SINGLE","BOTH","HEDGE"),
        nullable=True,
        comment="仓位模式：单向/对冲"
    )

    position_side = Column(
        "position_side",
        Enum("LONG", "SHORT","BOTH"),
        nullable=True,
        comment="持仓方向"
    )

    grid_price_index = Column("grid_price_index", BigInteger, nullable=True, comment="网格序号")

    price = Column("price", DECIMAL(20, 8), nullable=True, comment="网格价格")
    qty = Column("qty", DECIMAL(20, 9), nullable=True, comment="网格交易数量")

    order_side = Column(
        "order_side",
        Enum("BUY", "SELL"),
        nullable=True,
        comment="订单方向"
    )

    order_status = Column(
        "order_status",
        Enum("PENDING","NEW","FILLED", "CANCELLED"),
        default="PENDING",
        nullable=True,
        comment="订单状态"
    )

    active_status = Column(
        "active_status",
        Enum("Active", "Inactive"),
        nullable=True,
        comment="是否启用"
    )

    boundary_type = Column(
        "boundary_type",
        Enum("UPPER", "LOWER"),
        nullable=True,
        comment="是否上边界/下边界"
    )

    order_id = Column("order_id", String(64), nullable=True, comment="交易所订单ID")

    order_qty = Column("order_qty", DECIMAL(20, 9), nullable=True, comment="订单数量")
    filled_price = Column("filled_price", DECIMAL(20, 8), nullable=True, comment="成交价格")

    created_at = Column(
        "created_at",
        DateTime,
        default=datetime.now,
        nullable=True
    )

    updated_at = Column(
        "updated_at",
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
        nullable=True
    )

    def __repr__(self):
        return (
            f"<GridPrices(id={self.id}, strategy_uid='{self.strategy_uid}', "
            f"position_uid='{self.position_uid}', grid_price_index={self.grid_price_index}, "
            f"price={self.price}, order_side='{self.order_side}', order_status='{self.order_status}')>"
        )
