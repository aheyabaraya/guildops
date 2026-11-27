# UI-02 토큰 대응

상태: UI-02 로컬 구현 대응. 규격 원문은 [DESIGN_SPEC.md](DESIGN_SPEC.md). 마지막 검토: 2026-11-25.

기존 v0.7 토큰 이름은 유지한다. 상태 글자·선택 링크·CTA·focus·필수 경계만 나눴다.

## 기존 토큰

| 이름 | Light | Dark | 유지 |
|---|---|---|---|
| --bg | #F5F6F8 | #15171B | 예 |
| --surface | #FFFFFF | #1D2026 | 예 |
| --surface2 | #F0F2F5 | #23272E | 예 |
| --line | #E3E6EB | #2E333B | 예. 카드 구분. 대비 3:1 미만 |
| --text | #1E2229 | #E6E8EC | 예 |
| --muted | #6A717D | #9AA1AC | 예. 바탕·작업 면에서만 본문 보조 |
| --accent | #5C7BA8 | #88A2C8 | 예. 잠금 이름 |
| --accent-soft | #E6ECF5 | #263042 | 예 |
| --ok | #5E9478 | #7DB396 | 예. 채움 |
| --ok-soft | #E5F0EA | #1F3229 | 예 |
| --wait | #B8904F | #D1AC6E | 예. 채움 |
| --wait-soft | #F5EDE0 | #3A3122 | 예 |
| --warn | #B86E6E | #D08C8C | 예. 채움 |
| --warn-soft | #F5E6E6 | #3A2626 | 예 |
| --calc | #8A919C | #9AA1AC | 예. 채움 |
| --calc-soft | #ECEEF1 | #2A2E35 | 예 |
| --r-card | 12px | 12px | 예 |
| --r-ctl | 8px | 8px | 예 |
| --token-lock | #5C7BA8 | #5C7BA8 | 예. 다크에서도 덮지 않음 |

## 추가 토큰

| 이름 | Light | Dark | 사용 |
|---|---|---|---|
| --nav | #ECEEF2 | #1A1D22 | 영역 탐색 바탕 |
| --accent-ink | #46678F | #88A2C8 | 선택 링크·상태 강조 글자 |
| --cta | #46678F | #88A2C8 | 기본 버튼 바탕 |
| --cta-ink | #FFFFFF | #15171B | 기본 버튼 글자 |
| --cta-hover | #3B587A | #9BB3D4 | 기본 버튼 hover |
| --focus | #46678F | #A8BDD8 | :focus-visible 고리 |
| --ok-ink | #367253 | #7DB396 | 반영됨 글자 |
| --wait-ink | #87632C | #D1AC6E | 승인 대기 글자 |
| --warn-ink | #A2474C | #D08C8C | 확인 필요 글자 |
| --calc-ink | #5B6470 | #9AA1AC | 계산됨 글자 |
| --line-strong | #767C86 | #8A919C | 입력·고스트 버튼 경계 |
| --touch | 44px | 44px | 375px·760px 입력/버튼 높이 |
| --move | 160ms | 160ms | hover 전환. reduced motion에서 끈다 |

## 대비

출시 CSS 값으로 계산한다. 일반 글자 4.5:1, 필수 경계 3:1.

- 라이트 `--warn-ink`는 규격 예 `#A94E53`이 `--warn-soft`에서 4.45:1이라 `#A2474C`를 쓴다.
- 라이트 흰 글자 + `--accent` CTA는 4.33:1이라 `--cta` `#46678F`로 나눈다.
- 다크 CTA 흰 글자는 2.61:1이라 `--cta-ink` `#15171B`를 쓴다.
- `--line`은 장식 구분이다. 입력 경계는 `--line-strong`이다.
- `--muted`는 `--nav`·`--surface2`에서 4.5 미만이다. 보조 글자는 바탕·작업 면에 두고, 라벨은 `--text`를 쓴다.

## 공통 컴포넌트

