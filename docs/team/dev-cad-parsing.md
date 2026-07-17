# 개발 계획 — 2단계 CAD Parsing 엔진

> 상위 문서: `intro.md`(전체 파이프라인·추진 원칙), `problem.md`(리스크·대응방안), `spec.md`(2단계 실행계획 원문, 6개월 로드맵 2개월차 산출물: Parsing 모듈·라벨 데이터셋)
>
> 본 문서는 spec.md 2단계 "CAD Parsing 엔진 구축(권장 3~4주)"의 실행 가능한 구현 계획이다. 대상: DWG/DXF에서 Layer, Block, Line, Polyline, Circle, Arc, Dimension, Text, Attribute를 추출하고, 단위·좌표계·Scale·Revision을 표준화하며, 중복 객체를 제거하고 JSON으로 직렬화하여 3단계 Vision AI·OCR 및 4단계 Feature Engine에 전달하는 모듈.

## 1. 라이브러리·API 후보 비교

spec.md 7절(사업계획서 반영용 문장)은 "Autodesk API 기반 Parsing"을 명시하고 있으나, 실제 구현 시점에는 원가·의존성·오프라인 운영 가능성을 함께 검토해 선택지를 좁혀야 한다.

| 옵션 | 형식 지원 | 실행 방식 | 비용 구조 | 장점 | 단점 | PoC 적합도 |
|---|---|---|---|---|---|---|
| **ezdxf** (Python, 오픈소스, MPL-2.0) | DXF 전 버전(R12~최신), DWG는 미지원 | 로컬 라이브러리, 서버 내 배치 처리 | 무료 | 사내망 폐쇄 운영 가능, Entity/Block/Attribute/Dimension API 성숙, 오프라인·대량 배치에 강함, 커뮤니티·문서 풍부 | DWG 원본은 직접 못 읽음(선변환 필요) | 높음 — 1차 채택 후보 |
| **ODA (Open Design Alliance) File Converter / Teigha** | DWG ↔ DXF 변환, 모든 AutoCAD 버전 | 로컬 CLI/SDK, 무인 배치 변환 | 커뮤니티용 File Converter 무료, SDK는 유료 라이선스 | DWG→DXF 변환을 사내 인프라 안에서 완결(외부 API 호출 없음), ezdxf 파이프라인과 조합 시 DWG 전체를 폐쇄망에서 처리 가능 | 별도 실행파일 배치·버전 관리 필요, SDK 레벨 커스터마이징은 유료 | 높음 — ezdxf와 세트로 채택 |
| **Autodesk Platform Services (APS, 구 Forge) — Model Derivative API / Design Automation API** | DWG 네이티브 지원, 클라우드 변환·속성 추출 | 클라우드 SaaS(REST API), 도면을 Autodesk 클라우드에 업로드 | 사용량 기반 과금(Cloud Credit), 무료 티어 제한적 | DWG 원본을 변환 없이 직접 처리, Autodesk 정식 지원, 뷰어 연동 용이 | 사내 도면(고객사 잔넬 도면 포함)을 외부 클라우드로 전송해야 함 — 보안·계약 검토 필요, 응답 지연(비동기 Job), 사용량 과금이 PoC 예산에 부담, 특수 Block/Attribute 추출 API가 ezdxf만큼 세밀하지 않음 | 중간 — 보안 승인 시 병행 검토 |
| **python-pdfminer.six / pdfplumber + Camelot** (벡터 PDF) | 벡터 PDF의 텍스트·선·표 | 로컬 라이브러리 | 무료 | 벡터 PDF 치수·주석 텍스트 좌표 추출 가능 | 스캔(래스터) PDF는 처리 불가 → 3단계 Vision AI/OCR로 위임 | 보조 — PDF 경로 전용 |
| **win32com + AutoCAD/BricsCAD 자동화(COM)** | DWG 전체 기능 | 로컬, AutoCAD 라이선스 필요한 PC에서 매크로 실행 | AutoCAD/BricsCAD 라이선스 비용 | 원본 그대로, 가장 정확 | 서버 배치·확장성 취약(라이선스 좌석 수 제한, GUI 세션 필요), CI 자동화 어려움 | 낮음 — 예외 케이스 수작업 검증용으로만 |

