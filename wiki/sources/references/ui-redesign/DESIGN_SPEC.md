# GuildOps UI 규격 · 실행 기준안

상태: 규격 원문. 구현 대응은 [token-map.md](token-map.md). 마지막 검토: 2026-11-25.

기존 v0.7 기반. 목표는 Modern Guild Workspace. 아래 값은 GuildOps에 맞춘 제안 기본값이며 외부 서비스의 실제 토큰이라고 주장하지 않는다. 레퍼런스와 비교하되 제품 고유 스타일 유지. UI-02에서 실제 대비 확인. D66의 v0.8 후보를 채택했다는 의미 아님.

## 디자인 토큰
| 토큰 | Light | Dark | 사용 |
|---|---|---|---|
| canvas | #F5F6F8 | #15171B | 전체 바탕 |
| surface | #FFFFFF | #1D2026 | 작업 면 |
| nav | #ECEEF2 | #1A1D22 | 탐색 영역 |
| surface2 | #F0F2F5 | #23272E | hover/secondary |
| line | #E3E6EB | #2E333B | 약한 분리 |
| text | #1E2229 | #E6E8EC | 본문 |
| muted | #6A717D | #9AA1AC | 보조 |
| accent (lock 유지) | #5C7BA8 | #88A2C8 | 현재 선택/강조 |
| primary button foreground | #FFFFFF | #15171B | 대비 측정 후 background 조정 |
| confirmed fg / soft | #367253 / #E5F0EA | #7DB396 / #1F3229 | 반영됨 |
| pending fg / soft | #87632C / #F5EDE0 | #D1AC6E / #3A3122 | 승인 대기 |
| error fg / soft | #A94E53 / #F5E6E6 | #D08C8C / #3A2626 | 확인 필요 |
| calculated fg / soft | #5B6470 / #ECEEF1 | #9AA1AC / #2A2E35 | 계산됨 |

기존 --bg, --surface, --surface2, --line, --text, --muted, --accent, --accent-soft, --ok, --wait, --warn, --calc, --token-lock은 그대로 유지. 새 semantic fg/nav 변수를 추가하는 방식을 우선한다. 원래 accent+흰 글자의 대비가 부족할 수 있으므로 CTA용 별도 darker accent 예 #46678F 검증. status와 item rarity는 다른 의미이며 색상만으로 구분하지 않는다.

- Pretendard(로컬 fallback 포함), 14px/1.5 본문, 12px 보조, 24px/1.3 h1, 15–16px h2, 28–36px 주요 숫자, tabular-nums. 실측 화면에서 줄바꿈/가독성 검증.
- 간격 4/8/12/16/24/32; card 12–16px, control 8px, pill 999px. 그림자는 1단 얕게. 과한 blur/gradient/게임 재질 금지.
- desktop row 36–44px, mobile 52–64px, touch 최소 44px 목표. hover/focus/active/disabled/loading, 120–200ms 전환, reduced motion. Focus ring ≥3:1, WCAG AA 목표 4.5:1 일반 텍스트, 3:1 큰 텍스트/필수 비문자 UI. 실제 측정 필수.

## 레이아웃 규격
- ≥1200: sidebar 224px, main padding 24–32, location bar 52–56, view bar 48–64. 본문 최대 폭 1600 제안(표는 필요시 full width). 12-column grid gap 16. desktop drawer 400–480; 표가 좁아지면 overlay.
- 768–1199: sidebar 208 또는 공간에 따라 단순 collapse(실제 구현 가능시), main padding 16–24, 카드 2열, drawer overlay. ≥768에서 홈 활동 2열 여부는 텍스트 잘림에 따라.
- ≤767: bottom tabs 4개, safe-area, padding 16, location bar 길드/캐릭터, view header 기간, 한 열. 운영 메뉴는 상단 메뉴. 주요 액션은 화면 하단 고정 가능하되 nav와 겹치지 않음. modal/drawer는 full-height dialog 또는 sheet.
- desktop shell: nav→location bar→view bar→main. 한 화면 CTA 한 종류 우선. 실제 길드/캐릭터 전환이 없으면 read-only identity. 가짜 검색·설정 금지.

## 공통 컴포넌트 계약 (제안 이름)
| 컴포넌트 | 입력/행동 | 금지 |
|---|---|---|
| AppShell / AreaNav | 기존 payload role, `faceHref`/`linkState` | client 권한 판정만으로 보호 |
| PageHeader / PeriodNav | title, description, period, 실제 actions | 기간별 금액 재계산 |
| MetricCard | label, value, unit, scope, optional existing delta | null→0, 가짜 delta |
| DataTable | rows/columns, sort/filter on available rows, row link | 전체 DB 검색처럼 표현, 미권한 prop |
| DetailPanel | selected ID, authorized supplied data, close | 임의 추가 데이터 로드, 다른 drawer 중복 |
| StatusLabel | label/icon/semantic state | 색상만, 초안 확정 표현 |
| EvidencePanel | approved text/source/time, transient browser preview | 원본 스샷 저장/과거 복원, fake bbox |
| StepIndicator | actual current step, valid next | 상태 가짜 완료 |
| EmptyState | context, reason, available next action | 존재하지 않는 CTA |
| AssistantPanel | existing action + area/tab/period | 승인, 원장 쓰기, 신원 병합 |

## 화면별 wireframe 계약
| 화면 | 위 | 가운데 | 아래/상세 |
|---|---|---|---|
| 내 현황 | 2:1:1 metric (잔액+확정 분배/참여/입찰) | 참여 7/12, 입찰 5/12 | 은행 내역 full, 전투력 있을 때 |
| 길드관리 | 제목/기간, 탭, 검색/정렬 | 표 | 400–480 detail, 모바일 상세 |
| 은행관리 | 잔액/잔여/확정 분배 | 탭, 거래 table | 정산 근거 drawer |
| 기타메모 | 카테고리/검토 분리 | 목록+본문 | 공개범위, 근거 |
| 보탐/전투력 | 4-step (전투력은 실제 단계만) | 원본 5/12 : 추출 7/12 | 분배/결과, 한 CTA |
| 시트 | 단계/파일/누락 카운터 | 원본→영역 목록 | 원본 보존 + 실제 완료 CTA |
| 입찰 | 아이템·마감·자격 | min/max, 규칙 | 본인 제출/결과, 공개 경계 |
| 승인 | 대기 목록 | 근거 | 기존 승인 action |

## 상태와 문구
해요체 유지. '반영됨'만 잔액과 기간 확정 합. 미체크는 불참 아님. '아직 연결 전' ≠ 0. `검산은 원장이 아니에요`. '원본 칸은 바꾸지 않아요'. '초안을 만든 사람은 승인할 수 없어요'. '다른 길드원의 입찰가는 마감 전 공개되지 않아요'. 데이터가 없는 상태와 권한 없는 상태 구분. 로딩/오류/재시도는 기존 서버 결과를 반영한다. 모든 단위는 게임 프로필/실제 응답에 따름.
