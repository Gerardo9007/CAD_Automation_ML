# 데이터/모델 설계 문서 — 잔넬 견적 자동화 AI

> 작성자: 데이터 분석가 | 근거: `spec.md` 3단계(Vision AI·OCR), 4단계(제조 Feature Engine), 6단계(견적 산출 엔진)

## 1. 개요

본 문서는 spec.md 4단계 "도면 정보 → 제조 Feature" 매핑표를 견적 예측모델(XGBoost)의 입력 Feature로 구체화하고, YOLOv8·OCR 인식 결과의 라벨 부족 리스크에 대응하는 Active Learning 루프, 데이터 분할 전략, 생산실적 피드백 기반 재학습 트리거를 정의한다. Rule Engine 우선 원칙에 따라 본 모델은 규칙 기반 표준원가 산식을 **대체가 아닌 보정·설명(SHAP)** 하는 역할로 설계한다.

## 2. Feature 목록 및 산출 근거

spec.md 4단계 표의 "도면 정보 → 제조 Feature" 매핑을 실제 컬럼 단위로 분해한다. 산출 경로는 CAD Parsing(2단계) 또는 YOLOv8/OCR(3단계) 중 어디서 오는지 표시하여, 두 경로 값이 충돌할 때 신뢰도 산정(3단계 "Parsing 결과 결합")의 근거로 사용한다.

| Feature | 정의 | 근거(spec.md 4단계 매핑) | 산출 경로 | 자료형 |
|---|---|---|---|---|
| `material_code` | 재질 코드(예 STS304) | 재질 → 원자재 단가, 가공 난이도 | Parsing(Layer/Text) + OCR(MATERIAL_TEXT) | 범주형 |
| `thickness_mm` | 두께 | 폭·높이·두께 → 이론중량, 성형부하 | Parsing + OCR(THICKNESS_TEXT) | 연속형 |
| `product_length_mm` | 제품 길이 | 제품 길이 → 원자재 소요량, 절단시간 | Parsing(치수) + OCR(DIMENSION) | 연속형 |
| `width_mm` / `height_mm` | 폭/높이 | 폭·높이·두께 → 이론중량, 성형부하 | Parsing + OCR(DIMENSION) | 연속형 |
| `theoretical_weight_kg` | 이론중량(길이×단면적×비중 파생) | 폭·높이·두께 → 이론중량 | 파생(Feature Engine 계산값) | 연속형 |
| `round_hole_count` | 원형 홀 개수 | 홀·슬롯 수량 → 타공 횟수, 작업시간 | YOLOv8(ROUND_HOLE) + Parsing(Circle) | 정수 |
| `slot_hole_count` | 슬롯 개수 | 홀·슬롯 수량 → 타공 횟수, 작업시간 | YOLOv8(SLOT_HOLE) + Parsing(Polyline) | 정수 |
| `rect_hole_count` | 사각 홀 개수 | 홀·슬롯 수량 → 타공 횟수, 작업시간 | YOLOv8(RECT_HOLE) | 정수 |
| `hole_pitch_mm` | 홀 간격 | 홀 간격 → 금형 세팅 방식 | Parsing(좌표 간격 계산) | 연속형 |
| `hole_pattern_regularity` | 홀 간격 표준편차/규칙성 지수 | 홀 간격 → 금형 세팅 방식(파생) | 파생(pitch 분산 계산) | 연속형 |
| `profile_type` | 단면 형상(C형 등) | 단면 형상 → 롤포밍 패스, 공정 난이도 | Parsing(PRODUCT_OUTLINE 형상 매칭) | 범주형 |
| `weld_mark_count` / `weld_length_mm` | 용접 표시 수·길이 | 용접 표시 → 용접 길이, 용접시간 | YOLOv8(WELD_MARK) + Parsing | 정수/연속형 |
| `tolerance_class` | 공차 등급 | 공차 → 검사시간, 불량 위험 | OCR(TOLERANCE_TEXT) | 범주형 |
| `order_qty` | 주문수량 | 주문수량·긴급도 → 배치크기, 단가 | ERP 연계(수주 데이터) | 정수 |
| `urgency_level` | 긴급도 | 주문수량·긴급도 → 우선생산 비용 | ERP 연계(수주 데이터, Order.urgency_level) | 범주형(NORMAL/URGENT/TOP_PRIORITY — data-schema.md·dev-bom-quote-engine.md와 코드값 통일) |
| `revision_no` | 도면 Revision | Revision 관리(문서 추적성) | Parsing/OCR | 범주형 |
| `recognition_confidence` | 객체 인식 신뢰도(Parsing-Vision 일치율) | 3단계 "신뢰도 산정" | 파생(두 경로 값 비교) | 연속형 |
| `similar_quote_price` | 유사 과거견적 단가(유사도 검색) | 6단계 "유사견적 비교" | 과거 견적 DB 매칭 | 연속형 |
| `raw_material_qty_kg` | 원자재 소요량 | 제품 길이 → 원자재 소요량 | 파생(dev-bom-quote-engine.md §1.1 `derived.raw_material_qty_kg`) | 연속형 |
| `cut_time_sec` | 절단 소요시간 | 제품 길이 → 절단시간 | 파생(dev-bom-quote-engine.md §1.1 `derived.cut_time_sec`) | 연속형 |
| `punch_count_total` | 총 타공 횟수(원형+슬롯+사각 합산) | 홀·슬롯 수량 → 타공 횟수, 작업시간 | 파생(dev-bom-quote-engine.md §1.1 `derived.punch_count_total`) | 정수 |
| `forming_pass_count` | 롤포밍 패스 수 | 단면 형상 → 롤포밍 패스, 공정 난이도 | 파생(dev-bom-quote-engine.md §1.1 `derived.forming_pass_count`) | 정수 |
| `weld_time_sec` | 용접 소요시간 | 용접 표시 → 용접시간 | 파생(dev-bom-quote-engine.md §1.1 `derived.weld_time_sec`) | 연속형 |
| `inspection_time_sec` | 검사 소요시간 | 공차 → 검사시간 | 파생(dev-bom-quote-engine.md §1.1 `derived.inspection_time_sec`) | 연속형 |
| `batch_size` | 생산 배치 크기 | 주문수량·긴급도 → 배치크기 | 파생(dev-bom-quote-engine.md §1.1 `derived.batch_size`) | 정수 |

