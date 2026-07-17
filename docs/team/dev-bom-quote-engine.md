# 개발 구현계획 — Feature Engine / BOM·Routing 자동생성 / 견적 산출 엔진

> 참조: `docs/intro.md`(파이프라인·원칙), `docs/problem.md`(리스크·대응), `docs/spec.md` 4~6단계(제조 Feature Engine, BOM·공정 Routing 자동생성, 견적 산출 엔진)
> 범위: spec.md 4단계(제조 Feature Engine) → 5단계(BOM·Routing 자동생성) → 6단계(견적 산출) 의 시스템 구현 설계. Rule Engine을 1차 산정자로 두고 XGBoost/SHAP을 보조 예측·설명 계층으로 결합하며, 신뢰도 기반 반자동 승인 로직으로 두 결과를 최종 중재한다.

## 0. 전체 데이터 흐름

```
[3단계 산출물]
 CAD Parsing JSON + Vision/OCR 보완결과 (신뢰도 포함)
        │
        ▼
[4단계] Feature Engine  ── 제조 Feature 벡터 생성 (Rule 기반 파생계산)
        │
        ▼
[5단계] Rule Engine (BOM/Routing)  ── 규칙 테이블 매칭 → BOM/Routing 후보
        │
        ▼
[6단계] 견적 산출 엔진
   ├─ 표준원가 산식 (Rule 기반, 항상 계산)
   ├─ XGBoost 예측모델 (보정/검증용, 실적 데이터 축적 후 가중치 상승)
   └─ SHAP 설명 계층 (예측 근거 시각화)
        │
        ▼
   신뢰도 산정 → 반자동 승인 임계값 로직 → 승인 화면 / 자동확정 / 수작업 전환
```

원칙(intro.md 3항 반영): Rule Engine이 항상 1차 산정을 수행하고, XGBoost는 Rule 결과와의 편차를 검증·보정하는 역할로 시작한다. 두 값이 충돌하면 §4의 우선순위 규칙을 따른다.

---

## 1. Feature Engine (spec.md 4단계)

### 1.1 입력/출력 계약

- 입력: CAD Parsing JSON(2단계) + Vision/OCR 보완결과(3단계), 필드별 `confidence` 포함
- 출력: `feature_vector` (BOM/Routing 규칙 엔진과 XGBoost 모델이 공용으로 사용하는 단일 스키마)

```json
{
  "drawing_id": "CH-2026-001",
  "revision": "R2",
  "material_code": "STS304",
  "thickness_mm": 1.6,
  "profile_type": "C_CHANNEL",
  "product_length_mm": 2400,
  "round_hole_count": 12,
  "slot_hole_count": 6,
  "hole_pitch_mm": 120,
  "weld_length_mm": 0,
  "tolerance_grade": "IT12",
  "order_qty": 500,
  "urgency_level": "NORMAL",

  "derived": {
    "raw_material_qty_kg": 0,
    "theoretical_weight_kg": 0,
    "cut_time_sec": 0,
    "punch_count_total": 18,
    "forming_pass_count": 0,
    "weld_time_sec": 0,
    "inspection_time_sec": 0,
    "batch_size": 0
  },
  "field_confidence": {
    "material_code": 0.98,
    "thickness_mm": 0.95,
    "round_hole_count": 0.90,
    "slot_hole_count": 0.88
  },
  "overall_confidence": 0.0
}
```

- `urgency_level` 허용값: `"NORMAL"` | `"URGENT"` | `"TOP_PRIORITY"` — data-schema.md Order.urgency_level ENUM과 코드값을 통일한다(표시 라벨: 일반/긴급/최우선).
- **Feature 레지스트리 통합**: `derived.*` 7개 필드(raw_material_qty_kg, theoretical_weight_kg, cut_time_sec, punch_count_total, forming_pass_count, weld_time_sec, inspection_time_sec, batch_size)는 data-model-design.md §2 Feature 표에 XGBoost 입력 Feature로도 동일하게 등록되어 있다. Rule Engine이 계산한 값을 Feature Store(architecture.md FEAT_STORE)에 적재해 XGBoost가 재계산 없이 그대로 읽어 쓴다(train/serve skew 방지). 새 `derived` 필드를 추가할 때는 data-model-design.md §2 표에도 동일하게 등록해야 한다.
- `derived.*` 계산은 결정론적 함수(길이·두께·재질 밀도표 기반 이론중량 산식 등)로 구현하며, 모든 계산식은 버전 관리되는 `feature_formula_registry`(코드 or 설정 테이블)에 등록해 추적성을 확보한다(핵심 기대효과: 견적 근거 추적성 100%).
- `overall_confidence`는 `field_confidence`의 필드별 가중평균(홀/슬롯/재질/두께에 높은 가중치)으로 산출하고, 이 값이 §5 승인 임계값 로직의 입력이 된다.

