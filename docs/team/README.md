# CAD Automation ML — PoC 팀 문서 인덱스

12개 역할(기획 3 / 디자인 3 / 개발 3 / QA 3 / 아키텍트 1 / 데이터분석가 2)이 각자 작성한 산출물의 인덱스, 정합성 점검 결과, 다음 액션을 정리한다.

기반 문서: [`../intro.md`](../intro.md), [`../problem.md`](../problem.md), [`../spec.md`](../spec.md)

## 1. 문서 목록 (역할별)

### 기획 (Planning)

| 역할 | 문서 | 핵심 내용 |
|---|---|---|
| 기획자1 — 요구사항 심화 | [plan-requirements.md](./plan-requirements.md) | PoC 대상 잔넬 3~5종 선정 기준, 기능요구사항 12개, 비기능요구사항 13개, 5개 화면별 신뢰도 구간 동작 요구사항, 11개 역할 권한 매트릭스 |
| 기획자2 — 리스크·이해관계자 | [plan-risk-stakeholder.md](./plan-risk-stakeholder.md) | problem.md 8개 리스크 × 5개 이해관계자 영향도 매트릭스, BOM 기준 불일치/Revision 혼선을 최고 영향 리스크로 식별, ADKAR 변경관리 계획, 6개월 로드맵 체크포인트 |
| 기획자3 — ROI·사업성 | [plan-roi.md](./plan-roi.md) | 절감항목 5종(리드타임/견적오차/객체인식자동화/BOM공정오류방지/납기예측재고Agent) 산출식 프레임워크, 투자비용 항목, 리스크 조정계수 로직, 실행 순서 및 데이터 체크리스트 (실제 숫자 미포함) |

### 디자인 (Design)

| 역할 | 문서 | 핵심 내용 |
|---|---|---|
| 디자이너1 — 업로드·검증 화면 | [design-upload-verify.md](./design-upload-verify.md) | [CAD 업로드] / [객체 검증] 화면 와이어프레임, 신뢰도 3단계(95%+/80~95%/80%미만) 색상·오버레이·버튼 활성화 차등 규칙 |
| 디자이너2 — BOM·견적 화면 | [design-bom-quote.md](./design-bom-quote.md) | [BOM 검토] / [견적] 화면 설계 (요약만 보고됨, 본문 상세 확인 필요) |
| 디자이너3 — 피드백·디자인시스템 | [design-feedback-system.md](./design-feedback-system.md) | [피드백] 화면 와이어프레임(5개 섹션), 5개 화면 공통 미니 디자인시스템(신뢰도 색상, 상태 배지, 테이블/경고 컴포넌트) |

### 개발 (Development)

| 역할 | 문서 | 핵심 내용 |
|---|---|---|
| 개발자1 — CAD Parsing | [dev-cad-parsing.md](./dev-cad-parsing.md) | 완료 보고만 확인됨 (본문 상세 확인 필요) |
| 개발자2 — BOM·견적 엔진 | [dev-bom-quote-engine.md](./dev-bom-quote-engine.md) | Rule Engine 스키마·우선순위/충돌 처리, XGBoost 다중모델+Feature Store+Model Registry+Fallback, SHAP 연동, 95%/80% 임계값 + 강제 하향 override 로직 |
| 개발자3 — Agent Integration | [dev-agent-integration.md](./dev-agent-integration.md) | 완료 보고만 확인됨 (본문 상세 확인 필요) |

### QA

| 역할 | 문서 | 핵심 내용 |
|---|---|---|
| QA1 — 객체인식 검증 | [qa-object-recognition.md](./qa-object-recognition.md) | 11개 라벨 클래스별 Recall/Precision/F1, 표준형/주문형 60:40 테스트 매트릭스, spec.md 성능검증표 기준 검증 |
| QA2 — BOM·견적 검증 | [qa-bom-quote.md](./qa-bom-quote.md) | 8축 회귀 테스트 매트릭스, 수작업 견적 병행 비교 5단계 절차, 파이프라인 7단계×원인유형 7종 오차 분류 |
| QA3 — Agent 검증 | [qa-agent.md](./qa-agent.md) | 완료 보고만 확인됨 (본문 상세 확인 필요) |

