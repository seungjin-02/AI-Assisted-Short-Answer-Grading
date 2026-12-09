# 아키텍처

[README로 돌아가기](../README.md)

## 요청 처리 흐름

```mermaid
flowchart TB
    UI["브라우저 대시보드"]
    API["FastAPI"]
    ADAPTER["AI 응답 검증 · 평가 어댑터"]
    MODEL["OpenAI Responses API"]
    CORE["규칙 기반 Core"]
    DB["DynamoDB"]
    LOG["구조화 요청 로그"]

    UI -->|"채점 · 요청 ID 조회"| API
    API -->|"채점 입력"| ADAPTER
    ADAPTER <-->|"조건별 평가 · 인용문"| MODEL
    ADAPTER <-->|"DecisionEvent · 판정과 Signal"| CORE
    API <-->|"결과 저장 · 단건 읽기"| DB
    API --> LOG
```

1. **입력 검증** · FastAPI가 UUID v4 요청 ID와 문제·답안·필수 조건의 형식을 검사합니다.
2. **AI 제안 생성** · 모델이 전체 제안, 확신도, 이유와 함께 필수 조건별 상태 및 인용문을 반환합니다. 서버는 응답 스키마를 검사하며 요청한 조건 ID가 정확히 한 번씩 포함됐는지 확인합니다.
3. **근거 확인과 규칙 평가** · 평가 어댑터는 충족·반대 판정에 쓰인 인용문이 학생 답안 문자열에 포함되는지 확인하고 `DecisionEvent`를 생성합니다. 조건의 의미 판단은 모델이 담당하고, Core는 조건 상태와 인용 확인 결과를 기존 규칙으로 해석합니다.
4. **저장과 재조회** · DynamoDB에 AI 제안, Core 판정과 Signal, 조건별 검토, 버전 정보를 한 건으로 저장합니다. 감사와 단건 조회에는 같은 `request_id`를 사용합니다.

주요 코드 위치는 [FastAPI 진입점](../app/main.py), [OpenAI 요청 및 검증](../app/services/grading_service.py), [평가 어댑터](../app/services/evaluation_service.py), [Core 파이프라인](../core/main.py), [DynamoDB 저장소](../app/grade_repository.py)입니다.

## Core가 검토를 요청하는 기준

| 신호 | 발동 조건 |
| --- | --- |
| `grading_decision_conflict` | 기준상 판정이 인정 또는 불인정으로 확정됐고 AI 제안과 다름 |
| `grading_evidence_unverified` | 충족 또는 반대 판정에 쓰인 인용문을 원문에서 찾지 못함 |
| `grading_condition_uncertain` | 기준상 판정이 보류됐고 의미가 불명확한 조건이 있음 |
| `grading_low_confidence` | 모델 자기평가 확신도가 0.70 이하이며 조건 불명확 신호로 이미 반영되지 않음 |

Core는 **언급 누락** 또는 **인용문이 확인된 반대 판정**이 있으면 기준상 불인정으로 판정합니다. 모든 조건이 충족으로 평가되고 인용문이 확인되면 인정합니다. 그 외에는 판정을 보류합니다. 판정 보류 또는 위험·불확실성 점수가 있으면 `WARN`과 사람 검토 필요를 표시합니다. `INFO`는 규칙상 추가 검토 신호가 없음을 뜻합니다. 모델 확신도는 모델의 자기평가이며, 채점 품질은 사람이 확정한 별도의 답안셋으로 측정합니다.

## API와 추적 정보

| 요청 | 성공 | 실패 예시 |
| --- | --- | --- |
| `POST /grade` | `201` · AI 제안, Core 검토, 조건별 근거 반환 | `422` 입력 오류, `409` 중복 요청 ID, `502` 모델 오류·출력 계약 위반, `504` 모델 타임아웃 |
| `GET /grades/{request_id}` | `200` · 저장 결과 반환 | `404` 저장 결과 없음 |
| `GET /health` | `200` · 프로세스 응답 확인 | 외부 모델·DB 연동 상태는 실제 채점과 저장 조회로 확인 |

| 필드 | 용도 |
| --- | --- |
| `request_id` | 제출 단위 식별자. DynamoDB 파티션 키이며 응답·로그·상세 조회를 연결 |
| `event_id` | Core 검토 건의 식별자 |
| `model_version`, `prompt_version`, `prompt_hash` | 결과를 만든 모델과 프롬프트 추적 |
| `ai_latency_ms`, `latency_ms` | 각각 모델 호출 시간과 전체 처리 시간 |

