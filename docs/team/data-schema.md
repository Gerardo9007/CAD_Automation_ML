# 데이터 스키마 설계 (1단계: 도면·견적 데이터셋)

> 근거 문서: `intro.md`(파이프라인/추진원칙), `problem.md`(리스크·대응), `spec.md` 1단계(도면 라벨링 체계 11종, 데이터 연결 키)
> 작성 목적: spec.md 1단계 "도면·견적 데이터셋 구축"을 실제 데이터베이스/라벨링 파이프라인으로 구현하기 위한 정식 스키마 정의

---

## 1. 엔티티-관계 개요

```
Order(수주) ─┬─< Drawing(도면) ──< DrawingRevision(도면버전) ──< DrawingLabel(라벨 객체)
             │                         │
             │                         └──< ParsingResult(CAD Parsing JSON)
             │
             ├─< Item(품목) ──< BOM(기준/생성 BOM) ──< BOMLine(BOM 라인)
             │                         │
             │                         └──< Routing(공정 Routing) ──< RoutingStep(공정 스텝)
             │
             ├─< Quotation(견적) ──< QuotationLine(견적 라인 항목)
             │
             ├─< ProductionLot(생산LOT) ──< ProductionResult(생산실적)
             │
             └─< ShipmentLot(출하LOT)

LabelingTask(라벨링 작업) ──< DrawingLabel
LabelQAReview(라벨 품질 검수) ──< LabelingTask
```

데이터 연결 키(spec.md 1단계 원문): **수주번호 – 도면번호 – 도면버전 – 품목코드 – 견적번호 – BOM번호 – 생산LOT – 출하LOT**
→ 아래 모든 테이블은 이 8개 키 중 자신의 계층에 해당하는 키를 FK로 보유하여 폐쇄 루프(도면→견적→생산→피드백→재학습) 추적성을 100% 보장한다(intro.md 핵심 기대효과: "견적 근거 추적성 100%").

---

## 2. 테이블/엔티티 정의

### 2.1 Order (수주)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| order_no (PK) | VARCHAR(20) | 수주번호. 형식 `ORD-YYYY-######` |
| customer_code | VARCHAR(20) | 고객사 코드 |
| item_code (FK) | VARCHAR(30) | 품목코드 (Item 참조) |
| order_qty | INT | 주문 수량 |
| urgency_level | ENUM('NORMAL','URGENT','TOP_PRIORITY') | 긴급도 (표시 라벨: 일반/긴급/최우선; dev-bom-quote-engine.md feature_vector.urgency_level·data-model-design.md와 코드값 통일. 제조 Feature: 배치크기·단가·우선생산비용에 영향) |
| order_date | DATE | 수주일 |
| status | ENUM('접수','견적중','견적승인','생산중','출하완료') | |

### 2.2 Item (품목 마스터)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| item_code (PK) | VARCHAR(30) | 품목코드 (마스터코드 표준화 대상) |
| item_name | VARCHAR(100) | 품목명 |
| profile_type | ENUM('C_CHANNEL','U_CHANNEL','OMEGA', ...) | 단면 형상 |
| product_type | ENUM('표준형','주문형') | 표준 잔넬 3~5종 vs 주문형 구분 (problem.md 선정기준) |
| material_code | VARCHAR(20) | 재질코드 (예: STS304) |
| thickness_mm | DECIMAL(6,2) | 두께 |
| default_length_mm | DECIMAL(8,1) | 기본 길이 (주문형은 도면별로 override) |

### 2.3 Drawing (도면)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| drawing_no (PK) | VARCHAR(30) | 도면번호 |
| order_no (FK) | VARCHAR(20) | Order 참조 |
| item_code (FK) | VARCHAR(30) | Item 참조 |
| drawing_format | ENUM('DWG','DXF','PDF_VECTOR','PDF_SCAN') | 도면 유형 분류 (spec.md 0단계) |
| customer_code | VARCHAR(20) | 고객사 (Layer 매핑 규칙 결정에 사용) |
| current_revision | VARCHAR(10) | 최신 Revision 포인터 (예: R2) |
| file_path | VARCHAR(500) | 원본 파일 저장 경로/객체스토리지 키 |
| created_at | DATETIME | 도면 접수(업로드) 시각. plan-roi.md 2-1 "견적 리드타임" 산출식의 시작 시점(t0)으로 사용 |