### 1.2 구현 구조

- `feature_engine/` 모듈: 순수 함수 계층(입력 불변, 부작용 없음) + 계산식 레지스트리
- 각 파생 Feature는 `(입력 필드 목록, 계산 버전, 참조 산식 문서 링크)`를 메타데이터로 가짐 → BOM 실패/견적 오차 발생 시 어떤 계산식 버전이 사용됐는지 역추적 가능

---

## 2. Rule Engine 설계 (BOM/Routing, spec.md 5단계)

### 2.1 규칙 테이블 스키마

Rule Engine은 관계형 테이블(DB) 또는 버전관리되는 구조화 파일(YAML/CSV)로 정의하며, 운영 중 무중단으로 규칙 추가·수정이 가능해야 한다.

**`rule_definition` (규칙 마스터)**

| 컬럼 | 타입 | 설명 |
|---|---|---|
| rule_id | string (PK) | 규칙 고유 ID, 예: `RULE-BOM-0012` |
| rule_group | enum | `MATERIAL_SELECT` / `PROCESS_ADD` / `ROUTING_SELECT` / `QTY_CALC` |
| product_family | string | 적용 제품군 (잔넬 표준형/주문형 등) |
| priority | int | 낮을수록 먼저 평가 (충돌 시 우선 적용, §2.3) |
| condition_expr | string(DSL) | 조건식, 예: `material_code == 'STS304' AND thickness_mm == 1.6` |
| action_type | enum | `SELECT_MATERIAL` / `ADD_PROCESS` / `SET_ROUTING` / `SET_QTY_FORMULA` |
| action_payload | JSON | 실행 결과 (품목코드, 공정코드, 수량산식 등) |
| effective_from / effective_to | date | 유효기간 (Revision·단가 변경 대응) |
| status | enum | `ACTIVE` / `DRAFT` / `DEPRECATED` |
| owner | string | 규칙 담당자(생산/자재/품질 등, spec.md 조직표 매핑) |
| source_ref | string | 근거 문서(기준 BOM·Routing 문서 ID) — 추적성 확보용 |

**`rule_condition_field` (조건식에서 참조 가능한 Feature 화이트리스트)**
Feature Engine 출력 스키마의 필드만 허용해 오타·미정의 필드 참조를 차단한다.

**`rule_execution_log` (실행 이력, 감사·재학습 데이터용)**

| 컬럼 | 설명 |
|---|---|
| execution_id | 실행 단위 ID |
| drawing_id / revision | 대상 도면 |
| matched_rule_ids | 매칭된 규칙 ID 리스트(우선순위 순) |
| applied_rule_id | 최종 적용 규칙 |
| conflict_detected | bool |
| conflict_resolution | 어떤 원칙으로 해소했는지 (§2.3 참조) |
| result_payload | 생성된 BOM/Routing 항목 |
| created_at | 실행시각 |

### 2.2 조건식(DSL) 처리

- 조건식은 화이트리스트 필드 + 비교/논리 연산자만 허용하는 제한적 DSL로 파싱(임의 코드실행 금지, 보안/안정성 확보).
- 파서는 AST로 변환 후 Feature Engine 출력 dict에 대해 평가하는 순수 함수(`evaluate(condition_ast, feature_vector) -> bool`).
- spec.md 5단계 표의 각 행("재질=STS304, 두께=1.6mm → STS304 1.6T 코일 품목 선택" 등)은 각각 하나의 `rule_definition` row로 1:1 매핑되도록 초기 규칙셋을 이관한다.