### 아키텍처

| 역할 | 문서 | 핵심 내용 |
|---|---|---|
| 아키텍트 — 전체 시스템 아키텍처 | [architecture.md](./architecture.md) | 완료 보고만 확인됨 (본문 상세 확인 필요) |

### 데이터 분석

| 역할 | 문서 | 핵심 내용 |
|---|---|---|
| 데이터분석가1 — 데이터 스키마 | [data-schema.md](./data-schema.md) | 8개 연결키 기반 13개 테이블 ERD, spec.md 11개 라벨 클래스 상세화, 라벨링 도구 요구사항, 품질검수 기준(Kappa≥0.75, IoU≥0.8 등), Revision 불변성 규칙 |
| 데이터분석가2 — 모델 설계 | [data-model-design.md](./data-model-design.md) | spec.md 4단계 매핑표 → 18개 Feature 분해, 시간 기준 3분할(70/15/15)+품목계층화+그룹분할 전략, Active Learning 루프, 재학습 트리거 7종 |

## 2. 정합성 점검

1차 취합(위) 이후, 15개 문서 전체를 실제로 원문 대조하는 2차 검증을 수행했고 그 결과 발견된 **PoC 착수 전 필수 수정 5건**을 모두 반영 완료했다.

| # | 유형 | 내용 | 처리 결과 |
|---|---|---|---|
| 1 | **신뢰도 상태값 네이밍 불일치** | 동일한 "95%/80% 반자동 승인 상태"를 문서마다 `AUTO/REVIEW/MANUAL`, `AUTO_CANDIDATE/PENDING_REVIEW/MANUAL_ESTIMATE`, `자동승인/담당자승인/수작업전환`, `HIGH/MEDIUM/LOW` 등 4가지 다른 값으로 정의 | **해결**: `confidence_tier`(HIGH/MEDIUM/LOW, 점수 구간)와 `approval_stage`(AUTO/REVIEW/MANUAL, 워크플로 상태)로 개념을 분리하고 dev-cad-parsing.md·dev-bom-quote-engine.md·data-schema.md·design-feedback-system.md 전체에 동일 필드명·값 적용. dev-agent-integration.md의 Agent 응답 신뢰도는 별개 개념임을 명시하고 `answer_confidence_tier`로 개명해 혼동 제거 |
| 2 | **디자인시스템 색상 hex 불일치** | design-upload-verify.md와 design-feedback-system.md가 "공통 신뢰도 컬러"를 각자 독립적으로 정의(hex 값 전부 미세하게 다름) | **해결**: design-feedback-system.md §2.1을 표준으로 지정하고 design-upload-verify.md의 색상 표를 동일 hex·라벨로 통일 |
| 3 | **긴급도 필드 필드명·자료형 불일치** | data-schema.md/dev-bom-quote-engine.md는 `urgency_level`(3단계 범주형)인데 data-model-design.md는 `urgency_flag`(이진)로 정의 — 최우선 정보 소실 위험 | **해결**: `urgency_level` ENUM('NORMAL','URGENT','TOP_PRIORITY')로 3개 문서 전체 통일(표시 라벨: 일반/긴급/최우선) |
| 4 | **라벨 품질 Kappa 임계값 불일치** | data-schema.md는 목표 κ≥0.75(0.6 미만 재작업), qa-object-recognition.md는 κ≥0.8로 서로 다른 통과 기준 제시 | **해결**: qa-object-recognition.md를 data-schema.md 기준(κ≥0.75, 0.6 미만 재작업)에 맞춰 통일 |
| 5 | **architecture.md Feature Store 컴포넌트 누락** | dev-bom-quote-engine.md가 train/serve skew 방지를 위해 참조하는 "Feature Store"가 architecture.md 저장소 계층 다이어그램·표에 컴포넌트로 정의되어 있지 않음 | **해결**: architecture.md 컴포넌트 다이어그램(FEAT_STORE 노드, W_FEAT→FEAT_STORE→W_COST/W_TRAIN 연결)과 §4 저장소 전략 표, §5 GNN 확장 지점 설명에 Feature Store를 명시적으로 추가 |

