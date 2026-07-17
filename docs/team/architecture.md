# 시스템 아키텍처

> 관련 문서: `docs/intro.md`(개요·파이프라인), `docs/problem.md`(문제정의·리스크), `docs/spec.md`(단계별 실행계획·데이터 스키마)

본 문서는 8단계 파이프라인(도면표준화 → CAD객체추출 → 제조Feature생성 → BOM·공정생성 → 원가계산 → 견적승인 → 생산실적피드백 → 모델재학습) 전체를 관통하는 시스템 아키텍처를 정의한다. Rule Engine 우선 원칙과 신뢰도 기반 반자동 승인 체계(95%↑ 자동, 80~95% 확인 후 승인, 80%↓ 수작업)를 시스템 경계 설계에 반영한다.

## 1. 전체 컴포넌트 다이어그램

```mermaid
flowchart TB
    subgraph Client["클라이언트 계층"]
        UI_UP[CAD 업로드 화면]
        UI_VER[객체 검증 화면]
        UI_BOM[BOM·Routing 검토 화면]
        UI_QT[견적 화면]
        UI_FB[피드백 화면]
        UI_AGT[AI Agent 질의 화면]
    end

    subgraph GW["API Gateway / BFF"]
        APIGW[REST/GraphQL Gateway\n인증·인가·요청라우팅]
    end

    subgraph Sync["동기 처리 영역 (요청-응답)"]
        SVC_UP[업로드 서비스]
        SVC_VER[검증 서비스]
        SVC_BOM[BOM 조회·승인 서비스]
        SVC_QT[견적 조회·승인 서비스]
        SVC_AGT[AI Agent 오케스트레이터]
    end

    subgraph Async["비동기 처리 영역 (이벤트/큐 기반)"]
        MQ[[메시지 브로커\nKafka/RabbitMQ]]
        W_PARSE[CAD Parsing Worker]
        W_VISION[Vision AI·OCR Worker]
        W_FEAT[제조 Feature Engine]
        W_BOM[BOM·Routing 생성 Worker\nRule Engine]
        W_COST[원가 계산 Worker\nRule + XGBoost]
        W_FB[생산실적 피드백 수집기]
        W_TRAIN[모델 재학습 파이프라인]
    end

    subgraph Store["저장소 계층"]
        S3_RAW[(원본 도면 저장소\nObject Storage: DWG/DXF/PDF)]
        DB_JSON[(파싱결과 JSON 저장소\nDocument DB)]
        DB_REL[(관계형 DB\nBOM/견적/승인/마스터코드)]
        DB_VEC[(벡터DB/RAG 인덱스\nAgent 근거자료)]
        MODEL_REG[(모델 아티팩트 레지스트리\nYOLO/OCR/XGBoost/GNN 버전관리)]
        DW[(데이터 웨어하우스\n실적·라벨·학습셋)]
        FEAT_STORE[(Feature Store\n학습·서빙 공용 Feature Vector)]
    end

    subgraph Ext["외부 연계 시스템"]
        ERP[ERP/MES\n수주·재고·생산실적·출하]
        CAD_API[Autodesk CAD API]
    end

    UI_UP --> APIGW
    UI_VER --> APIGW
    UI_BOM --> APIGW
    UI_QT --> APIGW
    UI_FB --> APIGW
    UI_AGT --> APIGW

    APIGW --> SVC_UP --> S3_RAW
    SVC_UP -- 파싱 요청 이벤트 --> MQ
    MQ --> W_PARSE
    W_PARSE <--> CAD_API
    W_PARSE --> DB_JSON
    W_PARSE -- 저신뢰도/스캔 도면 --> MQ
    MQ --> W_VISION
    W_VISION --> DB_JSON
    DB_JSON -- 파싱+비전 결합결과 --> APIGW
    APIGW --> SVC_VER
    SVC_VER --> DB_REL

    SVC_VER -- 검증승인 이벤트 --> MQ
    MQ --> W_FEAT --> DB_REL
    W_FEAT --> FEAT_STORE
    W_FEAT -- Feature 산출 이벤트 --> MQ
    MQ --> W_BOM --> DB_REL
    APIGW --> SVC_BOM --> DB_REL

    SVC_BOM -- BOM승인 이벤트 --> MQ
    MQ --> W_COST
    FEAT_STORE --> W_COST
    W_COST --> MODEL_REG
    W_COST --> DB_REL
    APIGW --> SVC_QT --> DB_REL

    SVC_QT -- 견적확정 이벤트 --> MQ
    MQ --> ERP

    ERP -- 생산실적/원가 Batch or API --> W_FB
    W_FB --> DW
    DW --> W_TRAIN --> MODEL_REG
    FEAT_STORE --> W_TRAIN
    MODEL_REG -. 배포 .-> W_VISION
    MODEL_REG -. 배포 .-> W_COST
    MODEL_REG -. 배포 .-> W_BOM

    APIGW --> SVC_AGT
    SVC_AGT --> DB_VEC
    SVC_AGT --> ERP
    SVC_AGT --> DB_REL
```