> **Feature 레지스트리 통합**: 위 표가 이 프로젝트의 단일 Feature 레지스트리다. `raw_material_qty_kg`~`batch_size` 7개는 dev-bom-quote-engine.md Rule Engine이 표준원가 산식용으로 먼저 계산하는 값이며, 동일한 값을 XGBoost 보정모델의 입력 Feature로도 재사용한다(재계산 금지, Feature Store에서 공유 — architecture.md FEAT_STORE 참조). 반대로 `hole_pattern_regularity`/`recognition_confidence`/`similar_quote_price`는 XGBoost 전용 Feature로 Rule Engine 산식에는 사용하지 않는다. dev-bom-quote-engine.md에 새 파생 필드를 추가할 때는 이 표에도 함께 등록해 두 문서의 Feature 집합이 어긋나지 않도록 한다.

**Target(예측 대상)**: `total_quote_amount`(견적금액), 보조 타겟으로 `actual_process_time`(공정별 예상 작업시간), `expected_delivery_days`(납기)를 별도 모델/멀티태스크로 관리.

**SHAP 설명 대상**: spec.md 6단계 명시대로 `material_code`, `thickness_mm`, `product_length_mm`, `round_hole_count`(+ `slot_hole_count`)를 최우선 설명 변수로 지정하고, 견적 화면에 영향도 상위 5개 Feature를 노출한다.

## 3. 학습/검증/테스트 데이터 분할 전략

### 3.1 분할 원칙
- **시간 기준 분할(Time-based Split)을 기본으로 한다.** 견적/생산실적 데이터는 시계열 성격이 강하고(원자재 단가·공정 표준시간 변동), 랜덤 분할 시 미래 데이터 유출(leakage) 위험이 있다.
  - Train: 가장 오래된 70% 구간
  - Validation: 다음 15% 구간
  - Test: 가장 최근 15% 구간(가장 최근 실제 생산실적 반영 건 우선 포함)
- **품목(품목코드) 기준 계층화(Stratified)를 병행한다.** 표준형 3~5종과 주문형 잔넬이 각 분할에 고르게 포함되도록 품목코드 비율을 유지해, 특정 품목에 과적합되지 않도록 한다.
- **데이터 연결 키**(`수주번호–도면번호–도면버전–품목코드–견적번호–BOM번호–생산LOT–출하LOT`) 기준으로 동일 수주 건이 train/test에 분리 노출되지 않도록 Group 단위 분할(GroupKFold 유사)을 적용한다. 동일 도면의 Revision 차이 건은 같은 그룹으로 묶는다.
- **PoC 최소 데이터량 고려**: spec.md 1단계 기준 과거 견적서 200건, 실제 생산원가 100건이 최소 확보량이므로, 초기에는 Test set을 별도로 크게 떼기보다 **K-fold 교차검증(5-fold, Group 기준)**을 우선 적용하고, 데이터가 300건 이상 누적된 시점부터 위 시간 기준 3분할로 전환한다.

### 3.2 데이터 품질 게이트
- BOM 기준 불일치(problem.md 리스크) 대응: 기준 BOM이 확정되지 않은 품목의 실적 데이터는 학습셋에서 제외하고 별도 보류(quarantine) 셋으로 관리.
- Revision 미확정 건은 검증셋에서 제외(Revision 필수관리 원칙, problem.md).

