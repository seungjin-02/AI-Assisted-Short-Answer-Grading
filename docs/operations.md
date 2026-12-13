# 배포 및 운영 기록

[프로젝트 개요](../README.md) · [API 계약과 예제](architecture.md) · [요청 로그 코드](../app/utils/structured_logging.py)

2026년 12월 13일, 서울 리전에서 확인한 내용입니다. 발표용 공개 서비스에는 가상 답안만 사용했습니다. 기록을 읽는 사람에게 조건별 인용과 판정 이유가 보일 수 있습니다.

## 배포를 재현하는 순서

1. 저장소 루트에서 README의 Docker 명령으로 빌드하고 컨테이너의 상태와 화면을 확인합니다. 컨테이너 이미지는 서울 리전 ECR에 등록하고 태그와 digest를 기록합니다. 기존 배포의 소스는 `f342a95`이며 이미지 태그는 `short-answer-grading:f342a95`입니다. 재빌드한 경우에는 새 이미지의 digest를 확인합니다.
2. 문자열 파티션 키가 `request_id`인 DynamoDB 테이블과 CloudWatch 로그 그룹을 준비합니다. API 키는 Secrets Manager에 보관합니다.
3. ECS 클러스터에서 Express Mode 서비스를 구성합니다. 검증한 설정은 Fargate x86_64, 1 vCPU, 메모리 2GB, 포트 8000, 상태 확인 경로 `/health`, 최소·최대 태스크 각각 1개입니다. 이미지와 역할은 해당 계정에서 선택합니다.
4. `DYNAMODB_TABLE`은 일반 환경변수로 테이블 이름을 전달합니다. `OPENAI_API_KEY`만 보안 암호 참조로 지정합니다. 로그 드라이버에는 대상 로그 그룹과 스트림 접두사를 연결합니다.
5. 발표 환경에서는 인터넷 공개 HTTPS를 사용했습니다. 서비스 생성과 태스크 RUNNING을 따로 확인한 뒤 대상 그룹 상태와 `/health`를 점검합니다. 기동에 실패하면 중지 이유와 컨테이너 로그를 함께 확인합니다.

### 실행 주체별로 필요한 권한

아래는 설정과 코드에서 확인한 필요 작업입니다. 실제 계정에 연결된 IAM 정책 전체를 감사하지는 않았습니다.

| 주체 | 작업 | 대상 |
| --- | --- | --- |
| ECS 실행 역할 | `ecr:GetAuthorizationToken` | 레지스트리 인증, Resource `*` |
| ECS 실행 역할 | `ecr:BatchGetImage`, `ecr:GetDownloadUrlForLayer`, `ecr:BatchCheckLayerAvailability` | 배포 이미지 저장소 |
| ECS 실행 역할 | `secretsmanager:GetSecretValue` | 지정한 API 키 보안 암호 |
| ECS 실행 역할 | `logs:CreateLogStream`, `logs:PutLogEvents` | 서비스 로그 그룹의 스트림 |
| 앱 태스크 역할 | `dynamodb:PutItem`, `dynamodb:GetItem`, `dynamodb:Scan` | 채점 결과 테이블 |
| Express Mode 인프라 역할 | 서비스 연결 인프라 관리 | 로드 밸런서 및 관련 자원 |

[실행 역할 설명](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_execution_IAM_role.html) · [AWS 실행 역할 정책](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonECSTaskExecutionRolePolicy.html)

## 정상 요청과 오류 추적

발표 검증에서는 가상 답안으로 POST /grade의 201과 GET /grades/{request_id}의 200을 확인했습니다. 빈 객체를 보냈을 때는 422 응답의 ID로 CloudWatch에서 같은 요청을 찾았습니다. 실패 단계는 `request_validation`, 저장 결과는 `not_attempted`였습니다.

응답의 ID로 `request_completed` 이벤트를 찾습니다. 같은 ID를 여러 번 조회할 수 있으므로 시각, 상태 코드, 저장 결과도 대조합니다. `latency_ms`는 서버 처리 시간이고 `ai_latency_ms`는 모델 호출 구간입니다.

### 공개 HTTPS 점검

