import json
import os
import boto3

from decimal import Decimal
from botocore.exceptions import ClientError

from app.schemas import GradeRecord, GradeListResponse, GradeSearch, GradeCursor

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
    item = json.loads(record_json, parse_float=Decimal) # DynamoDB가 읽을 수 있는 숫자 타입으로 변환

    table = _grade_table()

    try:
        table.put_item(Item=item, ConditionExpression="attribute_not_exists(request_id)") # ConditionExpression: aws가 읽는 저장을 허용하는 조건
    except ClientError as exc:
        error_code = exc.response["Error"]["Code"]

        if error_code == "ConditionalCheckFailedException":
            raise DuplicateGradeError(record.request_id) from exc

        raise

def get_grade(request_id: str) -> GradeRecord | None:
    table = _grade_table()
    response = table.get_item(Key={"request_id": request_id}, ConsistentRead=True) # ConsistentRead: 저장 직후 조회할 때도 반영된 데이터 읽기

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

def _read_all_grades() -> list[GradeRecord]:
    table = _grade_table()
    grades: list[GradeRecord] = []

    page = table.scan(ConsistentRead=True)

    while True:
        for item in page.get("Items", []):
            item_json = json.dumps(item, default=_decimal_to_number)
            grades.append(GradeRecord.model_validate_json(item_json))

        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            return grades

        # DynamoDB에서 아직 읽지 않은 항목이 있으면 이어서 읽는다
        page = table.scan(
            ConsistentRead=True,
            ExclusiveStartKey=last_key,
        )


def _matches_search(grade: GradeRecord, query: GradeSearch) -> bool:
    review = grade.review

    if query.level is not None and review.level != query.level:
        return False

    if query.human is not None and review.human_required != query.human:
        return False

    if query.rubric is not None:
        expected_decision = None if query.rubric == "hold" else query.rubric
        if review.rubric_decision != expected_decision:
            return False

    if query.created_from is not None and grade.created_at < query.created_from:
        return False

    if query.created_to is not None and grade.created_at >= query.created_to:
        return False

    return True


def search_grades(query: GradeSearch) -> GradeListResponse:
    # 1. 저장된 결과 중 검색 조건에 맞는 것만 남긴다
    matches = []
    for grade in _read_all_grades():
        if _matches_search(grade, query):
            matches.append(grade)

    # 2. 생성 시각으로 정렬한다. 시각이 같으면 요청 ID로 순서를 정한다
    newest_first = query.sort_order == "desc" # True / False
    matches.sort(key=lambda grade: (grade.created_at, grade.request_id), reverse=newest_first)

    # 3. 더보기 요청이면 이전 페이지의 마지막 결과 다음부터 이어간다
    if query.cursor_created_at is not None and query.cursor_request_id is not None:
        last_seen = (query.cursor_created_at, str(query.cursor_request_id))
        remaining = []

        for grade in matches:
            current = (grade.created_at, grade.request_id)

            if newest_first and current < last_seen:
                remaining.append(grade)
            elif not newest_first and current > last_seen:
                remaining.append(grade)

        matches = remaining

    # 4. 화면에 보여줄 개수만 자르고 더 읽을 결과가 있으면 커서를 만든다
    alerts = matches[:query.limit]
    next_cursor = None

    if len(matches) > query.limit:
        last_grade = alerts[-1]
        next_cursor = GradeCursor(
            created_at=last_grade.created_at,
            request_id=last_grade.request_id,
        )

    return GradeListResponse(
        alerts=alerts,
        count=len(alerts),
        limit=query.limit,
        next_cursor=next_cursor,
    )