**채택 결론**
- 1차 채택: **ODA File Converter(DWG→DXF 무손실 변환) + ezdxf(DXF 파싱)** 조합을 기본 엔진으로 채택한다. 이유: (1) problem.md의 "CAD 형식 다양성" 리스크에 대응해 사내 표준 템플릿·Layer 매핑을 코드로 강제하기 쉽고, (2) 고객사 도면을 외부로 전송하지 않아 보안 리스크가 낮으며, (3) 배치·재처리·재학습 파이프라인에 무료로 반복 실행 가능하다.
- APS(Forge)는 보안팀·법무 검토가 완료되고 예산이 확정되는 경우에 한해 "2안(대안 경로)"으로 병행 검토한다. 특히 향후 CAD 뷰어를 웹 UI에 임베드해야 할 경우(현장 적용 화면의 "객체 검증" 화면 Overlay 기능) APS Viewer SDK가 유리할 수 있으므로 4~5개월차 UI 고도화 시점에 재평가한다.
- 벡터 PDF는 pdfplumber, 스캔 PDF·이미지는 3단계 YOLOv8+OCR로 전량 위임한다(본 모듈 범위 외).

## 2. 모듈 구조

```
cad_parsing/
├── ingest/                # 입력파서
│   ├── dwg_converter.py     # ODA File Converter 래핑, DWG→DXF 배치 변환
│   ├── dxf_reader.py        # ezdxf.readfile, 버전/인코딩 예외 처리
│   ├── pdf_vector_reader.py # 벡터 PDF 좌표·텍스트 추출(보조 경로)
│   └── file_router.py       # 확장자·헤더 signature로 입력 유형 판별 후 라우팅
│
├── extract/               # CAD 객체 추출
│   ├── entity_extractor.py  # Line/Polyline/Circle/Arc/Dimension/Text/Attribute 추출
│   ├── block_resolver.py    # Block Reference(INSERT) 전개, 중첩 Block 재귀 해석
│   ├── layer_mapper.py       # 고객사별 Layer명 → 표준 Layer 코드 매핑(마스터코드 정의서 연동)
│   └── text_attribute_parser.py # MATERIAL_TEXT/THICKNESS_TEXT/TOLERANCE_TEXT 등 라벨 규칙 매칭
│
├── normalize/              # 좌표 정규화
│   ├── unit_normalizer.py   # mm/inch 단위 통일(도면 $INSUNITS 헤더 기준)
│   ├── coord_transformer.py # 도면 좌표계 → 제품 기준좌표(원점·회전·미러 보정)
│   ├── scale_resolver.py     # 도면 Scale factor 산출 및 치수 보정
│   └── revision_resolver.py # 타이틀블록/속성에서 Revision 코드 추출, 이력 비교
│
├── dedup/                  # 중복 제거
│   ├── geometry_dedup.py    # 동일 좌표·반경 허용오차 내 중복 엔티티 제거(홀 중복 카운트 방지)
│   ├── block_instance_merge.py # 동일 Block의 다중 INSERT 병합·수량 집계
│   └── tolerance_config.py  # 중복 판정 허용오차(mm) 설정값 관리
│
├── serialize/              # JSON 직렬화
│   ├── schema.py             # spec.md 2단계 JSON 스키마 + 확장 필드 Pydantic 모델
│   ├── json_writer.py        # drawing_id 기준 파일/DB 저장, 버전 관리
│   └── validators.py         # 필수 필드·타입·범위 검증(성능검증 계획서 기준 연동)
│
├── interface/              # 3단계 Vision AI·OCR 인터페이스
│   ├── vision_handoff.py    # Parsing 결과 + 원본 래스터 이미지(도면→PNG 변환) 를 YOLO/OCR 입력으로 전달
│   ├── conflict_resolver.py # Parsing vs Vision/OCR 결과 충돌 검증, 신뢰도 산정
│   └── confidence_router.py # 95%/80% 임계값 기준 자동승인·담당자확인·수작업전환 분류(intro.md 반자동 승인체계)
│
├── errors/                 # 에러 처리
│   ├── exceptions.py        # 커스텀 예외 클래스 계층
│   ├── error_codes.py       # 마스터코드 표준 에러코드 정의
│   └── quarantine.py        # 파싱 실패/저신뢰 도면 격리 및 재처리 큐 등록
│
├── pipeline.py             # 전체 오케스트레이션(ingest→extract→normalize→dedup→serialize→interface)
└── cli.py                  # 배치 실행 진입점(단건/폴더 단위 재처리 지원)
```