## 2. 데이터 흐름 (파이프라인 단계별)

| 단계 | 입력 | 처리 컴포넌트 | 출력 | 저장 위치 |
|---|---|---|---|---|
| ① 도면표준화 | DWG/DXF/PDF 원본 | 업로드 서비스, 단위·좌표계·Revision 표준화 로직 | 표준화된 원본 + 메타데이터 | 원본 저장소(S3_RAW) |
| ② CAD객체추출 | 표준화 도면 | CAD Parsing Worker, Vision AI·OCR Worker | Layer/Block/Line/Circle/Text 및 홀·슬롯·치수 JSON | JSON 저장소(DB_JSON) |
| ③ 제조Feature생성 | 파싱+비전 결합 JSON | 제조 Feature Engine | 원자재 소요량, 이론중량, 타공횟수, 용접길이 등 Feature Vector | 관계형 DB(DB_REL) + Feature Store(FEAT_STORE) |
| ④ BOM·공정생성 | Feature Vector | BOM·Routing Rule Engine | BOM 항목, 공정 Routing, 설비·공수 | 관계형 DB(DB_REL) |
| ⑤ 원가계산 | BOM·Routing | 원가 계산 Worker(Rule + XGBoost) | 자재비·공정비·간접비·마진, SHAP 설명값 | 관계형 DB + 모델 레지스트리 |
| ⑥ 견적승인 | 원가계산 결과 | 견적 조회·승인 서비스, 신뢰도 라우팅 | 승인된 견적서 | 관계형 DB(DB_REL) |
| ⑦ 생산실적피드백 | ERP/MES 실적 데이터 | 피드백 수집기 | 예상-실제 오차 데이터셋 | 데이터 웨어하우스(DW) |
| ⑧ 모델재학습 | 오차 데이터셋 + 누적 라벨 | 재학습 파이프라인 | 갱신된 모델 아티팩트 | 모델 레지스트리(MODEL_REG) |

핵심 연결 키(수주번호–도면번호–도면버전–품목코드–견적번호–BOM번호–생산LOT–출하LOT)는 관계형 DB의 모든 테이블에 공통 참조키로 유지되어, JSON 저장소·DW·모델 레지스트리 간 추적성(견적 근거 추적성 100% 목표)을 보장한다.

## 3. 동기/비동기 처리 경계

### 동기(요청-응답) 처리
- **도면 업로드~원본 저장**: 사용자가 즉시 업로드 완료 여부를 확인해야 하므로 동기 처리.
- **객체 검증 화면 조회/수정**: 담당자가 Overlay 결과를 보고 실시간으로 수정하는 상호작용이므로 동기 API.
- **BOM·견적 조회 및 승인/반려 액션**: 승인 버튼 클릭은 즉시 상태 반영이 필요.
- **AI Agent 질의응답**: 조회·분석·추천은 동기 요청-응답이나, 내부적으로 RAG 검색과 근거 조합은 응답 3초 이내 기준(spec.md 성능검증)을 맞추도록 캐시·사전 인덱싱을 활용.

