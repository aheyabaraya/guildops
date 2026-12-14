# Plan 25: 총무 겸 승인자 — 총무에게 승인 권한을 함께 주는 사람 단위 권한

상태: **제안 — min 채택 전, 코드 없음.** 2026-12-14 min 요청("총무 = 승인자가 가능하도록 PR 오픈만", 이어서 "DB 권한에서 둘 다 한 번에 적용"). `AGENTS.md`의 잠금 "운영자는 초안을 만들고, 다른 승인자가 승인하고…"와 D16과 부딪히므로, `AGENTS.md` 44행대로 코드를 치지 않고 아래 네 줄 보고와 플랜만 올린다. 채택("채택")되면 `wiki/decisions.md`에 새 D##로 올리고 D60대로 구현을 넘긴다.

## 네 줄 보고 (AGENTS.md 판단 기준)

1. **누가 손해를 보거나 다투나.** 승인자가 없는 작은 길드(총무 혼자 운영)는 기록·계산·초안까지만 되고 돈 반영(정산 반영·출금 확인·아이템 전달 확인·시작 잔액)이 영원히 대기한다. 반대로 한 사람이 기록과 반영을 다 하면 길드원이 그 금액을 믿을 근거(다른 사람의 확인)가 사라진다.
2. **선택지마다 위험.** (A) 기간 한정 대리 승인: 두 사람 확인은 지키지만 승인자 0명 길드는 못 푼다. (B) 길드 설정으로 그 길드의 총무 전원에게 승인 허용: 길드 단위라 총무가 여럿인 길드에서 범위가 너무 넓다. (C) **사람 단위 권한** — 특정 총무에게 승인 권한을 함께 준다: 0명 길드를 풀고 범위가 그 사람으로 좁지만, 그 사람에게는 D16의 이유(다른 사람 확인)를 내려놓는다.
3. **목적을 지키며 위험이 가장 낮은 처리.** (C). 권한은 기본 없음, 주는 사람은 서비스 관리자(총무·승인자 초대가 관리자만인 것과 같은 선). 그 사람의 자기 반영은 감사 줄과 길드원 화면 표시로 드러낸다(숨기지 않음). 권한이 없는 사람·길드는 지금과 한 글자도 다르지 않다.
4. **사람에게 올릴 보고.** min이 (C) 채택 여부, 권한을 줄 수 있는 사람(관리자만 / 길드 마스터도), 길드원 표시 문구를 정한다. 채택 전에는 운영 정책으로 잠그지 않는다.

## 목표

`memberships`에 사람 단위 권한 `can_approve boolean not null default false`를 둔다. 역할(`role`)은 지금처럼 한 사람 하나다.

- `role = 'operator'` 이고 `can_approve = true`인 사람(이하 **총무 겸 승인자**)은 총무 일을 그대로 하면서 승인자 행동도 한다.
- 두 가지가 함께 바뀌어야 실제로 된다.
  1. **승인 권한:** 승인 검사(`role = 'approver'`)를 "승인자 또는 총무 겸 승인자"로 넓힌다.
  2. **자기 초안 반영:** 작성자 ≠ 승인자 검사(`approver_must_differ`·`same_person`)를 총무 겸 승인자에게만 푼다. 권한만 주고 이 검사를 두면 다른 사람 초안만 승인할 수 있어 총무 혼자인 길드는 그대로 막힌다.
- 자기 반영(작성자 = 반영자)이 일어나면 `audit_events`에 `self_approved` 줄을 남기고, 구성원 화면의 그 줄에 「총무가 직접 반영」을 표시한다.
- 권한을 주고 거두는 것은 서비스 관리자만. 바꿀 때 감사 줄 `can_approve_changed`.
- 승인자(`approver`)의 자기 초안 승인은 지금처럼 막는다(이 권한은 총무에게만 의미가 있다).
- 화면은 새 역할 없이 총무 화면 그대로, 승인 카드와 반영 버튼만 열린다.

분배 비율은 이미 총무 단독(D95)이라 이 권한과 무관하다.

## 건드릴 곳 (지금 승인을 막는 자리)

| 자리 | 지금 검사 | 총무 겸 승인자일 때 |
|---|---|---|
| `product/db/v07/007_profiles_and_splits.sql` `approve_settlement` | 작성자 = 승인자면 `approver_must_differ` | 통과 + `self_approved` |
| `product/db/v07/025_personal_bank.sql` `confirm_withdrawal` | `bank_role` ≠ approver면 `not_approver`, 처리자 = 확인자면 `approver_must_differ` | 둘 다 통과(+ 자기면 `self_approved`) |
| 같은 파일 `confirm_item_delivery` | 같은 두 검사 | 같음 |
| 같은 파일 `decide_opening_balances` | 같은 두 검사 | 같음 |
| `product/db/v07/032_reject_draft.sql` `reject_settlement_draft` | approver만, 같은 사람이면 `same_person` | 총무 겸 승인자도 돌려보낼 수 있음 |
| `product/face/app/g/[guild]/approve/route.js` | `access.role !== "approver"`면 돌려보냄 | 세션의 `canApprove`가 참이면 진행 |
| 면 세션·`face_read` | 역할 하나 | `canApprove`(총무 겸 승인자) 한 칸 더 — 할 일에 승인 카드 노출 |
| `product/face/lib/data/bank-fixture.js`·`fixture.js` | 위와 같은 검사(픽스처) | 같은 규칙 |