### 모듈별 책임 요약

| 모듈 | 입력 | 출력 | 비고 |
|---|---|---|---|
| 입력파서(ingest) | DWG/DXF/벡터PDF 파일 | 정규화된 DXF 문서 객체(ezdxf Doc) | DWG는 반드시 ODA 변환을 거쳐 DXF로 통일 후 이후 파이프라인은 단일 포맷만 처리 |
| 좌표정규화(normalize) | 원시 엔티티 좌표, 도면 헤더 | mm 단위, 제품 기준좌표계로 변환된 엔티티 | $INSUNITS, $EXTMIN/$EXTMAX, INSERT의 회전·스케일·미러(부호 있는 xscale) 반영 |
| 중복제거(dedup) | 정규화된 엔티티 리스트 | 유일 엔티티 리스트 + 수량 집계 | 홀 패턴 Block이 배열 복사(ARRAY)된 경우 개별 INSERT 좌표 전개 후 허용오차 기준 클러스터링 |
| JSON직렬화(serialize) | 최종 엔티티·속성 집합 | spec.md 스키마 준수 JSON | drawing_id, material, thickness_mm, product_length_mm, round_holes, slot_holes, hole_pitch_mm, profile_type, revision 등 |

## 3. 처리 흐름 (pipeline.py)

```
1. file_router: 확장자/헤더로 DWG·DXF·PDF 분기
2. (DWG인 경우) dwg_converter → DXF 변환 → dxf_reader
3. entity_extractor + block_resolver: Layer별 Line/Polyline/Circle/Arc/Dimension/Text/Attribute 원시 추출
4. layer_mapper: 고객사 Layer명 → 표준 코드(마스터코드 정의서) 매핑, 매핑 실패 시 UNMAPPED 라벨 후 격리
5. unit_normalizer → scale_resolver → coord_transformer: mm 통일, Scale 보정, 기준좌표 변환
6. revision_resolver: 타이틀블록 Attribute에서 Revision 추출, 이전 Revision과 diff 비교(선택)
7. geometry_dedup + block_instance_merge: 중복 홀/슬롯/외곽선 제거, 수량 확정
8. text_attribute_parser: MATERIAL_TEXT/THICKNESS_TEXT/TOLERANCE_TEXT 등 라벨 규칙 매칭(정규식 + 마스터코드 사전)
9. schema 매핑 + validators: 스키마 검증(필수 필드 누락, 타입, 범위)
10. json_writer: drawing_id 기준 JSON 저장(파일 시스템 또는 DB), 버전 태깅
11. vision_handoff: 도면을 PNG/이미지로 래스터화하여 Parsing JSON과 함께 3단계로 전달
12. conflict_resolver + confidence_router: 3단계 결과 수신 후 신뢰도 산정, 95%/80% 임계값 분류
```

## 4. 에러 처리 전략

problem.md의 "CAD 형식 다양성" · "Revision 혼선" · "AI 결과 과신" 리스크에 직접 대응하는 전략으로 설계한다.

### 4.1 에러 분류 체계

