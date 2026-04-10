from decimal import Decimal
from typing import Optional, List
from sqlalchemy.exc import SQLAlchemyError

from config.db_connect_session import get_db_session
from models.grid_prices import GridPrices  # ← 你要根据你的路径调整
from utils.logger import logger


class GridPricesDAO:
    """GridPrices 表的数据库操作类"""

    def __init__(self):
        self.session = get_db_session()

    def get_min_price_and_qty(
            self,
            strategy_uid: str,
            position_uid: str
    ) -> Optional[tuple]:
        """
        根据 strategy_uid + position_uid 获取该仓位下最小的 price 及其对应的 qty。

        :param strategy_uid: 策略 UID
        :param position_uid: 仓位 UID
        :return: (price, qty) 元组；如果未找到返回 None
        """
        try:
            obj = (
                self.session.query(GridPrices)
                .filter(
                    GridPrices.strategy_uid == strategy_uid,
                    GridPrices.position_uid == position_uid
                )
                .order_by(GridPrices.price.asc())
                .first()
            )

            if obj:
                return obj.price, obj.qty
            else:
                logger.warning(
                    f"未找到最小 grid_price 数据: strategy_uid={strategy_uid}, position_uid={position_uid}"
                )
                return None

        except SQLAlchemyError as e:
            logger.error(
                f"获取最小 price 和 qty 失败: strategy_uid={strategy_uid}, "
                f"position_uid={position_uid}, 错误: {e}"
            )
            raise
        finally:
            self.session.close()

    def get_max_price_and_qty(
            self,
            strategy_uid: str,
            position_uid: str
    ) -> Optional[tuple]:
        """
        根据 strategy_uid + position_uid 获取该仓位下最大的 price 及其对应的 qty。

        :param strategy_uid: 策略 UID
        :param position_uid: 仓位 UID
        :return: (price, qty) 元组；如果未找到返回 None
        """
        try:
            obj = (
                self.session.query(GridPrices)
                .filter(
                    GridPrices.strategy_uid == strategy_uid,
                    GridPrices.position_uid == position_uid
                )
                .order_by(GridPrices.price.desc())
                .first()
            )

            if obj:
                return obj.price, obj.qty
            else:
                logger.warning(
                    f"未找到最大 grid_price 数据: strategy_uid={strategy_uid}, position_uid={position_uid}"
                )
                return None

        except SQLAlchemyError as e:
            logger.error(
                f"获取最大 price 和 qty 失败: strategy_uid={strategy_uid}, "
                f"position_uid={position_uid}, 错误: {e}"
            )
            raise
        finally:
            self.session.close()

    def get_qty_by_strategy_position_price(
            self,
            strategy_uid: str,
            position_uid: str,
            price: Decimal
    ) -> Optional[Decimal]:
        """
        根据 strategy_uid + position_uid + price 获取对应的 qty。

        :param strategy_uid: 策略 UID
        :param position_uid: 仓位 UID
        :param price: Decimal 或可转换为 Decimal 的价格
        :return: qty（Decimal），如果未找到返回 None
        """
        try:
            # 确保 price 为 Decimal
            if not isinstance(price, Decimal):
                price = Decimal(str(price))

            obj = (
                self.session.query(GridPrices)
                .filter(
                    GridPrices.strategy_uid == strategy_uid,
                    GridPrices.position_uid == position_uid,
                    GridPrices.price == price
                )
                .first()
            )

            if obj:
                return obj.qty  # 返回对应 qty
            else:
                logger.warning(
                    f"未找到 grid_prices 数据: strategy_uid={strategy_uid}, "
                    f"position_uid={position_uid}, price={price}"
                )
                return None

        except SQLAlchemyError as e:
            logger.error(
                f"获取 qty 失败: strategy_uid={strategy_uid}, position_uid={position_uid}, price={price}, 错误: {e}"
            )
            raise
        finally:
            self.session.close()

    # ============================
    # 根据 strategy_uid + position_uid + price 更新
    # ============================
    def update_by_strategy_position_price(
            self,
            strategy_uid: str,
            position_uid: str,
            price: Decimal,
            **kwargs
    ) -> Optional[GridPrices]:
        """
        根据 strategy_uid + position_uid + price 修改网格记录。

        :param strategy_uid: 策略 UID
        :param position_uid: 仓位 UID
        :param price: Decimal 或可转换为 Decimal 的价格
        :param kwargs: 要更新的字段内容，例如 active_status="Inactive"
        :return: 更新后的 GridPrices 对象，如果未找到返回 None
        """
        try:
            # 确保价格为 Decimal
            if not isinstance(price, Decimal):
                price = Decimal(str(price))

            obj = (
                self.session.query(GridPrices)
                .filter(
                    GridPrices.strategy_uid == strategy_uid,
                    GridPrices.position_uid == position_uid,
                    GridPrices.price == price
                )
                .first()
            )

            if not obj:
                logger.warning(
                    f"未找到可更新的 grid_prices 数据: strategy_uid={strategy_uid}, "
                    f"position_uid={position_uid}, price={price}"
                )
                return None

            # 更新字段
            for key, value in kwargs.items():
                if hasattr(obj, key):
                    setattr(obj, key, value)

            self.session.commit()
            self.session.refresh(obj)
            logger.info(
                f"更新 grid_price 成功 (strategy_uid={strategy_uid}, position_uid={position_uid}, price={price}): {kwargs}"
            )
            return obj

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(
                f"根据 strategy_uid + position_uid + price 更新 grid_price 失败: {e}"
            )
            raise
        finally:
            self.session.close()

    def get_prices_by_strategy_position(
            self,
            strategy_uid: str,
            position_uid: str
    ) -> List[GridPrices]:
        """
        根据 strategy_uid + position_uid 查询 grid_prices 表，返回 ORM 对象列表。

        :param strategy_uid: 策略 UID
        :param position_uid: 仓位 UID
        :return: List[GridPrices]，每个元素是 GridPrices ORM 对象
        """
        try:
            results = (
                self.session.query(GridPrices)
                .filter(
                    GridPrices.strategy_uid == strategy_uid,
                    GridPrices.position_uid == position_uid
                )
                .order_by(GridPrices.grid_price_index)  # 按索引排序
                .all()
            )
            return results

        except SQLAlchemyError as e:
            logger.error(
                f"获取 grid_prices 失败: strategy_uid={strategy_uid}, position_uid={position_uid}, 错误: {e}"
            )
            raise
        finally:
            self.session.close()

    def insert_prices(
            self,
            prices: list,
            strategy_uid: str,
            position_mode: str,
            position_side: str,
            qty: list
    ):
        """
        将价格数组批量插入 grid_prices 表中，并自动生成 grid_price_index，同时保存对应数量。

        :param prices: 价格数组，例如 [110,111,112,...]
        :param strategy_uid: 关联策略 UID
        :param position_mode: ONEWAY / HEDGE
        :param position_side: LONG / SHORT / BOTH
        :param qty: 每个价格对应的数量数组，例如 [0.5,0.6,0.7,...]
        """
        if len(prices) != len(qty):
            raise ValueError("prices 和 qty 长度必须一致")

        try:
            objs = []
            for i, (price, q) in enumerate(zip(prices, qty)):
                obj = GridPrices(
                    strategy_uid=strategy_uid,
                    position_mode=position_mode,
                    position_side=position_side,
                    grid_price_index=i,
                    price=price,
                    qty=q,  # 绑定数量
                    active_status="Active"
                )
                self.session.add(obj)
                objs.append(obj)

            self.session.commit()

            # 刷新，以便返回带有 id 的对象
            for obj in objs:
                self.session.refresh(obj)

            logger.info(f"批量插入 {len(objs)} 个价格和数量成功: {list(zip(prices, qty))}")
            return objs

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"批量插入 grid_prices 失败: {e}")
            raise
        finally:
            self.session.close()

    # ============================
    # 根据 strategy_uid + position_side 更新
    # ============================
    def update_by_strategy_position_side(
            self,
            strategy_uid: str,
            position_side: str,
            **kwargs
    ) -> list:
        """
        根据 strategy_uid + position_side 更新所有符合条件的网格价格记录
        支持批量更新
        :param strategy_uid: 策略 UID
        :param position_side: LONG / SHORT / BOTH
        :param kwargs: 需要更新的字段
        :return: 更新后的对象列表（为空表示没有匹配）
        """
        try:
            objs = (
                self.session.query(GridPrices)
                .filter(
                    GridPrices.strategy_uid == strategy_uid,
                    GridPrices.position_side == position_side
                )
                .all()
            )

            if not objs:
                logger.warning(
                    f"未找到可更新的 grid_prices 数据: strategy_uid={strategy_uid}, position_side={position_side}"
                )
                return []

            for obj in objs:
                for key, value in kwargs.items():
                    if hasattr(obj, key):
                        setattr(obj, key, value)

            self.session.commit()
            for obj in objs:
                self.session.refresh(obj)

            logger.info(
                f"批量更新 grid_prices 成功 (strategy_uid={strategy_uid}, position_side={position_side}): {kwargs}"
            )
            return objs

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(
                f"根据 strategy_uid + position_side 更新 grid_prices 失败: {e}"
            )
            raise
        finally:
            self.session.close()



    # ============================
    # 基础查询
    # ============================

    def get_by_id(self, grid_id: int) -> Optional[GridPrices]:
        """根据 id 查询单条网格记录"""
        try:
            return (
                self.session.query(GridPrices)
                .filter_by(id=grid_id)
                .first()
            )
        except SQLAlchemyError as e:
            logger.error(f"查询 grid_prices id={grid_id} 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_all(self) -> List[GridPrices]:
        """查询所有网格记录"""
        try:
            return self.session.query(GridPrices).all()
        except SQLAlchemyError as e:
            logger.error(f"查询全部 grid_prices 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_by_strategy_uid(self, strategy_uid: str) -> List[GridPrices]:
        """根据 strategy_uid 查询网格"""
        try:
            return (
                self.session.query(GridPrices)
                .filter_by(strategy_uid=strategy_uid)
                .order_by(GridPrices.grid_price_index)
                .all()
            )
        except SQLAlchemyError as e:
            logger.error(f"根据 strategy_uid={strategy_uid} 查询 grid_prices 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_by_position_uid(self, position_uid: str) -> List[GridPrices]:
        """根据 position_uid 查询网格"""
        try:
            return (
                self.session.query(GridPrices)
                .filter_by(position_uid=position_uid)
                .order_by(GridPrices.grid_price_index)
                .all()
            )
        except SQLAlchemyError as e:
            logger.error(f"根据 position_uid={position_uid} 查询 grid_prices 失败: {e}")
            raise
        finally:
            self.session.close()

    # ============================
    # 添加
    # ============================

    def add(self, **kwargs) -> GridPrices:
        """新增一条网格记录"""
        try:
            obj = GridPrices(**kwargs)
            self.session.add(obj)
            self.session.commit()
            self.session.refresh(obj)
            logger.info(f"新增 grid_price 成功: {obj}")
            return obj
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"新增 grid_price 失败: {e}")
            raise
        finally:
            self.session.close()

    # ============================
    # 更新
    # ============================

    def update(self, grid_id: int, **kwargs) -> Optional[GridPrices]:
        """根据 id 更新一条网格记录"""
        try:
            obj = self.session.query(GridPrices).filter_by(id=grid_id).first()
            if not obj:
                return None

            for key, value in kwargs.items():
                if hasattr(obj, key):
                    setattr(obj, key, value)

            self.session.commit()
            self.session.refresh(obj)
            return obj
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"更新 grid_price id={grid_id} 失败: {e}")
            raise
        finally:
            self.session.close()

    # ============================
    # 删除
    # ============================

    def delete(self, grid_id: int) -> bool:
        """删除指定 grid_price"""
        try:
            obj = self.session.query(GridPrices).filter_by(id=grid_id).first()
            if not obj:
                return False

            self.session.delete(obj)
            self.session.commit()
            return True
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"删除 grid_price id={grid_id} 失败: {e}")
            raise
        finally:
            self.session.close()