경로 `face/components/ui/`. 새 패키지는 없다. 아이콘은 같은 선 굵기의 SVG다.

| 이름 | 클래스 | 이번 사용 |
|---|---|---|
| PageHeader | `.ui-page-header` | 내 현황·길드·은행·메모·보탐·전투력·입찰 제목 |
| Section | `.card.ui-section` | 이후 화면. 기존 `.card` 유지 |
| MetricCard | `.chip.ui-metric` | 내 현황 칩, 사용량 칩 |
| StatusLabel | `.badge` + `data-state` | 내 현황·은행·길드 참여. `::before` 도형 |
| DataTable | `.tablewrap.ui-table` | 컴포넌트만. 기존 표 마크업 유지 |
| DetailPanel | `.card.ui-detail` | 컴포넌트만. 화면 배치 없음 |
| EmptyState | `.sub.ui-empty` | 빈 목록 문구 |
| StepIndicator | `.ui-steps` | 컴포넌트만. 가짜 완료 없음 |
| EvidencePanel | `.ui-evidence` | 컴포넌트만. 스샷 저장 없음 |
| PrimaryButton | `.btn` | 보탐·승인 제출 |
| SecondaryButton | `.btn.ghost` | 사진 읽기 |
| Field | `.ui-field` | 컴포넌트만. 기존 `label` 높이만 맞춤 |

정렬 버튼은 `.tabs button`으로 탭과 같은 모양이다.

## CSS에서 바꾼 것

- 선택 링크·배지 글자를 `*-ink`로 바꾼다.
- 기본 버튼은 `--cta` / `--cta-ink`다.
- `:focus-visible`, `prefers-reduced-motion`.
- 375px에서 입력·버튼 `min-height: 44px`.
- `html, body` 가로 넘침 숨김. 표는 `.tablewrap`만 가로 스크롤.

## 기존 정책과 다른 점

- 채택된 화면 설계의 본문 13px를 유지한다. 규격 초안 14px는 쓰지 않는다.
- 제목 24px, 큰 숫자 28–36px는 화면 배치 플랜에 둔다.
- 영역 탐색 바탕은 `--nav`다. 구조 변경은 UI-03이다.

## 아직 남은 것

- DataTable·DetailPanel·StepIndicator·EvidencePanel을 각 화면에 붙이는 일은 이후 플랜이다.
- `--muted`를 `--surface2` 위에 두는 보조 문구는 피한다.
- 로컬 캡처는 이 위임에서 만들지 않았다.

금액 누수 검사는 `/_next/static/` 경로를 뺀 본문을 본다. CSS 파일 해시에 합성 금액 숫자가 들어가도 본문 누수로 보지 않는다. `id="my-chips"` 검사는 그대로다.

```yaml
plan: UI-02
base_sha: 818dfb787c7d7601df6c76e9fc38fa839768b0ed
status: pass
changed_files:
  - face/app/globals.css
  - face/components/ui/
  - face/components/ScreenshotDrop.js
  - face/components/UsageScreen.js
  - face/components/BidArea.module.css
  - face/components/IntakeScreen.module.css
  - face/features/home/view.js
  - face/features/guild/view.js
  - face/features/bank/view.js
  - face/features/memo/view.js
  - face/features/staff/view.js
  - face/features/bid/view.js
  - service/test_next_face.py
  - sources/references/ui-redesign/token-map.md
  - sources/references/ui-redesign/DESIGN_SPEC.md
  - sources/references/ui-redesign/README.md
commands:
  - python3 -m unittest service.test_next_face  # 37 tests OK
  - python3 check/check_mapping_proposal.py  # PASS
  - python3 check/check_pr_docs.py  # PASS
contracts_unchanged: true
captures: []
new_gaps:
  - 제목·큰 숫자 크기는 이후 화면 플랜
  - 표/상세/단계/근거 패널은 공통만 준비
known_baseline_failures: []
next_plan: UI-03
```