### 비동기(이벤트/큐) 처리
- **CAD Parsing, Vision AI·OCR**: 처리시간이 가변적이고(대용량 DWG, 스캔 PDF) 실패·재시도가 필요하므로 메시지 큐 기반 워커로 분리. 완료 시 Webhook/폴링으로 UI에 상태 반영.
- **제조 Feature 생성 → BOM·Routing 생성 → 원가계산**: 신뢰도 기반 반자동 승인 체계상 각 단계 사이에 사람의 승인이 개입할 수 있어, 단계 간 결합을 느슨하게(이벤트 기반)하여 특정 단계에서 멈추거나 재시도해도 앞 단계 결과가 보존되도록 설계.
- **생산실적 피드백 연계**: 초기에는 Batch(야간 배치)로 ERP/MES 실적을 수집하고, 고도화 단계에서 API 실시간 연계로 전환(problem.md 리스크 대응방안과 일치).
- **모델 재학습**: 정기 배치(예: 월 1회) 또는 데이터 축적 임계치 도달 시 트리거되는 파이프라인으로, 학습·검증·모델 레지스트리 등록까지 완전 비동기.

### 신뢰도 기반 분기 (동기/비동기 경계에 반영)
| 신뢰도 | 처리 경로 |
|---|---|
| 95% 이상 | 비동기 파이프라인 결과를 자동 견적 후보로 큐잉 → 동기 화면에서 "확인" 수준의 경미한 승인 |
| 80~95% | 비동기 결과를 검증 대기열(Pending Queue)에 적재 → 담당자가 동기 화면에서 확인 후 승인 |
| 80% 미만 | 자동 파이프라인 결과를 참고용으로만 표시 → 수작업 견적 프로세스로 전환, 결과는 재학습용 라벨 데이터로 별도 적재 |

## 4. 저장소 전략

| 저장소 | 데이터 유형 | 기술 후보 | 보존·버전 정책 |
|---|---|---|---|
| 도면 원본 저장소(S3_RAW) | DWG/DXF/PDF/스캔 이미지 원본 | Object Storage(S3 호환) | 도면번호-버전(Revision) 단위 불변 저장, Revision 필수관리 원칙(problem.md) 적용, 최소 원본 영구보존 |
| 파싱결과 JSON 저장소(DB_JSON) | Layer/Block/Geometry/OCR 결과, 신뢰도 점수 | Document DB(MongoDB 등) | 원본 도면 버전과 1:1 매핑, 재파싱 시 신규 버전 기록(덮어쓰기 금지)하여 재현성 확보 |
| 관계형 DB(DB_REL) | 마스터코드, 기준 BOM, Feature, BOM/Routing, 견적, 승인 이력 | RDBMS(PostgreSQL 등) | 연결키(수주-도면-BOM-LOT) 기반 정규화, 승인 이력은 append-only로 감사추적성 확보 |
| 벡터DB/RAG 인덱스(DB_VEC) | Agent 근거자료 임베딩(과거 견적, 재고 정책, 작업지침) | 벡터 검색 엔진 | 원본 문서 변경 시 재인덱싱, 근거 출처·기준시각 메타데이터 필수 저장(환각 방지 원칙) |
| 데이터 웨어하우스(DW) | 라벨 데이터셋, 실제 생산실적, 예상-실제 오차, 학습셋 | DW/DataLake | 장기 보존, 모델 학습 재현을 위한 스냅샷 버전 관리 |
| Feature Store(FEAT_STORE) | dev-bom-quote-engine.md `feature_vector` 스키마(원자재소요량·이론중량·타공횟수·용접길이 등 파생 Feature) | Feature Store(Feast류) | W_FEAT가 쓰고 W_COST(서빙)·W_TRAIN(학습)가 동일 값을 읽어 train/serve skew 방지. §5 GNN 확장 시 그래프 임베딩을 추가 컬럼으로 결합하는 지점 |
| 모델 아티팩트 레지스트리(MODEL_REG) | YOLO/OCR/XGBoost/(향후)GNN 가중치, 하이퍼파라미터, 평가지표 | MLflow류 Model Registry | 모델 버전·학습데이터 스냅샷·성능지표 3종 세트로 관리, 배포 시 롤백 가능하도록 이전 버전 유지 |

