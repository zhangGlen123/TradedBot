from typing import List, Optional
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from config.db_connect_session import get_db_session
from models.trade_records_spot import TradeRecordsSpot

from utils.logger import logger
from datetime import datetime


class TradeRecordsSpotDAO:
    """TradeRecord 表的数据库操作类"""

    def __init__(self):
        self.session: Session = get_db_session()



    def get_all_filled_orders(self,strategy_uid,symbol) -> List[TradeRecordsSpot]:
        """获取所有状态为 FILLED（已完成）的交易记录"""
        try:
            records = (
                self.session.query(TradeRecordsSpot)
                .filter_by(status="FILLED",strategy_uid=strategy_uid,symbol=symbol)
                .order_by(TradeRecordsSpot.update_time.desc())
                .all()
            )
            logger.info(f"查询到 {len(records)} 条已完成的交易记录")
            return records
        except SQLAlchemyError as e:
            logger.error(f"查询已完成交易记录失败: {e}")
            raise
        finally:
            self.session.close()


    def add(self, **kwargs) -> TradeRecordsSpot:
        """新增策略参数"""
        try:

            new_param = TradeRecordsSpot(**kwargs)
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
    ) -> Optional[TradeRecordsSpot]:
        """
        根据 strategy_uid、order_id 查询交易记录，并可按 grid_status 过滤
        :param strategy_uid: 策略唯一标识
        :param order_id: 订单ID
        :param grid_status: 网格状态，可选 'ACTIVE', 'FILLED', 'CANCELED'
        :return: TradeRecordsSpot 对象或 None
        """
        try:
            query = self.session.query(TradeRecordsSpot).filter_by(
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

    def get_by_id(self, record_id: int) -> Optional[TradeRecordsSpot]:
        """根据主键 id 查询交易记录"""
        try:
            record = self.session.query(TradeRecordsSpot).filter_by(id=record_id).first()
            return record
        except SQLAlchemyError as e:
            logger.error(f"查询交易记录失败: {e}")
            raise
        finally:
            self.session.close()

    def get_by_strategy_uid(self, strategy_uid: str) -> List[TradeRecordsSpot]:
        """根据 strategy_uid 查询该策略下所有交易记录"""
        try:
            records = (
                self.session.query(TradeRecordsSpot)
                .filter_by(strategy_uid=strategy_uid)
                .order_by(TradeRecordsSpot.create_time)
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
                self.session.query(TradeRecordsSpot)
                .filter_by(strategy_uid=strategy_id, order_id=order_id)
                .first()
            )
            if not record:
                logger.warning(f"交易记录 {strategy_id} / {order_id} 不存在")
                return False

            for field, value in kwargs.items():
                if hasattr(record, field):  # 只更新 TradeRecordsSpot 里存在的字段
                    setattr(record, field, value)
                else:
                    logger.warning(f"字段 {field} 不存在于 TradeRecordsSpot，已跳过")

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

    def delete(self, record_id: int) -> bool:
        """删除交易记录"""
        try:
            record = self.session.query(TradeRecordsSpot).filter_by(id=record_id).first()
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