한국 시간 22시 05분에 아래 다섯 요청을 차례로 보내고 한 차례가 끝날 때마다 1초씩 쉬었습니다. 다섯 차례 모두 예상 상태를 반환했습니다. 이 점검은 새로운 AI 채점이나 데이터 저장을 수행하지 않았습니다.

| 요청 | 상태 | 횟수 | 중앙값 | 최소~최대 |
| --- | ---: | ---: | ---: | ---: |
| GET /health | 200 | 5 | 27 ms | 25~381 ms |
| GET /review | 200 | 5 | 28 ms | 26~38 ms |
| S3·EBS 상세 조회 | 200 | 5 | 61 ms | 52~76 ms |
| ROLLBACK 상세 조회 | 200 | 5 | 65 ms | 61~76 ms |
| POST /grade에 빈 객체 전송 | 422 | 5 | 24 ms | 24~25 ms |

PowerShell에서 네트워크 시간을 포함해 응답 수신까지 측정했습니다. 첫 상태 확인에 381ms가 걸렸습니다. 화면 렌더링, 동시 처리량과 전체 서비스의 가용성은 측정하지 않았습니다. CloudWatch 재조회 권한이 없어 이 25건의 서버 로그는 대조하지 못했습니다.

### 로컬 장애 시험

FastAPI TestClient에서 OpenAI 클라이언트와 저장·조회 함수를 대체했습니다. 다음 8건에서 응답과 구조화 로그의 ID, 상태 코드, 실패 단계, 저장 결과 및 대역 호출 횟수가 예상과 일치했습니다.

| 시험 | HTTP | 실패 단계 | 저장 결과 |
| --- | ---: | --- | --- |
| 정상 채점 | 201 | 없음 | saved |
| 저장 기록 조회 | 200 | 없음 | not_attempted |
| 없는 ID 조회 | 404 | lookup | not_attempted |
| 필수 입력 누락 | 422 | request_validation | not_attempted |
| 중복 ID | 409 | persistence | duplicate |
| 저장 함수 예외 | 500 | persistence | failed |
| 모델 응답의 조건 ID 불일치 | 502 | ai_output_validation | not_attempted |
| 모델 시간 초과 예외 | 504 | ai_call | not_attempted |

중복 저장을 막는 시점은 모델이 응답한 뒤입니다. 같은 ID로 다시 제출해도 모델 비용은 발생할 수 있습니다. 응답을 놓쳤다면 저장 여부를 먼저 조회합니다.

## AI 평가 범위

로컬 FastAPI에서 실제 OpenAI 응답과 Core를 사용하고 저장소는 메모리로 대체했습니다. 모델은 `gpt-6-luna`, 프롬프트는 `grade-v5`입니다. 질문 25개에 대한 가상 답안 120개 중 117개에서 제안이 사전 판정과 같았습니다. 입력 검증용 10건은 제외했습니다.

개발 사례를 포함한 평가이므로 독립 검증 목표 달성 여부는 미확인입니다. 추가 검토 신호가 있던 4건은 모두 제안이 사전 판정과 같았습니다. 사전 판정과 달랐던 3건에는 신호가 없었습니다. 인용한 부분과 나머지 문장이 충돌하는지 사람이 함께 읽어야 합니다.

## 비용 및 종료 절차

태스크 1개, 전용 ALB 1개, 공인 IPv4 3개를 같은 시간 동안 유지하는 가정입니다. 2026년 12월 13일 산정한 시간당 기본 비용은 $0.09428이며 24시간 약 $2.26, 20시간 약 $1.89, 720시간 약 $67.88입니다. 모델 호출료, 트래픽, 로그, 저장 비용, 세금과 크레딧은 제외했습니다. 실제 청구액은 사용 내역을 확인해야 합니다.

공개 환경에는 사용자별 과금 제한과 인증이 없습니다. 실제 학생 데이터 도입 전에는 접근 제어, 호출량 제한과 보관 정책이 필요합니다.

발표 종료가 결정되면 서비스와 ALB, 대상 그룹의 연결 및 공유 여부를 확인합니다. 해당 Express 서비스만 삭제한 뒤 실행 태스크가 0개인지, 전용 ALB와 대상 그룹이 정리됐는지 확인합니다. 공유 ALB와 기존 테이블, 키 및 로그는 보존하고 추가 청구 여부를 확인합니다.

[AWS Express Mode 종료 절차](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-delete-task.html)
