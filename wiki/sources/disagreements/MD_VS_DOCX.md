# Markdown과 docx 차이

확인일: 2026-11-20. `.docx`의 `word/document.xml` 문단 텍스트를 뽑아 Markdown과 비교했다. Markdown이 이후 수정의 기준이다. 차이는 삭제하지 않는다.

## 목적 원고

`GuildOps_AX_Portfolio_Case_Copy_v0.4` 쌍에서 사실 문장의 차이는 찾지 못했다. docx에는 Markdown 표 구분선과 목록 기호가 없고, 같은 문장이 남아 있다. 홈페이지 압축 문장, 73개 시트, 세 게임, “아직 실측하지 않은 개선율은 기재하지 않는다”는 양쪽 모두에 있다.

## 구축 설계서 — 표지

본문 `00. Executive Summary` 앞에서 표지가 다르다.

Markdown에만 있는 머리말:

- 제목: GuildOps AX | 원본 데이터 분석 및 구축 설계서 v0.4
- 부제: 3개 게임·3개 길드·73개 Excel 시트 → Schema-Guided AI Ingestion → 투명한 운영·정산 AX 플랫폼
- 기준일: 2026-11-20
- 상태: Grok Build 전달 전 설계 검토용 (v0.4)
- 의사결정: min
- 주요 산출물 문단과 `[원본 확인]` / `[설계안]` / `[확인 필요]` 구분

docx에만 있는 표지:

- 제목: GuildOps AX Data Architecture & Model Context
- SCHEMA-GUIDED AI INGESTION | 3 GAMES / 73 SHEETS
- 공통 스키마 · 게임별 정책 · AI Model Context/Skills · 정확한 정산 · 검증 가능한 공개
- 목차 01 원본과 설계의 경계, 02 공통 데이터 모델과 게임 어댑터, 03 Schema-guided AI Ingestion, 04 수식 충돌·검증·승인, 05 Grok Build 실행 단계
- `v0.4 | Owner: min | Source facts ≠ system design ≠ measured results`

`2026-11-20`과 “Grok Build 전달 전 설계 검토용”은 추출한 docx 텍스트에 없었다. `Source facts ≠ system design ≠ measured results`는 Markdown 본문에 없었다. 둘 다 유지한다. 상태 문서는 이 표를 따라 목적, 설계, 측정값을 섞지 않는다.

## 구축 설계서 — 본문

`00. Executive Summary`부터 부록 B까지, 공백과 Markdown 표 구분선을 뺀 비교에서 시트 수 25/31/17, 합계 73, 어댑터 이름, 60:40 설명 대 50:50 설정, 로드나인 차액 서술을 포함한 사실 차이는 찾지 못했다. 남은 차이는 표 문법과 목록 기호이다.

셀 예시의 수치와 수식은 설계서의 계획 메모로만 둔다.