### 2.4 DrawingRevision (도면 버전관리)
Revision 혼선은 problem.md에서 명시된 핵심 리스크("잘못된 견적·생산 가능")이므로 도면 자체와 분리된 독립 이력 테이블로 관리한다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| drawing_no (FK, PK1) | VARCHAR(30) | Drawing 참조 |
| revision_no (PK2) | VARCHAR(10) | 예: R0, R1, R2... (순차 증가, 결번 불가) |
| revision_reason | ENUM('최초등록','고객변경요청','내부오류수정','치수변경','재질변경','기타') | |
| changed_fields | JSON | 이전 버전 대비 변경 필드 목록 (예: `["thickness_mm","hole_pitch_mm"]`) |
| supersedes_revision | VARCHAR(10) NULL | 직전 유효 Revision (이력 체인) |
| approval_status | ENUM('임시','검토중','승인','반려') | 반자동 승인 체계 연동 |
| approved_by | VARCHAR(50) | 승인자 |
| approved_at | DATETIME NULL | |
| is_active | BOOLEAN | 현재 유효 버전 여부 (도면당 TRUE는 항상 1건) |
| effective_from | DATETIME | 이 Revision이 유효해진 시각 |
| superseded_at | DATETIME NULL | 이 Revision이 대체된 시각 (NULL이면 현재 유효) |

**Revision 무결성 규칙**
- 동일 drawing_no에서 `is_active=TRUE`인 행은 항상 정확히 1건이어야 함 (DB 트리거/애플리케이션 트랜잭션으로 강제).
- 견적/BOM/생산 관련 모든 하위 테이블은 `drawing_no` 단독이 아닌 `(drawing_no, revision_no)` 복합키로 참조하여, 과거 Revision 기준으로 발행된 견적이 이후 도면 변경에 의해 소급 오염되지 않도록 한다.
- 승인되지 않은(`approval_status != '승인'`) Revision은 견적 산출 엔진(spec.md 6단계) 입력으로 사용 금지.

### 2.5 ParsingResult (CAD Parsing 결과, spec.md 2단계 JSON 대응)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| parsing_id (PK) | BIGINT | |
| drawing_no, revision_no (FK) | VARCHAR | DrawingRevision 참조 |
| material | VARCHAR(20) | |
| thickness_mm | DECIMAL(6,2) | |
| product_length_mm | DECIMAL(8,1) | |
| round_holes | INT | |
| slot_holes | INT | |
| rect_holes | INT | |
| hole_pitch_mm | DECIMAL(8,2) | |
| profile_type | VARCHAR(30) | |
| unit_system | ENUM('mm','inch') | |
| coordinate_system | VARCHAR(30) | 제품 기준좌표 변환 결과 |
| raw_json | JSON | spec.md 2단계 원본 JSON 전체 보관 |
| parser_version | VARCHAR(20) | Parsing 엔진 버전 (재현성/재학습 추적) |
| confidence_score | DECIMAL(5,2) | Vision AI 결합 신뢰도 (반자동 승인 기준 95%/80% 적용) |
| created_at | DATETIME | |

### 2.6 LabelingTask (라벨링 작업 단위)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| task_id (PK) | BIGINT | |
| drawing_no, revision_no (FK) | VARCHAR | 대상 도면버전 |
| labeler_id | VARCHAR(50) | 1차 라벨러 |
| reviewer_id | VARCHAR(50) NULL | 검수자 (품질검수 단계) |
| task_status | ENUM('배정','라벨링중','1차완료','검수중','확정','반려') | |
| assigned_at / submitted_at / confirmed_at | DATETIME | |
| labeling_tool_version | VARCHAR(20) | 라벨링 도구 버전 (재현성) |

### 2.7 DrawingLabel (라벨 객체 — spec.md 11개 라벨 클래스)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| label_id (PK) | BIGINT | |
| task_id (FK) | BIGINT | LabelingTask 참조 |
| drawing_no, revision_no (FK) | VARCHAR | |
| label_class | ENUM(11종) | 아래 §3 라벨 클래스 정의 참조 |
| geometry_type | ENUM('bbox','polygon','polyline','point') | 클래스별 요구 형상 (§3) |
| geometry_coords | JSON | 정규화 좌표 (0~1) 배열. 원본 해상도 비의존적 저장 |
| attributes | JSON | 클래스별 부가속성 (예: ROUND_HOLE→diameter_mm, TEXT류→ocr_text) |
| confidence_source | ENUM('사람','YOLO','OCR','Parsing') | 라벨 생성 출처 |
| confidence_score | DECIMAL(5,2) NULL | 모델 생성 라벨의 신뢰도 |
| is_gold_standard | BOOLEAN | 라벨러간 일치도 측정용 골드셋 여부 |
| created_at | DATETIME | |

