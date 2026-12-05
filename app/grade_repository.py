import json
import os
import boto3

from decimal import Decimal
from botocore.exceptions import ClientError

from app.schemas import GradeRecord

class DuplicateGradeError(Exception):
    pass

def _grade_table():
    table_name = os.getenv("DYNAMODB_TABLE")
    if not table_name:
        raise RuntimeError("DYNAMODB_TABLE is required.")

    dynamodb = boto3.resource("dynamodb")
    return dynamodb.Table(table_name)

def save_grade(record: GradeRecord) -> None:
    record_json = record.model_dump_json()
    item = json.loads(record_json, parse_float=Decimal)

    table = _grade_table()

    try:
        table.put_item(Item=item, ConditionExpression="attribute_not_exists(request_id)")
    except ClientError as exc:
        error_code = exc.response["Error"]["Code"]

        if error_code == "ConditionalCheckFailedException":
            raise DuplicateGradeError(record.request_id, record.revision) from exc

        raise

def get_grade(request_id: str) -> GradeRecord | None:
    table = _grade_table()
    response = table.get_item(Key={"request_id": request_id}, ConsistentRead=True)

    item = response.get("Item")
    if item is None:
        return None

    item_json = json.dumps(item, default=_decimal_to_number)

    return GradeRecord.model_validate_json(item_json)

def _decimal_to_number(value: object) -> int | float:
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)

        return float(value)

    raise TypeError(f"Unsupported value type: {type(value).__name__}")