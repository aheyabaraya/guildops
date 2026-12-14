# Plan 25: 총무 겸 승인자(한 사람이 기록과 반영을 함께) — 길드 설정

상태: **제안 — min 채택 전, 코드 없음.** 2026-12-14 min 요청("총무 = 승인자가 가능하도록 PR 오픈만"). `AGENTS.md`의 잠금 "운영자는 초안을 만들고, 다른 승인자가 승인하고…"와 D16과 부딪히므로, `AGENTS.md` 44행대로 코드를 치지 않고 아래 네 줄 보고와 플랜만 올린다. 채택("채택")되면 `wiki/decisions.md`에 새 D##로 올리고 D60대로 구현을 넘긴다.

## 네 줄 보고 (AGENTS.md 판단 기준)

1. **누가 손해를 보거나 다투나.** 승인자가 없는 작은 길드(총무 혼자 운영)는 기록·계산·초안까지만 되고 돈 반영(정산 반영·출금 확인·아이템 전달 확인·시작 잔액)이 영원히 대기한다. 반대로 한 사람이 기록과 반영을 다 하면 길드원이 그 금액을 믿을 근거(다른 사람의 확인)가 사라진다.
2. **선택지마다 위험.** (A) 기간 한정 대리 승인: 두 사람 확인은 지키지만 승인자 0명 길드는 못 푼다. (B) 길드 안에서 승인자 지정: 관리자 초대 없이 늘릴 수 있지만 0명 길드는 그대로. (C) 길드 설정으로 총무 겸 승인자 허용: 0명 길드를 풀지만 D16의 이유(다른 사람 확인)를 그 길드에서는 내려놓는다.
3. **목적을 지키며 위험이 가장 낮은 처리.** (C)를 **기본 꺼짐**인 길드 설정으로만 두고, 켜는 사람은 서비스 관리자, 켠 길드에서 자기 반영은 감사 줄과 길드원 화면 표시로 드러낸다(숨기지 않음). 설정이 꺼진 길드는 지금과 한 글자도 다르지 않다.
4. **사람에게 올릴 보고.** min이 (C) 채택 여부, 켤 수 있는 사람(관리자만 / 길드 마스터도), 길드원 표시 문구를 정한다. 채택 전에는 운영 정책으로 잠그지 않는다.

## 목표

길드 설정 `solo_staff`(총무 겸 승인자 허용)를 둔다. 기본 `false`.

- `false`: 지금 그대로. 역할은 한 사람 하나(`memberships unique (user_id, guild_id)`), 승인은 `approver`만, 작성자 ≠ 승인자.
- `true`: 그 길드의 **총무(`operator`)** 가 승인자 행동도 할 수 있고, 자기가 만든 초안도 반영할 수 있다. 승인자(`approver`)가 있으면 그 사람도 그대로 승인한다. 구성원(`member`)은 여전히 못 한다.
- 자기 반영(작성자 = 반영자)이 일어나면 `audit_events`에 `self_approved` 줄을 남기고, 구성원 화면의 그 줄에 「총무가 직접 반영」을 표시한다.
- 켜고 끄는 것은 서비스 관리자만(총무·승인자 초대가 관리자만인 것과 같은 선, `product/face/lib/invite-roles.js`). 바꿀 때 감사 줄 `solo_staff_changed`.

분배 비율은 이미 총무 단독(D95)이라 이 설정과 무관하다.

## 건드릴 곳 (지금 승인을 막는 자리)