### 2.8 LabelQAReview (라벨 품질 검수 기록)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| review_id (PK) | BIGINT | |
| task_id (FK) | BIGINT | |
| review_type | ENUM('교차검수','골드셋비교','샘플감리') | §4 검수 절차 참조 |
| metric_name | ENUM('IoU','클래스일치율','속성정확도','Cohen_Kappa','Fleiss_Kappa') | |
| metric_value | DECIMAL(6,4) | |
| threshold | DECIMAL(6,4) | 통과 기준값 (§4) |
| pass_fail | BOOLEAN | |
| reviewed_by | VARCHAR(50) | |
| reviewed_at | DATETIME | |
| rework_required | BOOLEAN | |
| comment | TEXT | |

### 2.9 BOM / BOMLine (spec.md 5단계)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| bom_no (PK) | VARCHAR(30) | BOM번호 |
| drawing_no, revision_no (FK) | VARCHAR | |
| item_code (FK) | VARCHAR(30) | |
| bom_source | ENUM('기준BOM','Rule생성','GNN생성') | intro.md 추진원칙: Rule Engine 우선 |
| generation_rule_id | VARCHAR(30) NULL | 적용된 Rule Engine 규칙 ID (추적성) |
| status | ENUM('초안','검토중','승인','반려') | |
| created_at | DATETIME | |

| BOMLine 컬럼 | 타입 | 설명 |
|---|---|---|
| bom_line_id (PK) | BIGINT | |
| bom_no (FK) | VARCHAR(30) | |
| material_code | VARCHAR(20) | 자재코드 (마스터코드) |
| qty | DECIMAL(10,3) | 소요량 |
| unit | VARCHAR(10) | |
| unit_cost | DECIMAL(14,2) | |
| source_feature | VARCHAR(50) | 어떤 제조Feature에서 산출됐는지 (예: hole_count→타공공수) |

### 2.10 Routing / RoutingStep
| Routing 컬럼 | 타입 | 설명 |
|---|---|---|
| routing_no (PK) | VARCHAR(30) | |
| bom_no (FK) | VARCHAR(30) | |
| profile_type | VARCHAR(30) | 예: C형 롤포밍 Routing |

| RoutingStep 컬럼 | 타입 | 설명 |
|---|---|---|
| step_id (PK) | BIGINT | |
| routing_no (FK) | VARCHAR(30) | |
| step_seq | INT | 공정 순서 |
| process_code | VARCHAR(20) | 공정코드 (마스터코드: 타공/롤포밍/용접/절단/검사/포장) |
| equipment_code | VARCHAR(20) | 설비코드 |
| standard_time_min | DECIMAL(8,2) | 기준 작업시간 |
| inspection_item | VARCHAR(100) NULL | 검사 항목 |

### 2.11 Quotation / QuotationLine (spec.md 6단계)
| Quotation 컬럼 | 타입 | 설명 |
|---|---|---|
| quotation_no (PK) | VARCHAR(30) | 견적번호 |
| order_no (FK) | VARCHAR(20) | |
| drawing_no, revision_no (FK) | VARCHAR | |
| bom_no (FK) | VARCHAR(30) | |
| method | ENUM('규칙기반','XGBoost','혼합') | |
| confidence_score | DECIMAL(5,2) | 반자동 승인 임계치(95%/80%) 적용 기준 |
| confidence_tier | ENUM('HIGH','MEDIUM','LOW') | confidence_score 구간(95%+/80~95%/80%미만). design-feedback-system.md §2.1 배지 등급과 동일 값 |
| approval_stage | ENUM('AUTO','REVIEW','MANUAL') | 반자동 승인 워크플로 상태. dev-cad-parsing.md §5.3, dev-bom-quote-engine.md §6.2와 필드명·값 통일(표시 라벨: 자동승인/확인필요/수작업전환) |
| total_amount | DECIMAL(14,2) | |
| shap_explanation | JSON | 영향요인 설명 (재질/두께/길이/홀수량 등) |
| expected_lead_time_days | DECIMAL(6,1) | |
| approved_by | VARCHAR(50) NULL | |
| status | ENUM('산출','검토중','승인','반려','수작업전환') | |
| created_at | DATETIME | 견적 최초 산출(자동/Rule·XGBoost 계산 완료) 시각 |
| issued_at | DATETIME NULL | 견적 최종 발행(담당자 승인 완료 또는 AUTO 자동확정) 시각. plan-roi.md 2-1 "견적 리드타임" 산출식의 종료 시점(t1)으로 사용 — 리드타임 = issued_at − Drawing.created_at |