### 2.3 규칙 우선순위 및 충돌 처리

1. **그룹 내 배타 규칙**(예: `MATERIAL_SELECT`, `ROUTING_SELECT`)은 조건 매칭 시 반드시 1개만 채택되어야 함 → 매칭 규칙이 2개 이상이면 `priority` 오름차순으로 최상위 규칙 채택, 나머지는 `rule_execution_log`에 미채택 사유와 함께 기록.
2. **그룹 간 누적 규칙**(`ADD_PROCESS`, `QTY_CALC`)은 조건이 맞는 모든 규칙을 누적 적용(예: 타공 규칙 + 용접 규칙 + 절단 규칙 동시 반영).
3. **동일 priority 충돌**: 배포 단계에서 사전 차단(정합성 검사 CI에서 동일 priority + 조건 중첩 발생 시 배포 거부) — 런타임 충돌이 발생하면 `effective_from`이 더 최근인 규칙을 우선하고 즉시 알림(운영 결함으로 간주, 규칙 담당자에게 에스컬레이션).
4. **매칭 규칙 0건(커버리지 공백)**: 자동 생성 중단, `수작업 BOM 전환` 플래그 설정 후 §5 임계값 로직에서 `overall_confidence = 0`으로 처리해 반드시 담당자 처리로 라우팅. (spec.md 리스크표의 "BOM 기준 불일치" 대응)
5. **핵심 공정 누락 방지**: `ROUTING_SELECT` 결과에 필수 공정(절단·검사)이 없으면 하드 검증 룰(코드 레벨)로 차단 — 성능검증 기준의 "핵심 공정 누락률 0%"를 시스템 차원에서 강제.

### 2.4 규칙 관리 프로세스

- 규칙 변경은 Git(또는 DB 변경이력) 기반 PR 형태로 관리, 생산·자재·품질 담당자 승인 후 `ACTIVE` 전환(조직표의 역할 분담 반영).
- 신규 규칙 배포 전 과거 도면 샘플(회귀 테스트셋)에 대해 자동 재실행 → 기존 BOM 결과와 diff 리포트 생성 후 담당자 확인.

---

## 3. XGBoost 모델 서빙 구조 (spec.md 6단계)

### 3.1 모델 역할 정의

- Rule 기반 표준원가 산식이 항상 1차 값을 산출(`estimate_rule`).
- XGBoost는 실적 데이터(생산실적 피드백)를 학습해 `estimate_ml`을 산출 — 초기에는 Rule 값과의 편차 검증·이상탐지 용도로 사용하고, 학습 데이터(spec.md 1단계 기준 실제 생산원가 100건 이상)가 축적됨에 따라 보정 가중치를 점진 확대.

### 3.2 서빙 아키텍처

```
Feature Store (Feature Engine 출력 + BOM/Routing 산출 결과 결합)
        │
        ▼
Model Registry (버전별 XGBoost 모델 + 학습 데이터 스냅샷 메타)
        │
        ▼
Inference Service (REST/gRPC, 동기 호출)
   - 입력: feature_vector + BOM/Routing summary
   - 출력: estimate_ml, per-component 예측(자재비/타공비/성형비/용접비/절단비/검사비), 예측 신뢰구간
        │
        ▼
견적 통합 계층 (Rule vs ML 비교 → §4 최종 견적 결정)
```

- 모델은 원가 항목별로 분리 학습(자재비/타공비/성형비/용접비/절단비/검사비/납기예측 등 다중 모델) — 단일 모델보다 항목별 오차 원인 추적과 SHAP 해석이 쉬움.
- Feature Store는 Feature Engine 출력 스키마를 그대로 사용해 학습/서빙 간 스키마 불일치(train-serve skew)를 방지.
- 재학습 파이프라인: 생산실적 피드백(예상원가·실제원가, 예상시간·실제시간 비교, spec.md 화면 정의 참조) → 라벨링된 학습셋 자동 적재 → 정기 재학습(배치, 예: 주 1회) → 검증셋 MAPE 확인 후 Model Registry에 신규 버전 등록 → 카나리 비교(신규 vs 기존 모델 동일 입력 결과 비교) 통과 시 승격.
- 모델 버전은 `rule_execution_log`와 동일하게 `estimate_execution_log`에 기록(사용 모델 버전, 입력 feature 해시, 출력값) → 견적 근거 추적성 100% 요건 충족.