## 4. Active Learning 루프 설계 (라벨 부족 리스크 대응)

problem.md 리스크 "라벨 데이터 부족 → YOLO 성능 저하"에 대한 대응으로, spec.md 1단계 목표인 "잔넬 핵심 객체 집중 + Active Learning"을 아래와 같이 구체화한다.

```
[1] 초기 라벨셋(100건) 학습
        ↓
[2] 미라벨 도면 Pool에 대해 YOLOv8 추론 실행
        ↓
[3] 불확실도 샘플링(Uncertainty Sampling)
    - 객체별 confidence score 하위 N%(예: 하위 20%) 추출
    - Parsing 결과와 YOLO 예측이 불일치하는 도면 우선 추출(recognition_confidence 낮은 건)
    - 클래스 불균형 대응: ROUND_HOLE 대비 상대적으로 적은 SLOT_HOLE, WELD_MARK, RECT_HOLE 샘플을 별도 쿼터로 강제 포함(Class-balanced Sampling)
        ↓
[4] 담당자(현장 사용자/CAD·Vision 개발자) 라벨 보정
    - 3단계 "객체 검증" 화면(원본-인식 Overlay)을 라벨링 도구로 재사용
    - 담당자 수정 이력 자체를 라벨 정답으로 축적(별도 라벨링 툴 이중 구축 회피)
        ↓
[5] 보정 라벨을 학습셋에 반영 → 재학습
        ↓
[6] 검증셋 Recall/mAP 재측정 → 목표(전체 Recall 90%, 홀·슬롯 Recall 95%) 미달 시 [2]로 반복
```

- **샘플링 배치 크기**: 1회 반복당 20~30건(현장 검토 부담 고려, PoC 규모에 맞춤).
- **우선순위 규칙**: 반자동 승인 체계의 "80% 미만 신뢰도 → 수작업 전환" 건은 자동으로 Active Learning Pool에 편입한다(intro.md 반자동 승인표 재활용). 즉 운영 중 낮은 신뢰도로 걸러진 도면이 곧 다음 라벨링 우선순위가 되는 구조로, 별도의 샘플링 인프라 없이 운영 프로세스와 라벨 확보 프로세스를 통합한다.
- **중지 조건**: 홀·슬롯 Recall 95% 이상 3회 연속 유지 시 라벨링 주기를 주 단위 → 월 단위로 완화.

## 5. 모델 재학습 트리거 조건 (생산실적 피드백 기반)

spec.md 현장 적용 화면 "피드백"(예상원가/실제원가, 예상시간/실제시간 비교 및 재학습 대상 지정)을 트리거 규칙으로 구체화한다.

| 트리거 유형 | 조건 | 재학습 범위 |
|---|---|---|
| 오차 임계 초과 | 개별 건의 견적 MAPE > 10% (성능검증 기준의 "10% 초과 오차 건" 정의 재사용) | 해당 품목군 XGBoost 견적모델 |
| 누적 오차 추세 | 최근 N건(예: 50건) 이동평균 MAPE가 성능검증 목표(5% 이내)를 2주 연속 초과 | 전체 견적모델 + Feature 재점검 |
| 데이터 볼륨 누적 | 신규 확정 생산실적(실제원가+실제시간)이 100건 누적될 때마다 | 정기 재학습(월 1회 배치와 별개로 조기 실행 가능) |
| 신규 품목/구조 편입 | 신규 품목코드 또는 신규 `profile_type`(단면 형상) 최초 10건 확정 시 | 증분 학습(incremental) + Feature 분포 재검토 |
| 라벨 인식 성능 저하 | YOLOv8 전체 Recall이 90% 미만으로 하락(신규 도면 유형 유입 등) | 객체 인식 모델 우선 재학습(4절 루프 가동) |
| 원가 기준 변경 | 원자재 단가/공정 표준시간 등 기준정보가 갱신(자재·구매·생산 담당자 확정) | Rule Engine 산식 갱신 + 모델 재보정(재학습 없이 보정계수 조정 우선) |
| Revision 대량 변경 | 동일 품목 Revision 변경으로 기준 BOM 변경 비율 10% 이상 | 해당 품목 BOM 대응 Feature 재산출 후 재학습 |

- **운영 원칙**: 모든 자동 트리거는 실행 전 담당자(견적 담당자/데이터 분석가) 확인을 거치는 반자동 방식으로 시작하며(intro.md 반자동 승인 원칙과 일관), 재학습 후에는 직전 모델 대비 Test set MAPE가 개선되지 않으면 롤백한다.
- **재학습 이력 관리**: 트리거 유형, 발생일시, 재학습 전후 성능지표(MAPE, Recall)를 견적 근거 추적성(intro.md 핵심 기대효과 "100%") 요구에 맞춰 로그로 보관한다.
