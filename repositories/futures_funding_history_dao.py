from typing import Optional, List
from sqlalchemy.exc import SQLAlchemyError

from config.db_connect_session import get_db_session
from models.futures_funding_history import FuturesFundingHistory
from utils.logger import logger


class FuturesFundingHistoryDAO:
    def __init__(self):
        self.session = get_db_session()

    def get_existing_tran_ids(
            self,
            strategy_uid: str,
            symbol: str,
    ) -> List:
        """
        获取当前策略 + 交易对下，已存在的 funding tran_id（用于去重）
        """
        try:
            rows = (
                self.session.query(FuturesFundingHistory)
                .filter(
                    FuturesFundingHistory.strategy_uid == strategy_uid,
                    FuturesFundingHistory.symbol == symbol,
                )
                .all()
            )

            # rows: [(tran_id,), (tran_id,), ...]
            # return [r[0] for r in rows if r[0] is not None]
            return rows
        except SQLAlchemyError as e:
            logger.error(f"查询已存在 tran_id 失败: {e}")
            raise e
        finally:
            self.session.close()

    def add(self, **kwargs) -> Optional[FuturesFundingHistory]:
        """
        新增一条资金费记录（支持动态字段）
        """
        try:
            obj = FuturesFundingHistory(**kwargs)
            self.session.add(obj)
            self.session.commit()
            return obj
        except SQLAlchemyError as e:
            logger.error(f"新增 futures_funding_history 失败: {e}")
            self.session.rollback()
            raise e
        finally:
            self.session.close()
