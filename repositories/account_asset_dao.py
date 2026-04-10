from typing import Optional, List
from sqlalchemy import desc
from sqlalchemy.exc import SQLAlchemyError
from config.db_connect_session import get_db_session
from models.account_asset import AccountAsset  # 修改为你的实际文件路径
from utils.logger import logger


class AccountAssetDAO:
    """AccountAsset 表的数据库操作类"""

    def __init__(self):
        self.session = get_db_session()

    def add(self, **kwargs) -> AccountAsset:
        """新增资产记录"""
        try:
            new_record = AccountAsset(**kwargs)
            self.session.add(new_record)
            self.session.commit()
            self.session.refresh(new_record)
            logger.info(f"新增 AccountAsset 成功: {new_record}")
            return new_record
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"新增 AccountAsset 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_by_id(self, strategy_uid: int) -> Optional[AccountAsset]:
        """根据 id 查询资产记录"""
        try:
            return self.session.query(AccountAsset).filter_by(strategy_uid=strategy_uid).first()
        except SQLAlchemyError as e:
            logger.error(f"查询 AccountAsset 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_all(self) -> List[AccountAsset]:
        """获取所有资产记录"""
        try:
            return self.session.query(AccountAsset).all()
        except SQLAlchemyError as e:
            logger.error(f"查询所有 AccountAsset 失败: {e}")
            raise
        finally:
            self.session.close()

    def get_latest_by_strategy_uid(self, strategy_uid: str) -> Optional[AccountAsset]:
        """获取指定 strategy_uid 的最新资产记录"""
        try:
            return (
                self.session.query(AccountAsset)
                .filter_by(strategy_uid=strategy_uid)
                .order_by(desc(AccountAsset.created_at))
                .first()
            )
        except SQLAlchemyError as e:
            logger.error(f"获取最新 AccountAsset 记录失败: {e}")
            raise
        finally:
            self.session.close()

    def get_all_by_strategy_uid(self, strategy_uid: str) -> List[AccountAsset]:
        """获取指定 strategy_uid 的所有资产记录"""
        try:
            return (
                self.session.query(AccountAsset)
                .filter_by(strategy_uid=strategy_uid)
                .order_by(desc(AccountAsset.created_at))
                .all()
            )
        except SQLAlchemyError as e:
            logger.error(f"查询 AccountAsset 列表失败: {e}")
            raise
        finally:
            self.session.close()

    def update_by_id(self, asset_id: int, **kwargs) -> Optional[AccountAsset]:
        """根据 id 更新资产记录"""
        try:
            obj = self.session.query(AccountAsset).filter_by(strategy_uid=asset_id).first()
            if not obj:
                return None
            for k, v in kwargs.items():
                if hasattr(obj, k):
                    setattr(obj, k, v)
            self.session.commit()
            self.session.refresh(obj)
            logger.info(f"更新 AccountAsset 成功: {obj}")
            return obj
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"更新 AccountAsset 失败: {e}")
            raise
        finally:
            self.session.close()

    def delete(self, asset_id: int) -> bool:
        """根据 id 删除资产记录"""
        try:
            obj = self.session.query(AccountAsset).filter_by(id=asset_id).first()
            if not obj:
                return False
            self.session.delete(obj)
            self.session.commit()
            logger.info(f"删除 AccountAsset 成功: id={asset_id}")
            return True
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"删除 AccountAsset 失败: {e}")
            raise
        finally:
            self.session.close()


    def get_latest(self) -> Optional[AccountAsset]:
        """获取 AccountAsset 表中最新的一条记录（全表）"""
        try:
            return (
                self.session.query(AccountAsset)
                .order_by(desc(AccountAsset.created_at))
                .first()
            )
        except SQLAlchemyError as e:
            logger.error(f"获取最新 AccountAsset 全表记录失败: {e}")
            raise
        finally:
            self.session.close()
