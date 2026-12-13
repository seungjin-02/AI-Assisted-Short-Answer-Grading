# 배포 및 운영 기록

[프로젝트 개요](../README.md) · [API 계약과 예제](architecture.md) · [요청 로그 코드](../app/utils/structured_logging.py)


## 배포를 재현하는 순서

1. 저장소 루트에서 README의 Docker 명령으로 빌드하고 컨테이너의 상태와 화면을 확인합니다. 컨테이너 이미지는 서울 리전 ECR에 등록하고 태그와 digest를 기록합니다. 기존 배포의 소스는 `f342a95`이며 이미지 태그는 `short-answer-grading:f342a95`입니다. 재빌드한 경우에는 새 이미지의 digest를 확인합니다.
2. 문자열 파티션 키가 `request_id`인 DynamoDB 테이블과 CloudWatch 로그 그룹을 준비합니다. API 키는 Secrets Manager에 보관합니다.
3. ECS 클러스터에서 Express Mode 서비스를 구성합니다. 검증한 설정은 Fargate x86_64, 1 vCPU, 메모리 2GB, 포트 8000, 상태 확인 경로 `/health`, 최소·최대 태스크 각각 1개입니다. 이미지와 역할은 해당 계정에서 선택합니다.
4. `DYNAMODB_TABLE`은 일반 환경변수로 테이블 이름을 전달합니다. `OPENAI_API_KEY`만 보안 암호 참조로 지정합니다. 로그 드라이버에는 대상 로그 그룹과 스트림 접두사를 연결합니다.
5. 발표 환경에서는 인터넷 공개 HTTPS를 사용했습니다. 서비스 생성과 태스크 RUNNING을 따로 확인한 뒤 대상 그룹 상태와 `/health`를 점검합니다. 기동에 실패하면 중지 이유와 컨테이너 로그를 함께 확인합니다.

### 실행 주체별로 필요한 권한

아래는 설정과 코드에서 확인한 필요 작업입니다.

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

| 요청 | 상태 | 횟수 | 중앙값 | 최소~최대 |
| --- | ---: | ---: | ---: | ---: |
| GET /health | 200 | 5 | 27 ms | 25~381 ms |
| GET /review | 200 | 5 | 28 ms | 26~38 ms |
| S3·EBS 상세 조회 | 200 | 5 | 61 ms | 52~76 ms |
| ROLLBACK 상세 조회 | 200 | 5 | 65 ms | 61~76 ms |
| POST /grade에 빈 객체 전송 | 422 | 5 | 24 ms | 24~25 ms |


### 로컬 장애 시험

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

