# DECISIONS.md — 아키텍처 결정 기록 (ADR)

> 프로젝트 진행 중 내려진/보류된 주요 결정을 기록한다.
> 상태: **확정** / **보류** / **폐기**

---

## D-001: MVP 어노테이션 타입 — bbox만

- **상태**: 확정
- **결정**: MVP에서는 bounding box만 지원한다.
- **근거**: Polygon/Keypoints/Mask는 변환(affine + clipping) 구현 난도가 높고, bbox만으로도 Object Detection 워크플로를 충분히 커버한다.
- **영향**: Polygon/Keypoints는 Gate 5에서 확장. Import 시 polygon/mask 데이터는 무시하되 경고 로그를 남긴다.

---

## D-002: Mask 지원 전략

- **상태**: 보류 (Gate 6 이후 결정)
- **옵션**:
  1. COCO RLE을 그대로 유지/변환 — 구현 복잡, 메모리 효율 좋음
  2. PNG mask로 디코딩 후 변환 — 구현 단순, 메모리 비용 높음 (대형 이미지에서 위험)
  3. 마스크는 리사이즈/패딩만 지원 (증강 변환 미적용)
- **기본 정책**: Gate 5에서 polygon/keypoints를 지원 완료. Mask(RLE/bitmap)는 별도 구현이 필요하며, 수요 확인 후 Gate 6 이후 결정한다.

---

## D-003: Polygon 우선순위

- **상태**: 확정 (Gate 5 완료)
- **결정**: Polygon과 Keypoints를 Gate 5에서 동시 구현 완료.
- **구현 내용**:
  - Polygon: affine 변환 + Sutherland-Hodgman 클리핑 + 면적 필터
  - Keypoints: affine 변환 + 범위 밖 visibility=0 처리
  - COCO import/export: bbox/polygon/keypoints 분리 저장 → export 시 병합
- **영향**: `ann_type` 분기로 기존 bbox 코드 경로에 영향 없음.

---

## D-004: 증강 레시피 UX

- **상태**: 보류 (Gate 4에서 결정)
- **옵션**:
  1. UI에서 직접 증강 파이프라인 구성 (드래그앤드롭/체크박스)
  2. YAML 레시피 파일로만 구성 (UI는 로드/저장만)
  3. 하이브리드: UI에서 구성 + YAML로 저장/불러오기
- **기본 정책**: Gate 3까지는 YAML 기반으로 구현 (CLI 친화적). Gate 4 UI에서 하이브리드로 확장할지 결정한다.

---

## D-005: CVAT for images XML 지원

- **상태**: 확정 (Gate 5 완료)
- **결정**: CVAT for Images XML import/export 구현 완료.
- **구현**: `infra/formats/cvat_xml.py` — iterparse 스트리밍, bbox 지원. 메타 라벨 + 이미지/박스 구조.
- **제한**: 현재 bbox만 지원. CVAT polygon/polyline/points는 미지원 (수요 시 확장).

---

## D-006: 대용량 이미지 백엔드 (pyvips)

- **상태**: 보류 (Gate 3 이후 성능 프로파일링 후 결정)
- **결정**: MVP는 OpenCV 단일 백엔드. 메모리 프로파일링 결과 필요 시 pyvips 백엔드 추가.
- **근거**: OpenCV가 생태계/호환성 면에서 안전. pyvips는 대형 이미지(10000x10000+)에서 의미 있으나 어노테이션 동반 처리 시 numpy 변환 오버헤드 존재.

---

## D-007: 에러 처리 기본 모드

- **상태**: 확정
- **결정**: 기본값은 `continue-on-error`. 이미지 단위 실패 시 로그 기록 후 다음으로 진행.
- **근거**: 대량 작업에서 1장 실패로 전체가 중단되면 사용성이 크게 떨어진다.
- **옵션**: CLI/UI에서 `--fail-fast` 플래그로 즉시 중단 모드 선택 가능.

---

## D-008: 동시성 기본값

- **상태**: 확정
- **결정**: `max_workers = 1` (단일 스레드 처리).
- **근거**: RAM 안정성 최우선. 이미지 해상도에 따라 worker 수를 늘리면 메모리 초과 위험.
- **옵션**: 사용자가 2~4로 올릴 수 있으나, UI에서 경고를 표시한다.