| 구분 | 예시 | 처리 방침 |
|---|---|---|
| **치명적 오류(Fatal)** | 파일 손상, 지원하지 않는 DXF 버전, ODA 변환 실패 | 즉시 중단, `quarantine`에 원본·에러코드·스택트레이스 기록, 담당자 알림, 수작업 견적 전환(intro.md 80% 미만 처리방식과 동일 큐 사용) |
| **부분 실패(Partial)** | 특정 Layer 매핑 실패(UNMAPPED), 일부 Block 미해석 | 파이프라인은 계속 진행하되 해당 필드를 `null` + `confidence: 0`으로 표기, JSON에 `warnings[]` 배열로 상세 기록 |
| **검증 실패(Validation)** | 스키마 필수 필드 누락, 두께 값이 범위(0.5~6.0mm) 밖 | `validators.py`에서 차단, 저신뢰 큐로 이동, 자동 견적 후보 제외 |
| **정합성 경고(Consistency)** | Revision 코드가 파일명과 도면 내 속성이 불일치 | 경고만 기록하고 진행, 승인 화면에서 담당자가 필수 확인하도록 플래그 |
| **중복/충돌(Conflict)** | 동일 좌표에 서로 다른 반경의 홀 2개(중복 그리기 오류) | dedup 로직에서 허용오차 기준 병합 시도, 병합 불가 시 원본 그대로 두고 `conflict: true` 플래그 → 3단계 Vision 결과와 교차검증 대상으로 지정 |

### 4.2 재시도·복구 원칙
- 모든 실패는 `error_codes.py`의 표준 코드(예: `E-DWG-CONV-001`, `E-LAYER-UNMAPPED-002`)로 기록하여 마스터코드 정의서와 동일 체계를 사용한다.
- Fatal 오류는 재시도하지 않고 즉시 격리, Partial/Validation은 담당자가 Layer 매핑·허용오차 설정을 수정한 후 동일 drawing_id로 재실행 가능하도록 idempotent하게 설계한다(같은 drawing_id 재처리 시 이전 결과를 새 버전으로 교체, 이력은 보존).
- 모든 예외 로그에는 drawing_id, 도면번호, Revision, 처리 단계, 처리 시각을 남겨 "견적 근거 추적성 100%" 목표(intro.md 핵심 기대효과)를 충족한다.

### 4.3 격리 큐(quarantine) 정책
- Fatal/저신뢰 도면은 별도 큐에 적재되어 1단계에서 정의한 데이터셋 구축 프로세스와 동일하게 라벨링 대상 후보로 전환될 수 있다(실패 사례가 학습 데이터로 축적되는 구조 — problem.md "라벨 데이터 부족" 대응과 연결).

## 5. 3단계 Vision AI·OCR 인터페이스 정의

2단계 Parsing과 3단계 Vision AI·OCR은 상호 보완 관계이며, spec.md 3단계 표(Parsing 결과 결합 — 객체 수량·치수 충돌 검증, 신뢰도 산정, 담당자 확인 대상 분류)를 아래와 같이 구체화한다.

### 5.1 인터페이스 계약 (JSON 스키마 확장)

Parsing 모듈은 3단계로 아래 두 가지를 전달한다.

1. **레스터 이미지**: DXF를 지정 DPI(권장 300dpi)로 렌더링한 PNG. Vision AI(YOLOv8)의 입력.
2. **Parsing 결과 JSON**: spec.md 기본 스키마에 다음 필드를 확장한다.

```json
{
  "drawing_id": "CH-2026-001",
  "material": "STS304",
  "thickness_mm": 1.6,
  "product_length_mm": 2400,
  "round_holes": 12,
  "slot_holes": 6,
  "hole_pitch_mm": 120,
  "profile_type": "C_CHANNEL",
  "revision": "R2",
  "source_format": "DXF",
  "unit_normalized": true,
  "entities": [
    {"type": "ROUND_HOLE", "center_mm": [120.5, 40.0], "radius_mm": 5.0, "layer": "HOLE_ROUND", "confidence": 1.0, "source": "PARSING"},
    {"type": "SLOT_HOLE", "center_mm": [300.0, 40.0], "length_mm": 20.0, "width_mm": 8.0, "layer": "HOLE_SLOT", "confidence": 1.0, "source": "PARSING"}
  ],
  "warnings": [
    {"code": "E-LAYER-UNMAPPED-002", "layer_name": "CUSTOM_LAYER_7", "message": "표준 Layer 매핑 실패"}
  ],
  "render_image_ref": "s3://cad-drawings/CH-2026-001_R2.png",
  "parsing_confidence": 0.97
}
```