1차 취합 시점에 지적됐던 우선순위 낮은 5건(6~10)도 아래와 같이 모두 반영 완료했다 — **현재 15개 문서에 미해결 정합성 이슈는 없다.**

| # | 유형 | 내용 | 처리 결과 |
|---|---|---|---|
| 6 | **문서 내부 불일치(경미)** | design-upload-verify.md가 80% 미만 시 버튼 처리를 "비활성화"(CAD 업로드 화면)와 "미노출"(객체 검증 화면)로 다르게 서술 | **해결**: "이동/조회"(객체 검증 화면 진입)와 "승인/진행"(다음 단계 확정) 액션을 개념적으로 분리. "객체 검증으로 이동"은 신뢰도 구간과 무관하게 항상 활성(Active Learning 라벨 보정 경로 보존), "승인하고 다음"만 80% 미만에서 미노출되는 것으로 규칙을 통일하고 두 화면·상태전이 다이어그램에 반영 |
| 7 | **관점 차이(상충 아님)** | plan-requirements.md(11개 역할)와 plan-risk-stakeholder.md(5개 이해관계자)를 잇는 매핑표 부재 | **해결**: plan-risk-stakeholder.md §6에 "역할-이해관계자 매핑 및 리스크 책임 소재" 표 추가 — 11개 역할을 5개 이해관계자 그룹(+개발 그룹)에 매핑하고 역할별 1차 책임 리스크를 명시 |
| 8 | **후속 정량화 필요** | plan-roi.md의 "필요 데이터 체크리스트"(예: 리드타임)가 data-schema.md 실제 컬럼과 필드 단위로 매핑되지 않음 | **해결**: data-schema.md에 `Drawing.created_at`(리드타임 시작)·`Quotation.issued_at`(리드타임 종료) 컬럼을 추가하고, plan-roi.md 체크리스트를 "스키마 내(자동 집계 가능)" vs "스키마 외(ERP/HR 등 별도 연계 필요)"로 항목별 구분 |
| 9 | **버전/기준선 미표기** | intro.md/problem.md/spec.md에 버전·개정일 표기 없음 | **해결**: 세 문서 상단에 `문서 버전: v1.0 (2026-07-16)` 표기 추가 |
| 10 | **Feature 목록 불일치** | dev-bom-quote-engine.md `derived{}`(8개)와 data-model-design.md 18개 Feature 목록이 부분적으로만 겹침 | **해결**: data-model-design.md §2 Feature 표를 단일 레지스트리로 확정 — Rule Engine 전용 파생값 7개를 XGBoost 입력 Feature로도 등록하고, dev-bom-quote-engine.md에 "새 derived 필드 추가 시 data-model-design.md에도 등록" 규칙을 명시 |

## 3. 다음 단계 액션 아이템

1. **PoC 착수** — 신뢰도 상태값·디자인시스템·Feature 스키마·역할 매핑·버전 표기가 모두 통일되었으므로, plan-requirements.md의 PoC 대상 잔넬 3~5종을 기준으로 CAD 업로드→객체검증→BOM검토→견적→피드백 5개 화면의 End-to-End 프로토타입 구축 및 QA1/QA2 테스트 매트릭스 기반 1차 검증 라운드를 시작한다. (담당: 개발자1~3 + QA1~3)
2. **통일된 스키마 기준 재검증** — architecture.md의 FEAT_STORE 추가, confidence_tier/approval_stage 통일, Drawing.created_at/Quotation.issued_at 리드타임 필드가 실제 프로토타입 구현 시에도 깨지지 않는지 1차 PoC 코드 리뷰에서 재확인한다. (담당: 아키텍트)
3. **스키마 외 데이터 확보** — plan-roi.md §6에서 "스키마 외"로 분류된 항목(인건비 단가, 영업 실패 이력, 재고·물류 비용 등)을 ERP/HR 시스템에서 수집하는 작업을 0~1단계와 병행 착수한다. (담당: 기획자3 + 연계 개발자)
4. **문서 버전 관리 프로세스 도입** — intro.md/problem.md/spec.md가 갱신될 때마다 버전을 올리고, 12개 팀 문서 중 영향받는 문서를 재검토 대상으로 표시하는 절차를 팀 운영 규칙에 반영한다. (담당: 아키텍트)