| 자리 | 지금 검사 | 설정이 켜졌을 때 |
|---|---|---|
| `product/db/v07/007_profiles_and_splits.sql` `approve_settlement` | 작성자 = 승인자면 `approver_must_differ` | 총무 겸 승인자면 통과 + `self_approved` |
| `product/db/v07/025_personal_bank.sql` `confirm_withdrawal` | `bank_role` ≠ approver면 `not_approver`, 처리자 = 확인자면 `approver_must_differ` | 같음 |
| 같은 파일 `confirm_item_delivery` | 같은 두 검사 | 같음 |
| 같은 파일 `decide_opening_balances` | 같은 두 검사 | 같음 |
| `product/db/v07/032_reject_draft.sql` `reject_settlement_draft` | approver만, 같은 사람이면 `same_person` | 총무도 돌려보낼 수 있음(자기 초안은 지우는 것과 같으니 허용) |
| `product/face/app/g/[guild]/approve/route.js` | `access.role !== "approver"`면 돌려보냄 | 총무 겸 승인자면 진행 |
| `product/face/lib/data/bank-fixture.js`·`fixture.js` | 위와 같은 검사(픽스처) | 같은 규칙 |

새 SQL은 기존 함수를 덮어쓰는 새 번호 하나: `070_solo_staff.sql`. 기존 파일은 고치지 않는다(번호 순서 적용 규칙).

```sql
-- 070_solo_staff.sql (스니펫, 구현 때 확정)
alter table guildops_v07.guilds add column if not exists solo_staff boolean not null default false;

create or replace function guildops_v07.can_approve(p_guild uuid, p_user uuid)
returns boolean language sql stable set search_path = guildops_v07, pg_temp as $$
  select exists (
    select 1 from memberships m join guilds g on g.id = m.guild_id
    where m.guild_id = p_guild and m.user_id = p_user
      and (m.role = 'approver' or (m.role = 'operator' and g.solo_staff))
  );
$$;
-- 각 승인 함수: `role = 'approver'` 검사를 can_approve로,
-- `작성자 = 승인자` 검사는 solo_staff가 꺼졌을 때만 막고, 켜졌으면 audit_events(action 'self_approved') 한 줄.
```

## 완료 조건 (고치기 전 실패해야 하는 시험)

- `product/service/test_v07_solo_staff_remote.py`
  - `test_off_operator_cannot_approve` — 설정 꺼짐: 총무의 정산 반영 → `not_approver`(지금과 같음)
  - `test_off_self_approval_refused` — 설정 꺼짐: 승인자의 자기 출금 확인 → `approver_must_differ`
  - `test_on_operator_self_approves_settlement` — 설정 켜짐: 총무가 자기 초안을 반영 → `posted`, `audit_events.self_approved` 1줄
  - `test_on_member_still_refused` — 설정 켜짐: 구성원 → `not_approver`
  - `test_flag_is_per_guild` — 한 길드만 켜도 다른 길드는 그대로
  - `test_only_admin_toggles` — 총무·승인자가 설정을 바꾸면 거절
- 면: `product/face/lib/solo-staff.test.mjs` — 승인 라우트가 꺼짐/켜짐에 따라 진행·돌려보냄, 구성원 내역 줄에 「총무가 직접 반영」
- `python3 check/check_pr_docs.py`, `python3 check/docgen.py --check`, `python3 check/relayout.py --check` 통과
- 같은 PR에서 `FUNCTIONAL_SPEC.md`·`REQUIREMENTS.md`·`ARCHITECTURE.md`, `wiki/decisions.md`(채택된 D##), `STATUS.md`·`NEXT.md` 갱신

## 금지 범위

- `memberships`의 한 사람 한 역할 구조를 바꾸지 않는다(새 역할 값을 만들지 않음).
- 설정을 자동으로 켜지 않는다(승인자 0명이라고 켜지 않음). 시드·샘플 길드는 꺼짐.
- AI(총무 AI·대화창·스크린샷 읽기)는 이 설정과 무관하게 금액 승인·반영을 하지 못한다(매핑 계약 1.0.0, D106).
- 분배 비율(D95)·시트 넣기 총무만(D100)·조회 권한(D96)을 바꾸지 않는다.
- 실제 워크북, `var/`, 스크린샷, `.env`, 토큰은 읽지 않는다.

## 열린 질문 (min)

1. (C)를 채택하는가, 아니면 (A) 대리 승인을 먼저 하는가.
2. 설정을 켤 수 있는 사람: 서비스 관리자만(제안) / 길드 마스터도.
3. 구성원에게 보일 문구: 「총무가 직접 반영」(제안).
