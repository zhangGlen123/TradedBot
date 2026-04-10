from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# 数据库连接配置，请根据实际修改
# DATABASE_URI = 'mysql+mysqlconnector://root:root@localhost:3306/tradebot'
DATABASE_URI = 'mysql+pymysql://root:root@localhost:3306/tradebot'
# 服务器上的数据库密码
# DATABASE_URI = 'mysql+mysqlconnector://root:3d47de193726c996@localhost:3306/tradebot'

# 创建数据库引擎
engine = create_engine(DATABASE_URI, echo=False, pool_pre_ping=True)

# 基类
Base = declarative_base()

# 会话工厂
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

# 获取会话函数
def get_db_session():
    return SessionLocal()

# 5. (可选) 自动创建表的便捷方法
def init_db():
    # 这一步会根据 Base 自动创建所有已定义的表
    Base.metadata.create_all(bind=engine)