| QuotationLine 컬럼 | 타입 | 설명 |
|---|---|---|
| line_id (PK) | BIGINT | |
| quotation_no (FK) | VARCHAR(30) | |
| cost_category | ENUM('자재비','타공비','성형비','용접비','절단비','검사비','포장물류비','간접비','마진') | 견적 원가구조표(spec.md 0단계) 매핑 |
| amount | DECIMAL(14,2) | |

### 2.12 ProductionLot / ProductionResult (생산실적 피드백)
| ProductionLot 컬럼 | 타입 | 설명 |
|---|---|---|
| lot_no (PK) | VARCHAR(30) | 생산LOT |
| bom_no (FK) | VARCHAR(30) | |
| quotation_no (FK) | VARCHAR(30) | |
| routing_no (FK) | VARCHAR(30) | |
| planned_qty | INT | |
| start_at / end_at | DATETIME | |

| ProductionResult 컬럼 | 타입 | 설명 |
|---|---|---|
| result_id (PK) | BIGINT | |
| lot_no (FK) | VARCHAR(30) | |
| actual_material_used | DECIMAL(10,3) | 실제 원자재 투입량 |
| actual_process_time_min | DECIMAL(8,2) | 실제 가공시간 |
| defect_qty | INT | 불량 수량 |
| rework_cost | DECIMAL(14,2) | 재작업 비용 |
| actual_cost_total | DECIMAL(14,2) | 실제 제조원가 |
| cost_variance_pct | DECIMAL(6,2) | (실제-견적)/견적, 견적 오차 검증(±5% 기준) |
| time_variance_pct | DECIMAL(6,2) | |
| feedback_used_for_retrain | BOOLEAN | 모델 재학습 데이터셋 편입 여부 |

### 2.13 ShipmentLot (출하LOT)
| 컬럼 | 타입 | 설명 |
|---|---|---|
| shipment_lot_no (PK) | VARCHAR(30) | 출하LOT |
| lot_no (FK) | VARCHAR(30) | ProductionLot 참조 |
| order_no (FK) | VARCHAR(20) | |
| qc_status | ENUM('검사대기','검사완료','합격','불합격') | |
| shipped_at | DATETIME NULL | |
| delay_risk_flag | BOOLEAN | AI Agent 납기위험 분석 결과 반영 |

---

## 3. 라벨 클래스 정의 (spec.md 1단계 11종 상세화)

| 라벨 | 형상 타입 | 필수 attributes(JSON) | 신뢰도 등급 산정 시 활용처 |
|---|---|---|---|
| PRODUCT_OUTLINE | polygon | `{profile_type}` | 제품 외곽 인식률(4단계 원자재 소요량) |
| ROUND_HOLE | bbox+중심점 | `{diameter_mm}` | 타공 공수(홀·슬롯 Recall 95% 기준) |
| SLOT_HOLE | bbox+장축/단축 | `{length_mm, width_mm, angle_deg}` | 슬롯 타공 공수 |
| RECT_HOLE | bbox | `{width_mm, height_mm}` | 사각 타공 공수 |
| CUT_LINE | polyline | `{length_mm}` | 절단 공정·절단시간 |
| WELD_MARK | polyline/point | `{weld_length_mm, weld_type}` | 고주파 용접 공정 유무·용접시간 |
| DIMENSION | bbox+point | `{value_mm, dimension_type}` | 치수 충돌 검증 |
| MATERIAL_TEXT | bbox | `{ocr_text, material_code}` | 자재 매핑(OCR 정확도 95% 기준) |
| THICKNESS_TEXT | bbox | `{ocr_text, thickness_mm}` | 두께 매핑 |
| TOLERANCE_TEXT | bbox | `{ocr_text, tolerance_class}` | 검사시간·불량위험 산정 |
| NOTE | bbox | `{ocr_text, instruction_type}` | 가공지시 반영 여부 |