새 SQL은 기존 함수를 덮어쓰는 새 번호 하나: `070_operator_can_approve.sql`. 기존 파일은 고치지 않는다(번호 순서 적용 규칙).

```sql
-- 070_operator_can_approve.sql (스니펫, 구현 때 확정)
alter table guildops_v07.memberships add column if not exists can_approve boolean not null default false;

-- 승인할 수 있는가: 승인자, 또는 승인 권한을 함께 받은 총무
create or replace function guildops_v07.can_approve(p_guild uuid, p_user uuid)
returns boolean language sql stable set search_path = guildops_v07, pg_temp as $$
  select exists (
    select 1 from memberships m
    where m.guild_id = p_guild and m.user_id = p_user
      and (m.role = 'approver' or (m.role = 'operator' and m.can_approve))
  );
$$;

-- 자기 초안을 반영해도 되는가: 총무 겸 승인자만
create or replace function guildops_v07.may_self_approve(p_guild uuid, p_user uuid)
returns boolean language sql stable set search_path = guildops_v07, pg_temp as $$
  select exists (
    select 1 from memberships m
    where m.guild_id = p_guild and m.user_id = p_user and m.role = 'operator' and m.can_approve
  );
$$;
-- 각 승인 함수: `role = 'approver'` 검사 → can_approve(...),
-- `작성자 = 승인자` 검사 → may_self_approve(...)가 거짓일 때만 거절, 참이면 audit_events('self_approved') 한 줄.
```

## 완료 조건 (고치기 전 실패해야 하는 시험)

- `product/service/test_v07_operator_can_approve_remote.py`
  - `test_default_operator_cannot_approve` — 권한 없음: 총무의 정산 반영 → `not_approver`(지금과 같음)
  - `test_approver_self_still_refused` — 승인자의 자기 출금 확인 → `approver_must_differ`(지금과 같음)
  - `test_operator_with_can_approve_self_approves` — 총무 겸 승인자가 자기 초안 반영 → `posted`, `audit_events.self_approved` 1줄
  - `test_operator_with_can_approve_approves_other` — 다른 총무의 초안 반영 → `posted`, `self_approved` 없음
  - `test_member_cannot_get_approve` — 구성원에게는 권한을 줘도 승인 거절(`role = 'operator'`만)
  - `test_permission_is_per_person` — 같은 길드의 다른 총무는 그대로
  - `test_only_admin_grants` — 총무·승인자가 권한을 바꾸면 거절
- 면: `product/face/lib/operator-can-approve.test.mjs` — 승인 라우트가 권한 없음/있음에 따라 돌려보냄·진행, 총무 겸 승인자의 할 일에 승인 카드, 구성원 내역 줄에 「총무가 직접 반영」
- `python3 check/check_pr_docs.py`, `python3 check/docgen.py --check`, `python3 check/relayout.py --check` 통과
- 같은 PR에서 `FUNCTIONAL_SPEC.md`·`REQUIREMENTS.md`·`ARCHITECTURE.md`·`DB_TENANCY_v0.7.md`(권한 칸), `wiki/decisions.md`(채택된 D##), `STATUS.md`·`NEXT.md` 갱신

## 금지 범위

- 새 역할 값을 만들지 않는다. `memberships`의 한 사람 한 역할(`unique (user_id, guild_id)`)을 바꾸지 않는다.
- 권한을 자동으로 주지 않는다(승인자 0명이라고 주지 않음). 시드·샘플 길드는 권한 없음.
- 승인자(`approver`)의 자기 승인 금지는 그대로다.
- AI(총무 AI·대화창·스크린샷 읽기)는 이 권한과 무관하게 금액 승인·반영을 하지 못한다(매핑 계약 1.0.0, D106).
- 분배 비율(D95)·시트 넣기 총무만(D100)·조회 권한(D96)을 바꾸지 않는다.
- 실제 워크북, `var/`, 스크린샷, `.env`, 토큰은 읽지 않는다.

## 열린 질문 (min)

1. (C) 사람 단위 권한을 채택하는가, 아니면 (A) 대리 승인을 먼저 하는가.
2. 권한을 줄 수 있는 사람: 서비스 관리자만(제안) / 길드 마스터도.
3. 구성원에게 보일 문구: 「총무가 직접 반영」(제안).
