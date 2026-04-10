from typing import Optional, List
from sqlalchemy.exc import SQLAlchemyError
from config.db_connect_session import get_db_session
from models.futures_positions_history import FuturesPositionsHistory
from utils.logger import logger


class FuturesPositionsHistoryDAO:
    def __init__(self):
        self.session = get_db_session()

    # -----------------------------
    # 新增
    # -----------------------------
    def add(self, **kwargs) -> Optional[FuturesPositionsHistory]:
        """
        新增历史仓位记录（支持动态字段）
        """
        try:
            obj = FuturesPositionsHistory(**kwargs)
            self.session.add(obj)
            self.session.commit()
            return obj
        except SQLAlchemyError as e:
            logger.error(f"新增 futures_positions_history 失败: {e}")
            self.session.rollback()
            raise e
        finally:
            self.session.close()

    # -----------------------------
    # 根据 id 查询
    # -----------------------------
    def get_by_id(self, record_id: int) -> Optional[FuturesPositionsHistory]:
        """
        根据 id 查询单条历史记录
        """
        return (
            self.session.query(FuturesPositionsHistory)
            .filter(FuturesPositionsHistory.id == record_id)
            .first()
        )

    # -----------------------------
    # 查询属于某策略的所有历史记录
    # -----------------------------
    def list_by_strategy(self, strategy_uid: str) -> List[FuturesPositionsHistory]:
        """
        查询某策略的所有历史仓位变化记录
        """
        return (
            self.session.query(FuturesPositionsHistory)
            .filter(FuturesPositionsHistory.strategy_uid == strategy_uid)
            .all()
        )

    # -----------------------------
    # 查询某仓位 UID 的全部演化记录
    # -----------------------------
    def list_by_position_uid(self, position_uid: str) -> List[FuturesPositionsHistory]:
        """
        查询某仓位（position_uid）的全部历史变化记录
        """
        return (
            self.session.query(FuturesPositionsHistory)
            .filter(FuturesPositionsHistory.position_uid == position_uid)
            .order_by(FuturesPositionsHistory.id.asc())
            .all()
        )

    # -----------------------------
    # 全表查询
    # -----------------------------
    def list_all(self) -> List[FuturesPositionsHistory]:
        return self.session.query(FuturesPositionsHistory).all()

    # -----------------------------
    # 根据 ID 更新整条记录
    # -----------------------------
    def update_by_id(self, record_id: int, **kwargs) -> int:
        """
        根据 id 更新记录
        :return: 影响行数
        """
        try:
            rows = (
                self.session.query(FuturesPositionsHistory)
                .filter(FuturesPositionsHistory.id == record_id)
                .update(kwargs, synchronize_session=False)
            )
            self.session.commit()
            return rows
        except SQLAlchemyError as e:
            logger.error(f"更新 futures_positions_history 失败: {e}")
            self.session.rollback()
            raise e
        finally:
            self.session.close()

    # -----------------------------
    # 动态字段更新（强类型）
    # -----------------------------
    def update_fields_by_id(self, record_id: int, **update_fields) -> int:
        """
        根据 id 更新任意字段（安全检查字段是否存在）
        """
        if not update_fields:
            logger.warning("没有提供要更新的字段")
            return 0

        try:
            record = (
                self.session.query(FuturesPositionsHistory)
                .filter(FuturesPositionsHistory.id == record_id)
                .first()
            )
            if not record:
                logger.warning(f"未找到历史记录: id={record_id}")
                return 0

            for field, value in update_fields.items():
                if hasattr(record, field):
                    setattr(record, field, value)
                else:
                    logger.warning(f"字段 {field} 不存在于 FuturesPositionsHistory，跳过")

            self.session.commit()
            logger.info(f"更新历史记录 {record_id} 成功")
            return 1

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"更新 futures_positions_history 失败: {e}")
            raise e
        finally:
            self.session.close()

    # -----------------------------
    # 删除记录（按 ID）
    # -----------------------------
    def delete_by_id(self, record_id: int) -> int:
        try:
            rows = (
                self.session.query(FuturesPositionsHistory)
                .filter(FuturesPositionsHistory.id == record_id)
                .delete(synchronize_session=False)
            )
            self.session.commit()
            return rows
        except SQLAlchemyError as e:
            logger.error(f"删除 futures_positions_history 失败: {e}")
            self.session.rollback()
            raise e
        finally:
            self.session.close()

    # -----------------------------
    # 删除某仓位所有历史（按 position_uid）
    # -----------------------------
    def delete_by_position_uid(self, position_uid: str) -> int:
        try:
            rows = (
                self.session.query(FuturesPositionsHistory)
                .filter(FuturesPositionsHistory.position_uid == position_uid)
                .delete(synchronize_session=False)
            )
            self.session.commit()
            return rows
        except SQLAlchemyError as e:
            logger.error(f"删除 futures_positions_history（按 position_uid）失败: {e}")
            self.session.rollback()
            raise e
        finally:
            self.session.close()