### 5.2 결합·충돌 검증 규칙 (conflict_resolver.py)

| 검증 항목 | 규칙 |
|---|---|
| 객체 수량 일치 | Parsing의 `round_holes`/`slot_holes` 값과 YOLO 탐지 개수(YOLO count)를 비교, 차이가 0이면 신뢰도 유지, 차이가 있으면 confidence 하향 및 담당자 확인 플래그 |
| 치수 일치 | Parsing DIMENSION 엔티티 값과 OCR로 추출한 치수 텍스트 값을 비교, 허용오차(예: ±0.5mm) 초과 시 conflict 플래그 |
| 재질/두께 텍스트 | Parsing의 MATERIAL_TEXT/THICKNESS_TEXT(TEXT 엔티티 직접 추출)와 OCR 결과를 교차검증, 불일치 시 OCR 신뢰도가 낮은 스캔 도면 여부에 따라 우선순위 결정(Parsing 값 우선 원칙, DXF에 해당 텍스트가 없는 경우에 한해 OCR 값 채택) |
| Parsing 실패 영역 보완 | Parsing이 UNMAPPED 처리한 Layer 또는 벡터화 불가 영역은 YOLO 탐지 결과로 전량 대체 |

### 5.3 신뢰도 산정 및 라우팅 (confidence_router.py)

intro.md의 반자동 승인 체계(95%/80~95%/80% 미만)를 그대로 구현 기준으로 사용한다.

- `overall_confidence = f(parsing_confidence, vision_agreement_rate, ocr_field_accuracy)` — 가중합 방식으로 시작(초기 가중치는 규칙 기반으로 고정, 추후 실적 데이터로 보정)
- 95% 이상 → 자동 견적 후보 큐로 직행, JSON에 `approval_stage: "AUTO"` 태깅
- 80~95% → 담당자 확인 큐, `approval_stage: "REVIEW"`, 충돌 항목(conflict 리스트)을 UI에 하이라이트하여 검토 시간을 단축
- 80% 미만 → 수작업 견적 전환, `approval_stage: "MANUAL"`, 동시에 라벨링 데이터셋 후보로 등록(1단계 데이터셋 구축 프로세스와 연동)

### 5.4 호출 방식
- 동기 방식(단건 즉시 처리, CAD 업로드 화면 대응)과 비동기 배치 방식(대량 재처리·재학습용) 모두 지원. 인터페이스는 내부 메시지 큐(예: 사내 표준 큐) 또는 REST 호출 중 인프라팀 표준에 맞춰 선택하되, 계약(JSON 스키마)은 동일하게 유지한다.
- 버전 관리: 스키마에 `schema_version` 필드를 추가해 3단계·4단계·5단계 모듈이 하위 호환성을 검증할 수 있도록 한다.

## 6. 일정 및 검증 연계

- spec.md 6개월 로드맵의 2개월차 산출물(Parsing 모듈, 라벨 데이터셋)에 대응하며, 권장 3~4주 내 완료를 목표로 한다.
- 1주차: ingest/extract 모듈 및 ODA 변환 파이프라인 구축, 표준 샘플 DWG/PDF 각 20건(spec.md 우선 착수 액션 5번)으로 단위 테스트
- 2주차: normalize/dedup 모듈 및 Layer 매핑 마스터코드 연동
- 3주차: serialize/에러처리, 성능검증 계획서 기준(전체 Recall 90% 이상, 홀·슬롯 Recall 95% 이상) 자체 측정
- 4주차: 3단계 인터페이스 계약 확정 및 Vision AI팀과 통합 테스트, JSON 스키마 확정(우선 착수 액션 7번)
