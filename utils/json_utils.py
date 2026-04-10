import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Union


class JsonUtils:

    # 将 grid 参数字典转换成 JSON 字符串（Decimal 转为字符串）
    @staticmethod
    def grid_params_to_json(grid_params: Union[dict, list]) -> str:
        def convert(obj):
            if isinstance(obj, Decimal):
                return str(obj)
            elif isinstance(obj, dict):
                return {k: convert(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert(i) for i in obj]
            return obj

        return json.dumps(convert(grid_params))

    # 从 JSON 字符串恢复为 Python 字典，并将可转为 Decimal 的字段恢复为 Decimal
    @staticmethod
    # def json_to_grid_params(grid_json: str) -> dict:
    def json_to_grid_params(grid_json: str) -> Union[dict, list]:
        def convert(obj):
            if isinstance(obj, str):
                try:
                    return Decimal(obj)
                except InvalidOperation:
                    return obj
            elif isinstance(obj, dict):
                return {k: convert(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert(i) for i in obj]
            return obj

        parsed = json.loads(grid_json)
        return convert(parsed)

    @staticmethod
    def rules_to_json(rules: dict) -> str:
        """
        将交易规则 dict 转换为 JSON 格式字符串
        （其中 Decimal 类型会转为 str 保存）
        """

        def convert(obj):
            if isinstance(obj, Decimal):
                return str(obj)  # Decimal 转字符串
            elif isinstance(obj, dict):
                return {k: convert(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert(i) for i in obj]
            return obj

        converted_rules = convert(rules)
        return json.dumps(converted_rules, ensure_ascii=False)


    @staticmethod
    def json_to_rules(rules_json: str) -> dict:
        """
        将 JSON 格式字符串转换为 dict，
        并把能转成 Decimal 的字符串转回 Decimal
        """

        def convert(obj):
            if isinstance(obj, str):
                try:
                    # 尝试转成 Decimal
                    return Decimal(obj)
                except InvalidOperation:
                    return obj  # 转不了就保留原字符串
            elif isinstance(obj, dict):
                return {k: convert(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert(i) for i in obj]
            return obj

        parsed = json.loads(rules_json)
        return convert(parsed)

    @staticmethod
    def serialize_balances(balances: dict) -> dict:
        """
        将资产余额字典中的 Decimal 转换为 str，方便存储到 JSON 字段
        """
        return {asset: str(amount) if isinstance(amount, Decimal) else str(amount)
                for asset, amount in balances.items()}

    @staticmethod
    def deserialize_balances(balances: dict) -> dict:
        """
        将 JSON 字段中的资产余额字符串转回 Decimal
        """
        return {asset: Decimal(amount) for asset, amount in balances.items()}

    @staticmethod
    def to_json(data):
        """将 Python 对象转换成 JSON 字符串"""
        return json.dumps(data, default=str, ensure_ascii=False)

    @staticmethod
    def from_json(json_str):
        """将 JSON 字符串转换为 Python 对象"""
        if not json_str:
            return {}
        return json.loads(json_str)

    @staticmethod
    def append_snapshot(existing_json: str, new_snapshot: dict):
        """
        将新快照追加到已有 JSON 历史记录中
        existing_json: 数据库中已有 JSON 字符串
        new_snapshot: 本次快照字典，建议先用 serialize_balances 转换
        返回更新后的 JSON 字符串
        """
        history = JsonUtils.from_json(existing_json)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        history[timestamp] = new_snapshot
        return JsonUtils.to_json(history)