**원칙**: 원본(불변) → 파싱결과(버전별 재현 가능) → 정형 데이터(관계형, 추적 가능) → 학습 데이터(DW, 장기 보존) → 모델 아티팩트(레지스트리, 배포 가능) 순으로 계층을 분리하여, 임의 단계에서 문제가 발생해도 이전 단계 데이터로 재처리·재현이 가능하도록 한다.

## 5. 확장 포인트 — GNN 도입 시 교체 지점

Rule Engine 우선 원칙(intro.md, problem.md)에 따라 초기에는 규칙 기반으로 구현하되, 아래 컴포넌트는 인터페이스를 안정적으로 유지한 채 내부 구현만 교체 가능하도록 설계한다.

```mermaid
flowchart LR
    FEAT[제조 Feature Engine] --> ENGINE{BOM·공정 생성 엔진}
    ENGINE -->|Phase 1: Rule 기반| RULE[Rule Engine\n조건표/DB 규칙]
    ENGINE -->|Phase 2: 데이터 축적 후| GNN[GNN 기반 엔진\n객체 관계 그래프 학습]
    RULE --> BOM[BOM/Routing 산출]
    GNN --> BOM
```

- **교체 지점 1 — BOM·공정 Routing 생성기(W_BOM)**: 현재는 재질/두께/홀 수량 등 조건표 기반 Rule Engine(spec.md 5단계). GNN 도입 시, CAD 객체 간 관계(홀-홀 간격, 외곽선-홀 위치, 용접선-부재 연결)를 그래프로 구성해 GNN이 BOM/공정 구조를 예측하도록 교체. 인터페이스는 "제조 Feature Vector + 객체관계 그래프 입력 → BOM/Routing 출력"으로 고정해 상위(원가계산)·하위(제조Feature생성) 컴포넌트에 영향 없이 교체 가능.
- **교체 지점 2 — CAD 객체 간 관계 표현**: Parsing 결과 JSON(DB_JSON)에 객체 간 인접·연결 관계(그래프 엣지)를 사전에 포함하도록 스키마를 확장 설계해두면, GNN 도입 시점에 재파싱 없이 그래프 입력을 구성 가능. 즉 JSON 스키마 확장 포인트를 초기 설계에 반영.
- **교체 지점 3 — 원가 예측 모델(W_COST)**: XGBoost는 유지하되, GNN이 생성한 구조적 임베딩(그래프 표현)을 XGBoost의 추가 Feature로 결합하는 하이브리드 확장이 가능하도록 §4의 Feature Store(FEAT_STORE) 인터페이스를 개방형으로 설계.
- **교체 기준**: intro.md 원칙대로 "도면·제품 구조 데이터가 충분히 축적된 이후" 전환하며, 모델 레지스트리(MODEL_REG)에서 Rule 버전과 GNN 버전을 병행 등록해 A/B 비교 후 트래픽을 단계적으로 전환(신뢰도 기반 반자동 승인 체계와 동일한 점진적 롤아웃 방식 적용).
- **비영향 컴포넌트**: 도면표준화, CAD객체추출(Parsing/Vision), 견적승인 UI, 생산실적피드백, 저장소 계층은 BOM 엔진 교체와 무관하게 동일 인터페이스를 유지하여 영향받지 않는다.