### 3.3 Fallback 및 안정성

- Inference Service 장애/타임아웃 시 Rule 기반 값만으로 견적 진행(자동 Fallback), 화면에 "ML 예측 미반영" 명시.
- 입력 Feature가 학습 데이터 분포 밖(예: 신규 재질코드, 극단적 치수)인 경우 모델 출력 대신 `out_of_distribution=true` 플래그 반환 → 신뢰도 강제 하향 조정(§5).

---

## 4. Rule 값과 ML 예측값의 통합/충돌 처리

| 상황 | 처리 |
|---|---|
| Rule과 ML 편차 5% 이내 | 두 값의 가중평균(초기 가중치 Rule 0.7 : ML 0.3, 데이터 축적에 따라 조정) |
| Rule과 ML 편차 5~15% | ML값을 참고정보로만 표시, 최종 견적은 Rule값 채택 + 담당자 검토 플래그 |
| Rule과 ML 편차 15% 초과 | 이상편차로 간주, 자동 확정 금지 → 무조건 담당자 확인(반자동 임계값과 무관하게 강제 하향) |
| ML `out_of_distribution` | ML값 미사용, Rule값만 사용 + 신뢰도 하향 |

가중치·임계값은 하드코딩하지 않고 `estimate_policy_config`(설정 테이블)로 관리해 실적 축적에 따라 운영 중 조정 가능하게 한다.

---

## 5. SHAP 연동 방식

