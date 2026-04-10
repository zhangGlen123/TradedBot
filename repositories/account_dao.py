from config.db_connect_session import get_db_session
from models.account import Account


class AccountDAO:
    def __init__(self):
        self.session = get_db_session()

    def get_active_accounts(self):
        return self.session.query(Account).filter_by(status='active').all()

    def get_account_by_name(self, account_name: str):
        return self.session.query(Account).filter_by(account_name=account_name).first()
