from sqlalchemy import Column, Integer, String, Enum, DateTime
from datetime import datetime
from config.db_connect_session import Base

class Account(Base):
    __tablename__ = "accounts"

    id = Column("id", Integer, primary_key=True, autoincrement=True)
    account_name = Column("account_name", String(100), nullable=False)
    api_key = Column("api_key", String(255), nullable=False)
    api_secret = Column("api_secret", String(255), nullable=False)
    status = Column("status", Enum('active','inactive'), default='active')
    create_time = Column("create_time", DateTime, default=datetime.now)

    def __repr__(self):
        return f"<Account(id={self.id}, account_name='{self.account_name}', status='{self.status}')>"