DynamoDB 쓰기는 조건부 저장으로 같은 요청 ID의 레코드를 덮어쓰지 않습니다. 제출 오류 후 브라우저에서 같은 입력으로 재시도하면 해당 ID의 저장 여부를 먼저 확인합니다. 서버가 중복을 감지하는 시점은 저장 단계이므로, 같은 ID의 동시 호출은 모델 호출 비용을 중복 발생시킬 수 있습니다.

탐색 목록은 해당 탭의 제출 ID를 브라우저 세션에 보관합니다. 과거 저장 결과는 요청 ID로 직접 조회합니다. 학생 답안 전문은 서버 레코드에 넣지 않으며 현재 열린 페이지에서 새로 채점한 동안만 표시합니다. 저장 결과에는 조건별 인용문과 평가 근거가 포함될 수 있습니다.

## OpenAI와 DynamoDB 연동 실행

로컬 개발에서 실제 모델과 저장소를 연결하려면 Python 3.12 환경에 `requirements.txt`를 설치하고 아래 실행 설정을 준비합니다.

| 설정 | 값 |
| --- | --- |
| `OPENAI_API_KEY` | 로컬 실행 환경에 주입한 OpenAI 키 |
| `OPENAI_MODEL` | 사용할 OpenAI 모델 ID. 생략 시 코드의 기본값 적용 |
| `DYNAMODB_TABLE` | 문자열 파티션 키 `request_id`로 생성한 테이블 이름 |
| `AWS_DEFAULT_REGION` | 테이블이 위치한 리전 |
| AWS 자격 증명 | 로컬 AWS 프로필 또는 배포 환경의 실행 역할로 제공 |

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

[Swagger UI](http://127.0.0.1:8000/docs)의 `POST /grade`에서 다음 요청을 실행할 수 있습니다. 재실행할 때는 새 UUID v4를 사용합니다.

```json
{
  "request_id": "c4cee920-d35c-4864-9e07-173106c21510",
  "input": {
    "question": "Amazon S3와 Amazon EBS는 데이터를 어떤 방식으로 저장하며, 각각 어디에 사용하나요?",
    "reference_answer": "S3는 객체 스토리지로 파일이나 백업을 보관합니다. EBS는 블록 스토리지로 EC2에 연결하는 디스크입니다.",
    "student_answer": "S3는 백업 파일을 객체로 저장합니다. EBS는 EC2에 연결해 디스크처럼 사용합니다.",
    "required_conditions": [
      "S3는 객체 단위로 데이터를 저장한다.",
      "EBS는 EC2 인스턴스에 연결하는 디스크로 쓰인다.",
      "EBS는 블록 단위로 데이터를 저장한다."
    ]
  }
}
```

저장 완료 후 응답의 `request_id`를 `GET /grades/{request_id}`에 넣으면 같은 결과를 조회할 수 있습니다. 실제 모델의 제안과 확신도는 README의 고정 예시와 다를 수 있습니다.

## AWS 배포 구성

```mermaid
flowchart TB
    IMAGE["Docker 이미지 · ECR"]
    ENTRY["서비스 접속 경로"]
    TASK["ECS/Fargate · FastAPI 컨테이너"]
    ENTRY -->|"HTTPS 접속"| TASK
    IMAGE -->|"태스크가 이미지 가져오기"| TASK
    TASK -->|"채점 요청"| API["OpenAI"]
    TASK -->|"저장 · 조회"| DB["DynamoDB"]
    TASK -->|"컨테이너 로그"| CW["CloudWatch Logs"]
```

배포 시 컨테이너는 포트 `8000`에서 실행하고, 접속 경로는 `/health`로 서비스 상태를 확인합니다. 이미지 다운로드와 로그 전송은 ECS 태스크 실행 역할로 설정하고, DynamoDB 접근은 태스크 역할에 대상 테이블의 `PutItem`·`GetItem` 권한을 부여합니다. OpenAI 키는 런타임 비밀값으로 주입합니다. `request_completed` 로그에서 `request_id`, HTTP 상태, 실패 단계와 저장 결과를 확인할 수 있습니다.

현재 Docker 이미지 빌드와 기동은 CI에서 검증했습니다. AWS 외부 엔드포인트로 실제 채점·저장·재조회와 CloudWatch 로그를 연결하는 검증은 배포 이후에 수행합니다.
