from decimal import Decimal
from typing import Optional

from api.web_schemas.BaseStrategyConfig import BaseStrategyConfig


class GridStrategyConfig(BaseStrategyConfig):
    # 只增加网格特有的变量
    grid_count: int
    price_upper: Decimal
    price_lower: Decimal
    grid_mode: str = "Arithmetic"
    trigger_price: Optional[Decimal] = None