라벨 클래스별로 `attributes` 필수 필드를 강제하는 이유: BOM 생성 규칙(spec.md 5단계)이 홀 개수·간격·재질·두께 등 속성값에 직접 의존하므로, 위치 정보만으로는 다음 단계 자동화가 불가능하다.

---

## 4. 라벨링 도구 요구사항

1. **기능 요구사항**
   - DWG/DXF 원본 레이어 위에 라벨을 오버레이하여 CAD Parsing 결과와 수작업 라벨을 동시 비교(spec.md "객체 검증" 화면과 동일 UX 재사용).
   - 11개 라벨 클래스별 형상 도구 지원: bbox, polygon, polyline, point.
   - 정규화 좌표(0~1) 저장으로 원본 해상도/스케일 독립성 보장.
   - Parsing 결과(§2.5)를 초기 라벨 후보로 자동 프리필(pre-fill)하여 라벨러는 수정만 수행 — 라벨링 속도 향상 및 Parsing 정확도 간접 검증.
   - 라벨 단위 Confidence·출처(사람/YOLO/OCR/Parsing) 기록 필수.
   - 골드셋(is_gold_standard=TRUE) 문항을 라벨러 모르게 주기적으로 혼입 삽입하는 기능(라벨러간 일치도 측정용).
   - Active Learning 연동: 모델 확신도가 낮은 객체를 우선 라벨링 큐에 노출(problem.md "라벨 데이터 부족" 리스크 대응).
   - Revision 변경 시 이전 라벨 자동 상속 + 변경분(diff)만 재라벨링하는 기능(전체 재작업 방지).
   - 작업 이력(누가/언제/툴버전) 자동 로깅 → LabelingTask/DrawingLabel 스키마와 1:1 매핑.

2. **비기능 요구사항**
   - 웹 기반, 사내 인증 연동(고객 도면 보안 등급 관리).
   - Export: COCO/YOLO 포맷 + 내부 JSON 스키마(§2.7) 동시 지원.
   - 감사 로그(누가 라벨을 수정했는지) 보존 — 견적 근거 추적성 100% 목표(intro.md) 지원.

---

## 5. 라벨 품질 검수 기준

### 5.1 검수 절차 (2단계 게이트)
1. **1차: 라벨러간 일치도(Inter-Annotator Agreement) 측정**
   - 전체 도면의 10% 이상을 2인 이상 라벨러가 독립적으로 라벨링(중복 라벨링).
   - 클래스 판별(범주형) 일치도: Cohen's Kappa(2인) 또는 Fleiss' Kappa(3인 이상), **목표 κ ≥ 0.75**(양호), **κ < 0.6이면 라벨링 기준서 재정비 후 재작업**.
   - 위치/형상 일치도: bbox·polygon 계열은 **IoU ≥ 0.8**을 동일 객체 판정 기준으로 사용.
   - 속성값(attributes) 일치도: 수치형(diameter_mm 등)은 **오차 ±5% 이내**를 일치로 간주(spec.md 성능검증 기준의 "수량 오차 5% 이내"와 정합).

2. **2차: 골드셋 비교(정답셋 대조)**
   - 사전에 품질담당자·데이터분석가가 확정한 골드셋 도면(전체의 5% 내외)을 라벨러에게 무작위 혼입.
   - 라벨러별 골드셋 대비 클래스 일치율 **≥ 90%**를 통과 기준으로 하며, 미달 라벨러는 재교육 후 전체 작업 표본 재검수.

3. **3차: 샘플 감리(품질 담당자 최종 확인)**
   - 확정(task_status='확정') 이전 전수 대비 최소 10% 샘플을 품질 담당자가 재검토.
   - 핵심 객체(ROUND_HOLE, SLOT_HOLE, PRODUCT_OUTLINE) 누락률 **0%** 요구(spec.md 성능검증 기준 "핵심 공정 누락률 0%"와 동일 원칙 적용).

### 5.2 통과 기준 요약표

