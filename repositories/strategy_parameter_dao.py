from typing import Optional

from sqlalchemy import desc
from sqlalchemy.exc import SQLAlchemyError
from config.db_connect_session import get_db_session
from models.strategy_parameter import StrategyParameter

from utils.logger import logger

class StrategyParameterDAO:
    """StrategyParameter 表的数据库操作类"""

    def __init__(self):
        self.session = get_db_session()


    def get_latest_active_running_strategy_uid(self) -> Optional[str]:
        """
        获取 is_running = 1 且 status = 'running' 的最新一条 strategy_uid
        """
        try:
            result = (
                self.session.query(StrategyParameter.strategy_uid)
                .filter(
                    StrategyParameter.status == 'running',
                    StrategyParameter.is_running == 1
                )
                .order_by(desc(StrategyParameter.create_time))
                .first()
            )
            return result[0] if result else None
        except SQLAlchemyError as e:
            logger.error(f"获取最新 is_running=1 的 running strategy_uid 失败: {e}")
            raise
        finally:
            self.session.close()


    def update_running_status_to_stopped(self) -> int:
        """
        将所有 status = 'running' 的记录的 is_running 更新为 2
        :return: 受影响的行数
        """
        try:
            affected_rows = (
                self.session.query(StrategyParameter)
                .filter(StrategyParameter.status == 'running')
                .update(
                    {"is_running": 2,
                     "status": "stopped"
                     },
                    synchronize_session=False
                )
            )
            self.session.commit()
            logger.info(f"成功更新 is_running=2，影响行数: {affected_rows}")
            logger.info(
                f"成功将 running 状态更新为 stopped，影响行数: {affected_rows}"
            )
            return affected_rows
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"更新 running → stopped 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_latest_running_strategy_uid(self) -> Optional[str]:
        """获取第一个状态为 running 的 strategy_uid"""
        try:
            result = (
                self.session.query(StrategyParameter.strategy_uid)
                .filter_by(status='running')
                .order_by(desc(StrategyParameter.create_time))
                .first()
            )
            return result[0] if result else None
        except SQLAlchemyError as e:
            logger.error(f"获取最新 running strategy_uid 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_running_strategy_uids(self) -> list[str]:
        """获取所有状态为 running 的 strategy_uid"""
        try:
            results = (
                self.session.query(StrategyParameter.strategy_uid)
                .filter_by(status='running')
                .all()
            )
            # query 返回的是 list of tuples，取出实际的 strategy_uid
            return [r[0] for r in results]
        except SQLAlchemyError as e:
            logger.error(f"获取 running strategy_uid 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_latest_running_strategy(self,strategy_name) -> Optional[StrategyParameter]:
        """获取第一个状态为 running 的策略记录"""
        try:
            return (
                self.session.query(StrategyParameter)
                .filter_by(status='running',strategy_name = strategy_name)
                .order_by(desc(StrategyParameter.create_time))
                .first()
            )
        except SQLAlchemyError as e:
            logger.error(f"获取第一个 running 策略记录失败: {e}")
            raise
        finally:
            self.session.close()

    def get_running_strategies(self) -> list[StrategyParameter]:
        """获取所有状态为 running 的完整记录"""
        try:
            return (
                self.session.query(StrategyParameter)
                .filter_by(status='running')
                .all()
            )
        except SQLAlchemyError as e:
            logger.error(f"获取 running 策略记录失败: {e}")
            raise
        finally:
            self.session.close()

    def add(self, **kwargs) -> StrategyParameter:
        """新增策略参数"""
        try:

            new_param = StrategyParameter(**kwargs)
            self.session.add(new_param)
            self.session.commit()
            self.session.refresh(new_param)  # 刷新获取最新 id 等信息
            logger.info(f"新增策略参数成功: {new_param}")
            return new_param
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"新增策略参数失败: {e}")
            raise
        finally:
            self.session.close()

    def get_by_id(self, param_id: int) -> Optional[StrategyParameter]:
        """根据 id 查询策略参数"""
        try:
            return self.session.query(StrategyParameter).filter_by(id=param_id).first()
        except SQLAlchemyError as e:
            logger.error(f"查询策略参数失败: {e}")
            raise
        finally:
            self.session.close()

    def get_all(self) -> list[StrategyParameter]:
        """查询所有策略参数"""
        try:
            return self.session.query(StrategyParameter).all()
        except SQLAlchemyError as e:
            logger.error(f"查询所有策略参数失败: {e}")
            raise
        finally:
            self.session.close()

    def update_by_uid(self, strategy_uid: str, **kwargs) -> Optional[StrategyParameter]:
        """根据 strategy_uid 更新策略参数"""
        try:
            obj = self.session.query(StrategyParameter).filter_by(strategy_uid=strategy_uid).first()
            if not obj:
                return None
            for k, v in kwargs.items():
                if hasattr(obj, k):
                    setattr(obj, k, v)
            self.session.commit()
            self.session.refresh(obj)
            return obj
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"根据 strategy_uid 更新策略参数失败: {e}")
            raise
        finally:
            self.session.close()

    def delete(self, param_id: int) -> bool:
        """删除策略参数"""
        try:
            obj = self.session.query(StrategyParameter).filter_by(id=param_id).first()
            if not obj:
                return False
            self.session.delete(obj)
            self.session.commit()
            return True
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"删除策略参数失败: {e}")
            raise
        finally:
            self.session.close()
