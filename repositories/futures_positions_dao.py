from typing import Optional, List
from sqlalchemy.exc import SQLAlchemyError
from config.db_connect_session import get_db_session
from models.futures_positions import FuturesPositions
from utils.logger import logger


class FuturesPositionsDAO:
    def __init__(self):
        self.session = get_db_session()


    def get_by_strategy_uid(self, strategy_uid: str) -> List[FuturesPositions]:
        """
        根据 strategy_uid 获取所有仓位记录
        """
        try:
            records = (
                self.session.query(FuturesPositions)
                .filter(FuturesPositions.strategy_uid == strategy_uid)
                .all()
            )
            return records
        except SQLAlchemyError as e:
            logger.error(f"查询 futures_positions 失败: {e}")
            raise e
        finally:
            self.session.close()


    def add(self, **kwargs) -> Optional[FuturesPositions]:
        """
        新增仓位记录（支持动态不定长字段）
        """
        try:
            obj = FuturesPositions(**kwargs)
            self.session.add(obj)
            self.session.commit()
            return obj
        except SQLAlchemyError as e:
            logger.error(f"新增 futures_positions 失败: {e}")
            self.session.rollback()
            raise e
        finally:
            self.session.close()

    def update_by_uid(self, strategy_uid: str, position_uid: str, **kwargs) -> int:
        """
        根据 strategy_uid + position_uid 更新记录
        :return: 影响的行数
        """
        try:
            rows = (
                self.session.query(FuturesPositions)
                .filter(
                    FuturesPositions.strategy_uid == strategy_uid,
                    FuturesPositions.position_uid == position_uid
                )
                .update(kwargs, synchronize_session=False)
            )
            self.session.commit()
            return rows
        except SQLAlchemyError as e:
            logger.error(f"更新 futures_positions 失败: {e}")
            self.session.rollback()
            raise e
        finally:
            self.session.close()

    def delete_by_uid(self, strategy_uid: str, position_uid: str) -> int:
        """
        删除某条仓位
        """
        try:
            rows = (
                self.session.query(FuturesPositions)
                .filter(
                    FuturesPositions.strategy_uid == strategy_uid,
                    FuturesPositions.position_uid == position_uid
                )
                .delete(synchronize_session=False)
            )
            self.session.commit()
            return rows
        except SQLAlchemyError as e:
            logger.error(f"删除 futures_positions 失败: {e}")
            self.session.rollback()
            raise e
        finally:
            self.session.close()

    def get_by_uid(self, strategy_uid: str, position_uid: str) -> Optional[FuturesPositions]:
        """
        查询单条仓位
        """
        return (
            self.session.query(FuturesPositions)
            .filter(
                FuturesPositions.strategy_uid == strategy_uid,
                FuturesPositions.position_uid == position_uid
            )
            .first()
        )

    def list_by_strategy(self, strategy_uid: str) -> List[FuturesPositions]:
        """
        查询策略下所有仓位
        """
        return (
            self.session.query(FuturesPositions)
            .filter(FuturesPositions.strategy_uid == strategy_uid)
            .all()
        )

    def list_all(self) -> List[FuturesPositions]:
        """
        查询全表
        """
        return self.session.query(FuturesPositions).all()


    def update_fields_by_uid(
        self,
        strategy_uid: str,
        position_uid: str,
        **update_fields
    ) -> int:
        """
        根据 strategy_uid 和 position_uid 更新仓位记录的任意字段
        :param strategy_uid: 策略唯一标识
        :param position_uid: 仓位唯一标识
        :param update_fields: 要更新的字段和值，例如 leverage=10, entry_price=20
        :return: 返回更新的记录数量
        """
        if not update_fields:
            logger.warning("没有提供要更新的字段")
            return 0

        try:
            query = self.session.query(FuturesPositions).filter(
                FuturesPositions.strategy_uid == strategy_uid,
                FuturesPositions.position_uid == position_uid
            )

            records = query.all()
            if not records:
                logger.warning(
                    f"未找到仓位记录: strategy_uid={strategy_uid}, position_uid={position_uid}"
                )
                return 0

            updated_count = 0
            for record in records:
                for field, value in update_fields.items():
                    if hasattr(record, field):
                        setattr(record, field, value)
                    else:
                        logger.warning(f"字段 {field} 不存在于 FuturesPositions，已跳过")
                updated_count += 1

            self.session.commit()
            logger.info(f"更新 {updated_count} 条仓位记录成功")
            return updated_count
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"更新 futures_positions 失败: {e}")
            raise e
        finally:
            self.session.close()