- 원가 항목별 XGBoost 모델마다 SHAP TreeExplainer를 연결, Inference Service 응답에 `shap_values`(feature별 기여도)를 함께 반환.
- 표시 대상 Feature는 spec.md 6단계에 명시된 재질, 두께, 제품 길이, 홀 수량 등 핵심 항목으로 우선 필터링(전체 Feature 노출 시 담당자 판단 저해 방지) — 상위 기여 Feature 5~7개만 UI에 표시.
- SHAP 계산 비용 이슈 대응: 실시간 요청 시 TreeExplainer(트리 기반 모델 특성상 정확·고속 계산 가능)를 사용하고, 배치 재학습 시점에 전체 검증셋에 대한 SHAP summary를 사전 계산해 캐싱(대시보드/리포트용).
- SHAP 결과는 `estimate_execution_log`에 함께 저장 — 이후 실제원가와 비교 검증 시 "어떤 Feature가 오차를 유발했는지" 분석 가능(생산실적 피드백 단계와 연결, spec.md 화면 정의의 "피드백" 화면).
- UI 표기 형식: Feature명, 기여 방향(+/-），기여 금액(원) 형태로 자연어 근거와 함께 노출 — problem.md의 "AI Agent 신뢰 원칙"(근거·기준시각·신뢰도 표시)을 견적 화면에도 동일하게 적용.

---

## 6. 반자동 승인 신뢰도 임계값 처리 로직

### 6.1 신뢰도 산정 구성요소

`overall_confidence`는 다음 요소의 가중합으로 산정(가중치는 §4와 동일하게 설정 테이블로 관리):

1. CAD/Vision 인식 신뢰도(3단계 산출, Feature별 `field_confidence` 가중평균)
2. Rule Engine 매칭 신뢰도(완전 매칭=1.0, 부분 매칭/보수적 fallback 규칙 적용=0.7, 매칭 실패=0)
3. Rule-ML 편차 기반 페널티(§4 표의 편차 구간에 따라 감산)
4. 이상탐지 플래그(신규 재질/치수 이상치, 필수 공정 누락 등) 발생 시 강제 상한 캡(예: 80% 이하로 캡)

### 6.2 임계값 처리 (intro.md 표와 일치)

```
if overall_confidence >= 0.95:
    confidence_tier = "HIGH"
    approval_stage = "AUTO"       # 자동 견적 후보로 제시 (최종 발행 전 발행 시점 로그만 남김)
elif overall_confidence >= 0.80:
    confidence_tier = "MEDIUM"
    approval_stage = "REVIEW"     # 담당자 확인 후 승인 화면으로 라우팅
else:
    confidence_tier = "LOW"
    approval_stage = "MANUAL"     # 수작업 견적 전환, 학습데이터로 축적(라벨링 큐 등록)
```

> 필드명·값 표기 통일: `approval_stage`(AUTO/REVIEW/MANUAL)는 dev-cad-parsing.md §5.3의 동일 필드와 값을 그대로 사용하고, `confidence_tier`(HIGH/MEDIUM/LOW)는 design-feedback-system.md §2.1 배지 등급과 1:1 대응한다. `confidence_tier`는 점수 구간(등급), `approval_stage`는 그 결과로 라우팅되는 워크플로 상태로 개념을 분리하되 값은 두 문서 전반에서 동일하게 유지한다.

- 강제 하향 조건(§2.3의 매칭 규칙 0건, §3.3의 OOD, §4의 편차 15% 초과, 필수 공정 누락)은 계산된 confidence 값과 무관하게 즉시 `approval_stage = "MANUAL"` 또는 `"REVIEW"`로 강제 전환하는 override 규칙으로 별도 구현(단순 가중합만으로는 위험 케이스를 놓칠 수 있음).
- 모든 상태 전환과 그 근거(어떤 override가 적용됐는지)는 `estimate_execution_log`에 기록 — 승인 화면에 "왜 이 신뢰도가 나왔는지" 표시(problem.md AI Agent 신뢰 원칙과 일관).
- `approval_stage = "MANUAL"`로 전환된 건은 자동으로 학습데이터 축적 큐에 적재하고, 담당자가 입력한 최종 견적을 정답 라벨로 매핑해 다음 재학습 배치에 반영(폐쇄 루프 구조, intro.md 전체 파이프라인과 정합).
- 임계값(95%/80%) 자체도 `estimate_policy_config`에 있는 설정값으로 관리해, PoC 검증 결과에 따라 운영자가 코드 변경 없이 조정 가능하게 한다.

### 6.3 승인 화면 연계

- `approval_stage`가 `REVIEW` 또는 `MANUAL`인 건은 spec.md "현장 적용 화면"의 견적 화면(자재비·공정비·간접비·마진·예상납기·SHAP 영향요인·유사견적 비교)에 그대로 라우팅.
- 담당자 승인/수정 이력은 재학습 데이터셋의 정답 라벨 갱신 근거로 사용 — Rule Engine 규칙 개선(§2.4) 및 XGBoost 재학습(§3.2) 양쪽에 피드백.

---

## 7. 성능검증 기준과의 연결

- BOM 생성 "핵심 공정 누락률 0%"→ §2.3의 하드 검증 룰로 강제.
- BOM "수량 오차 5% 이내" → §1.1 `derived` 계산식 단위테스트 + 회귀 테스트셋(§2.4)으로 검증.
- 견적 "평균 MAPE 5% 이내, 10% 초과 오차 건 비율 5% 이하" → §3.2 재학습 시 검증셋 MAPE로 승격 게이트, §4 편차 임계값과 연동.
- "견적 근거 추적성 100%" → `rule_execution_log` + `estimate_execution_log` + SHAP 저장으로 모든 견적 건에 대해 역추적 가능하도록 설계.

---

## 8. 구현 우선순위 제안 (spec.md 로드맵 4~5개월차 정렬)

1. Feature Engine 스키마 확정 + 계산식 레지스트리 구현 (4개월차 초)
2. Rule Engine 스키마/DSL/충돌처리 구현 + 기준 BOM 이관 (4개월차)
3. Rule 기반 견적 산식 구현(ML 없이 우선 가동) (4~5개월차)
4. XGBoost 학습 파이프라인 + Inference Service + Fallback (5개월차)
5. SHAP 연동 + 견적 화면 통합 (5개월차)
6. 신뢰도 임계값 로직 + 승인 화면 연계 + 재학습 피드백 루프 (5~6개월차, PoC 검증과 병행)