| 검수 항목 | 지표 | 통과 기준 |
|---|---|---|
| 클래스 판별 일치도 | Cohen's/Fleiss' Kappa | ≥ 0.75 (0.6 미만 시 재작업) |
| 형상 위치 일치도 | IoU | ≥ 0.8 |
| 속성값 일치도 | 오차율 | ±5% 이내 |
| 골드셋 대비 정확도 | 클래스 일치율 | ≥ 90% |
| 핵심 객체 누락률 | Recall | 0% (PRODUCT_OUTLINE/ROUND_HOLE/SLOT_HOLE) |
| 전체 라벨 Recall | Recall | ≥ 90% (spec.md CAD 객체 인식 기준과 동일) |
| 홀·슬롯 Recall | Recall | ≥ 95% (spec.md 기준 동일) |
| OCR 텍스트류 필드 정확도 | Accuracy | ≥ 95% (spec.md 기준 동일) |

> 위 기준은 spec.md "3. 성능 검증 실행방안"의 CAD 객체 인식 통과 기준과 동일 수치를 라벨 품질 단계에서부터 선행 적용하여, 원천 라벨 품질이 모델 성능 상한을 제한하지 않도록 한다.

### 5.3 불합격 처리
- `LabelQAReview.pass_fail = FALSE` → `LabelingTask.task_status = '반려'`로 전환, 원 라벨러에게 반려 사유(comment) 포함 재배정.
- 동일 라벨러 반려율이 이동 3개월 평균 20% 초과 시 라벨링 기준서 교육 재실시 및 골드셋 문항 비중 상향.

---

## 6. 버전관리(Revision) 스키마 세부 규칙

1. **Revision 발번 규칙**: `drawing_no` 내에서 R0(최초)부터 정수 증가(R0, R1, R2...). 결번·재사용 금지.
2. **불변성(Immutability)**: 한 번 생성된 `(drawing_no, revision_no)` 조합의 라벨·Parsing 결과·BOM·견적은 수정이 아닌 **새 Revision 생성**으로만 변경 가능 — problem.md의 "Revision 혼선 → 잘못된 견적·생산" 리스크를 구조적으로 차단.
3. **단일 유효본 원칙**: `is_active=TRUE`는 도면당 항상 1건. 신규 Revision 승인 시 이전 Revision은 트랜잭션 내에서 `is_active=FALSE`, `superseded_at`을 동시 기록.
4. **연쇄 참조 무결성**: BOM/Routing/Quotation/ProductionLot은 모두 `revision_no`를 FK로 포함하므로, 도면이 R3으로 개정되어도 R1 기준으로 이미 발행된 견적·생산 이력은 그대로 조회 가능(과거 이력 보존 및 감사 대응).
5. **승인 워크플로 연동**: `approval_status`가 '승인'이 아닌 Revision은 견적·BOM 자동 생성 파이프라인의 입력에서 제외되며, 반자동 승인 표(95%/80%/80% 미만)의 담당자 확인 절차와 동일한 승인자 권한 체계를 공유한다.
6. **변경분 추적**: `changed_fields`(JSON)에 이전 대비 실제 변경 필드만 기록해, 라벨링 도구가 "도면 전체 재라벨링" 대신 "변경 영역만 재검토"하도록 유도 — 라벨링 리소스 절감.
7. **재학습 데이터셋 태깅**: 모델 재학습용 데이터셋 추출 시 `revision_no`를 항상 포함해, 동일 도면의 여러 버전이 시계열적으로 섞여 라벨 노이즈를 유발하지 않도록 한다.

---

## 7. 스키마와 성능검증 기준의 연결 요약

| spec.md 성능검증 항목 | 본 스키마에서의 근거/저장 위치 |
|---|---|
| CAD 객체 인식 Recall 90%/95% | DrawingLabel.confidence_source + LabelQAReview |
| BOM 항목 일치율 90%, 핵심공정 누락률 0% | BOM.bom_source, LabelQAReview 핵심객체 누락률 |
| 견적 MAPE 5% 이내 | ProductionResult.cost_variance_pct |
| 납기 예측 정확도 85%, 지연Recall 90% | ShipmentLot.delay_risk_flag, ProductionLot.end_at vs 계획 |
| 견적 근거 추적성 100% | 8개 연결키 전 테이블 FK 체인 + Quotation.shap_explanation |
