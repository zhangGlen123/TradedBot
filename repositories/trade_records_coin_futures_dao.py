from typing import List, Optional
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from config.db_connect_session import get_db_session

from models.trade_records_coin_futures import TradeRecordsCoinFutures

from utils.logger import logger
from datetime import datetime


class TradeRecordsCoinFuturesDAO:
    """TradeRecord 表的数据库操作类"""

    def __init__(self):
        self.session: Session = get_db_session()

    def get_records_by_strategy_position_status(
            self,
            strategy_uid: str,
            position_id: str,
            status: str
    ) -> List[TradeRecordsCoinFutures]:
        """
        根据 strategy_uid、position_id、status 查询交易记录
        """
        try:
            records = (
                self.session.query(TradeRecordsCoinFutures)
                .filter_by(
                    strategy_uid=strategy_uid,
                    position_uid=position_id,
                    status=status
                )
                .order_by(TradeRecordsCoinFutures.update_time.desc())
                .all()
            )

            logger.info(
                f"查询到 {len(records)} 条交易记录 "
                f"(strategy_uid={strategy_uid}, position_id={position_id}, status={status})"
            )
            return records

        except SQLAlchemyError as e:
            logger.error(f"查询交易记录失败: {e}")
            raise

        finally:
            self.session.close()

    def get_all_filled_orders(self,position_id,strategy_uid,symbol) -> List[TradeRecordsCoinFutures]:
        """获取所有状态为 FILLED（已完成）的交易记录"""
        try:
            records = (
                self.session.query(TradeRecordsCoinFutures)
                .filter_by(status="FILLED",
                           order_type="LIMIT",
                           strategy_uid=strategy_uid,
                           position_uid=position_id,
                           symbol=symbol)
                .order_by(TradeRecordsCoinFutures.update_time.desc())
                .all()
            )
            logger.info(f"查询到 {len(records)} 条已完成的交易记录")
            return records
        except SQLAlchemyError as e:
            logger.error(f"查询已完成交易记录失败: {e}")
            raise
        finally:
            self.session.close()


    def add(self, **kwargs) -> TradeRecordsCoinFutures:
        """新增策略参数"""
        try:

            new_param = TradeRecordsCoinFutures(**kwargs)
            self.session.add(new_param)
            self.session.commit()
            self.session.refresh(new_param)  # 刷新获取最新 id 等信息
            logger.info(f"新增交易记录成功: {new_param}")
            return new_param
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"新增交易记录失败: {e}")
            raise
        finally:
            self.session.close()

    def get_by_strategy_order_and_grid(
            self,
            strategy_uid: str,
            order_id: str,
            grid_status: str = None  # 可选，ACTIVE / FILLED / CANCELED
    ) -> Optional[TradeRecordsCoinFutures]:
        """
        根据 strategy_uid、order_id 查询交易记录，并可按 grid_status 过滤
        :param strategy_uid: 策略唯一标识
        :param order_id: 订单ID
        :param grid_status: 网格状态，可选 'ACTIVE', 'FILLED', 'CANCELED'
        :return: TradeRecordsCoinFutures 对象或 None
        """
        try:
            query = self.session.query(TradeRecordsCoinFutures).filter_by(
                strategy_uid=strategy_uid,
                order_id=order_id
            )

            if grid_status:
                query = query.filter_by(grid_status=grid_status)

            record = query.first()
            return record
        except SQLAlchemyError as e:
            logger.error(f"查询交易记录失败: {e}")
            raise
        finally:
            self.session.close()

    def get_by_id(self, record_id: int) -> Optional[TradeRecordsCoinFutures]:
        """根据主键 id 查询交易记录"""
        try:
            record = self.session.query(TradeRecordsCoinFutures).filter_by(id=record_id).first()
            return record
        except SQLAlchemyError as e:
            logger.error(f"查询交易记录失败: {e}")
            raise
        finally:
            self.session.close()

    def get_by_strategy_uid(self, strategy_uid: str) -> List[TradeRecordsCoinFutures]:
        """根据 strategy_uid 查询该策略下所有交易记录"""
        try:
            records = (
                self.session.query(TradeRecordsCoinFutures)
                .filter_by(strategy_uid=strategy_uid)
                .order_by(TradeRecordsCoinFutures.create_time)
                .all()
            )
            return records
        except SQLAlchemyError as e:
            logger.error(f"查询策略交易记录失败: {e}")
            raise
        finally:
            self.session.close()

    def update_order_record(self, strategy_id: int, order_id: str, **kwargs) -> bool:
        """
        根据 strategy_id 和 order_id 更新交易记录的任意字段
        :param strategy_id: 交易记录 id（你原来写的是 strategy_id，其实是 id）
        :param order_id: 订单号
        :param kwargs: 要更新的字段和值，例如 status="FILLED", grid_status="CANCELED"
        """
        try:
            record = (
                self.session.query(TradeRecordsCoinFutures)
                .filter_by(strategy_uid=strategy_id, order_id=order_id)
                .first()
            )
            if not record:
                logger.warning(f"交易记录 {strategy_id} / {order_id} 不存在")
                return False

            for field, value in kwargs.items():
                if hasattr(record, field):  # 只更新 TradeRecordsCoinFutures 里存在的字段
                    setattr(record, field, value)
                else:
                    logger.warning(f"字段 {field} 不存在于 TradeRecordsCoinFutures，已跳过")

            record.update_time = datetime.now()
            self.session.commit()
            logger.info(f"更新交易记录成功: {record}")
            return True
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"更新交易记录失败: {e}")
            raise
        finally:
            self.session.close()

    def update_status2(self, record_id: int, status: str) -> bool:
        """更新交易记录状态"""
        try:
            record = self.session.query(TradeRecordsCoinFutures).filter_by(id=record_id).first()
            if not record:
                logger.warning(f"交易记录 {record_id} 不存在")
                return False
            record.status = status
            record.update_time = datetime.now()
            self.session.commit()
            logger.info(f"更新交易记录状态成功: {record}")
            return True
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"更新交易记录状态失败: {e}")
            raise
        finally:
            self.session.close()

    def delete(self, record_id: int) -> bool:
        """删除交易记录"""
        try:
            record = self.session.query(TradeRecordsCoinFutures).filter_by(id=record_id).first()
            if not record:
                logger.warning(f"交易记录 {record_id} 不存在")
                return False
            self.session.delete(record)
            self.session.commit()
            logger.info(f"删除交易记录成功: {record}")
            return True
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"删除交易记录失败: {e}")
            raise
        finally:
            self.session.close()

    def update_by_strategy_position(
            self,
            strategy_uid: str,
            position_uid: str,
            order_id: str,
            **kwargs
    ) -> int:
        """
        根据 strategy_uid、position_uid、order_id 更新交易记录
        :param strategy_uid: 策略唯一标识
        :param position_uid: 仓位唯一标识
        :param order_id: 订单ID
        :param kwargs: 要更新的字段和值
        :return: 返回更新的记录数量
        """
        try:
            query = self.session.query(TradeRecordsCoinFutures).filter_by(
                strategy_uid=strategy_uid,
                position_uid=position_uid,
                order_id=order_id
            )

            records = query.all()
            if not records:
                logger.warning(
                    f"交易记录未找到: strategy_uid={strategy_uid}, "
                    f"position_uid={position_uid}, order_id={order_id}"
                )
                return 0

            updated_count = 0
            for record in records:
                for field, value in kwargs.items():
                    if hasattr(record, field):
                        setattr(record, field, value)
                    else:
                        logger.warning(f"字段 {field} 不存在于 TradeRecordsCoinFutures，已跳过")
                record.update_time = datetime.now()
                updated_count += 1

            self.session.commit()
            logger.info(f"更新 {updated_count} 条交易记录成功")
            return updated_count
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"更新交易记录失败: {e}")
            raise
        finally:
            self.session.close()


