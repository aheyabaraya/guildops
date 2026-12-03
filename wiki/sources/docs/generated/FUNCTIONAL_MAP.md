<!-- 생성 문서. `python3 check/docgen.py --write`로 만든다. 손으로 고치지 않는다. CI가 코드와 같은지 검사한다. -->

# 기능 지도 (생성)

지금 코드가 여는 화면·경로·작업을 코드에서 뽑았다. 설명 문장과 이유는 `wiki/sources/docs/FUNCTIONAL_SPEC.md`, 흐름은 `USER_FLOWS.md`, DB는 `DB_SCHEMA.md`.

## 영역과 역할

| 영역 | 이름 | 구성원 | 총무 | 승인자 |
| --- | --- | --- | --- | --- |
| `home` | 내 현황 | ○ | ○ | ○ |
| `guild` | 길드관리 | ○ | ○ | ○ |
| `bank` | 은행관리 | ○ | ○ | ○ |
| `memo` | 기타메모 | ○ | ○ | ○ |
| `raid` | 보상 등록 |  | ○ |  |
| `tasks` | 할 일 |  | ○ |  |
| `intake` | 시트 넣기 |  | ○ |  |
| `rules` | 길드 규칙 |  | ○ |  |
| `power` | 전투력 올리기 |  | ○ |  |
| `bid` | 입찰 | ○ | ○ | ○ |
| `approve` | 할 일 |  |  | ○ |

주 영역(모든 역할): `home`, `guild`, `bank`, `memo`

기간: `1d` 1일, `7d` 7일, `30d` 1달

## 길드관리 탭(보는 사람에 따라 이름이 다르다)

| 탭 | 구성원 | 총무 | 승인자 |
| --- | --- | --- | --- |
| `roster` | 명단 | 명단 | 명단 |
| `raids` | 참여 내역 | 명단 기록 | 명단 기록 |
| `contribution` | 기여 | 기여 | 기여 |
| `ratio` | 분배 방식 | 분배 방식 | 분배 방식 |
| `source` | 원본 보기 | 원본 보기 | 원본 보기 |

## 은행관리 탭

| 탭 | 이름 |
| --- | --- |
| `split` | 정산 내역 |
| `personal` | 개인 은행 |
| `sales` | 판매·입찰 |
| `ledger` | 입출금 |
| `support` | 지원 |
| `checks` | 검산 |
| `warehouse` | 길드창고 |

게임에 따라 `support`(히트2 없음)와 `warehouse`(히트2만)가 빠진다.

## 경로

| 경로 | 메서드 | 역할(코드) | 작업 → 역할 | 설명(파일 머리 주석) |
| --- | --- | --- | --- | --- |
| `/admin/usage` | GET | — | — | — |
| `/api/purge-images` | GET, POST | — | — | Deletes expired temporary images (D70). Only a request with the exact bearer secret from the environment does anything. The secret is read here and never stored in the repository. |
| `/g/[guild]/approve` | POST | 총무, 승인자 | — | — |
| `/g/[guild]/auctions/[id]/live` | GET | — | — | — |
| `/g/[guild]/auctions` | POST | 총무 | `attach_photo`; `cancel`; `close`; `extend`; `open` | — |
| `/g/[guild]/bank` | GET | — | — | — |
| `/g/[guild]/bids` | POST | 구성원, 총무, 승인자 | `place`; `withdraw` | 정책을 읽지 못하면 DB 기본값(participants)의 문장을 쓴다. |
| `/g/[guild]/chat` | POST | — | — | — |
| `/g/[guild]/connect` | POST | — | — | — |
| `/g/[guild]/deliveries` | POST | — | `confirm` → 승인자; `done` → 총무; `undo` → 총무 | 아이템 전달 (F3). done/undo: operator after handing the item over in game. confirm: a different approver. No ledger change. |
| `/g/[guild]/export` | GET | 구성원, 총무, 승인자 | — | CSV download (B5). Members get their own rows; operators and approvers get the guild. Five thousand rows at most; more sets X-Truncated: 1 and the screen says so. |
| `/g/[guild]/images/[id]` | GET | 구성원, 총무, 승인자 | — | 임시 사진 보기 (D70). A signed-in member only. The store decides who may see which image, and an expired or hidden image is the same 404 (no hint which one it was). |
| `/g/[guild]/intake` | GET, POST | 총무 | `commit`; `decide`; `place`; `template` | — |
| `/g/[guild]/intake/sheet-link` | POST | — | — | 시트 넣기 by Google Sheets link (D108, min 2026-12-03; SQL 068). The operator only (D100). POST JSON {url}          -> 202 {queued, job, wake} (the same answer as a file upload), or 200 {unchanged, job} POST JSON {refetch:true} -> the same, for the guild's kept link (다시 가져오기) Same origin, a session cook |
| `/g/[guild]/intake/upload` | POST | — | — | Chunked workbook upload for 시트 넣기 (052): begin, one 1 MiB piece per request, finish; the same 202 answer as the one-request upload. The operator only (D100, 2026-12-02: the approver does not upload sheets), and only the person who began an upload fills and finishes it. POST ?step=begin   JSON {name, |
| `/g/[guild]/invites` | POST | 총무 | — | 총무 초대 링크. 구성원 초대는 주인 없는 명단 캐릭터 하나를 실을 수 있다(059, D98, 비우면 나중에 연결). 관리자만 승인자·총무 초대. 본문은 lib/member-link-routes.js(invitesPost). |
| `/g/[guild]/jobs/[id]/rerun` | POST | 총무 | — | 다시 분류 (A19). Staff only. The job server answers 202 (queued), 409 (with a detail word), 404. The job server URL and token come from the environment only; they are never rendered. |
| `/g/[guild]/jobs/[id]/status` | GET | 총무, 승인자 | — | The 접수 작업 panel's light read while a job is queued or running. Staff only. It never wakes the job server (the page does that once when it opens) and carries no summary, issue or workbook text: state, step and two counters. |
| `/g/[guild]/members` | POST | 총무 | `link` → 총무; `unlink` → 총무 | 명단 › 구성원 연결(059, D98, 총무만, 감사 줄). link: 캐릭터 없는 구성원 ↔ 주인 없는 캐릭터. unlink: 확인 칸(confirm_unlink=yes) 뒤 연결 끊기. 이름으로 맞추지 않는다(D93). 본문은 lib/member-link-routes.js(membersPost). |
| `/g/[guild]/opening` | POST | — | `approve` → 승인자; `reject` → 승인자 | 시작 잔액 (sheet balances → ledger). approve/reject: an approver who did not propose it. |
| `/g/[guild]/operator-chat/api/[id]/csv` | GET | — | — | — |
| `/g/[guild]/operator-chat/api/[id]` | DELETE, GET | — | — | — |
| `/g/[guild]/operator-chat/api/[id]/turn` | POST | — | — | — |
| `/g/[guild]/operator-chat/api` | GET, POST | — | — | — |
| `/g/[guild]/operator-chat` | GET | — | — | — |
| `/g/[guild]` | GET | — | — | — |
| `/g/[guild]/raid` | GET | — | — | — |
| `/g/[guild]/ratio` | GET, POST | 총무, 승인자 | — | 분배 비율 (B ratio). The operator reviews the ratios and applies them in one press (D95: no second approver for ratios); a sheet draft records only after the work server applied it. Approvers and members never write here. The rules are in lib/ratio/handle.js (tested) and the store (SQL 041). Amounts nev |
| `/g/[guild]/reject` | POST | 승인자 | — | Rejects a draft (approver only, not the one who made it). A calc-backed draft also puts its record back. |
| `/g/[guild]/roster` | POST | — | `approve_candidate` → 총무; `approve_sheet_all` → 총무; `candidate` → 총무, 승인자; `confirm` → 총무; `record` → 총무; `reject_candidate` → 총무; `restore_candidate` → 총무; `set` → 총무 | 명단 기록 (D84 ②). - record: operator writes who was present without a reward (event + participation, no draft). - set: operator edits a draft roster; unapproved drafts are recalculated the same way. - confirm: operator locks the roster. Approval of that event's settlement needs this. - candidate: opera |
| `/g/[guild]/screenshot/confirm` | POST | 총무 | — | The engine-side reasons that mean "no engine here" keep the one-line notice; every other reason gets its own sentence. |
| `/g/[guild]/screenshot` | POST | 총무 | — | — |
| `/g/[guild]/tonight` | POST | 총무 | — | — |
| `/g/[guild]/withdrawals` | POST | — | `cancel` → 구성원, 총무, 승인자; `confirm` → 승인자; `process` → 총무; `reject` → 총무; `request` → 구성원, 총무, 승인자 | 출금 요청 (F3, D76). request/cancel: any member for their own character. process/reject: operator (after paying in game). confirm: a different approver. |
| `/health` | GET | — | — | — |
| `/invite/[token]` | GET | — | — | — |
| `/invite` | POST | — | — | — |
| `/login/discord` | GET | — | — | — |
| `/logout` | POST | — | — | — |
| `/logout-all` | POST | — | — | — |
| `/` | GET | — | — | — |
| `/try/enter` | GET, POST | — | — | — |
| `/try` | GET | — | — | — |

## 테스트 목록 (795개 이름)

테스트는 출시된 진입점을 부르고 나쁜 경우를 실패시킨다(AGENTS 완료의 정의). 이름이 곧 지키는 동작이다.

<details><summary><code>product/service/test_face_bank.py</code> · 13</summary>

- test_personal_tab_shows_own_balance_and_form
- test_withdrawal_request_over_balance_is_refused
- test_withdrawal_open_requests_reserve_balance
- test_withdrawal_process_creates_one_negative_ledger_entry
- test_withdrawal_reject_needs_reason_and_keeps_ledger
- test_withdrawal_confirm_by_approver_only
- test_member_cannot_process_or_see_others
- test_cancel_only_own_requested
- test_other_guild_cannot_touch_zeus_bank
- test_item_delivery_only_for_closed_auction_and_idempotent
- test_opening_balance_needs_different_approver
- test_tasks_area_operator_only
- test_settlements_grouped_by_week_with_kind_badge

</details>

<details><summary><code>product/service/test_face_bids.py</code> · 16</summary>

- test_member_sees_bid_form_without_operator_controls
- test_operator_sees_open_and_close
- test_operator_auction_form_is_open_and_not_mixed_with_invite_form
- test_bid_area_wrapper_is_not_a_scroll_box
- test_non_eligible_bid_is_refused
- test_ui_bid_sealed_before_close
- test_ui_closed_auction_says_why_and_drops_open_controls
- test_ui_closed_auction_skill_item_with_power
- test_ui_closed_auction_skill_item_power_but_short_balance
- test_fold375_present_in_shipped_css
- test_ui_bid_card_has_no_explanatory_text
- test_ui_raid_confirm_auto_opens_auction_for_graded_items
- test_ui_raid_confirm_does_not_open_unresolved_item
- test_ui_raid_confirm_draft_survives_auction_failure
- test_ui_bid_operator_listed_item_opens_one_auction
- test_ui_bid_member_has_no_open_controls

</details>

<details><summary><code>product/service/test_face_content_kind.py</code> · 7</summary>

- test_siege_uses_same_draft_and_approval_flow
- test_siege_author_cannot_approve
- test_siege_and_boss_use_identical_split
- test_unknown_content_kind_is_rejected
- test_member_cannot_post_siege
- test_raids_and_split_rows_show_content_kind
- test_reward_area_label_and_wizard_toggle

</details>

<details><summary><code>product/service/test_face_export.py</code> · 6</summary>

- test_export_member_only_own_rows_in_every_kind
- test_member_splits_show_only_posted_lines
- test_staff_get_the_whole_guild_with_draft_status
- test_headers_say_attachment_no_store_and_nosniff
- test_a_bad_kind_is_refused_with_a_message
- test_a_demo_or_other_guild_is_refused_without_rows

</details>

<details><summary><code>product/service/test_face_images.py</code> · 6</summary>

- test_operator_upload_shows_a_thumbnail_with_the_24_hour_note_and_no_inline_bytes
- test_operator_reads_the_kept_photo_with_private_headers
- test_member_cannot_read_raid_evidence
- test_other_guild_operator_gets_the_same_404
- test_no_session_is_refused_and_a_malformed_id_is_404
- test_purge_route_is_off_without_a_secret_and_refuses_a_wrong_bearer

</details>

<details><summary><code>product/service/test_face_intake.py</code> · 7</summary>

- test_operator_intake_screen_has_s8_copy
- test_upload_keeps_formula_text_and_commit_with_unplaced_fails
- test_csv_xls_and_oversize_never_reach_parser
- test_upload_without_session_or_role_is_401
- test_member_cannot_post_intake
- test_synthetic_guild_preview_groups_and_never_posts_amount
- test_unplaced_tabs_keep_commit_disabled

</details>

<details><summary><code>product/service/test_face_jobs.py</code> · 5</summary>

- test_member_never_sees_the_jobs_panel
- test_staff_sees_the_jobs_panel_without_job_server_details
- test_member_cannot_rerun
- test_rerun_without_a_job_server_says_so_and_links_back
- test_malformed_job_id_is_refused_before_any_call

</details>

<details><summary><code>product/service/test_face_participation.py</code> · 12</summary>

- test_member_sees_own_participation_history
- test_operator_sees_roster_names_and_form
- test_roster_record_saves_without_draft
- test_roster_record_refusals
- test_participation_without_reward_is_roster_only
- test_draft_roster_edit_then_confirm_locks
- test_roster_actions_are_operator_only
- test_new_member_needs_operator_approval
- test_manual_candidate_and_exact_name_guard
- test_reward_without_people_waits_then_reaches_another_approver
- test_custom_percent_without_people_says_no_draft
- test_manual_candidate_message_matches_roster

</details>

<details><summary><code>product/service/test_face_ratio.py</code> · 8</summary>

- test_the_preview_amount_is_never_read_from_or_put_in_the_address
- test_a_guild_without_sheet_ratios_has_a_draft_control
- test_member_cannot_propose_or_approve
- test_operator_sum_of_99_percent_is_refused_with_the_sum
- test_approver_cannot_apply_ratios
- test_ratio_tab_is_on_the_guild_area_with_the_right_parts_for_each_role
- test_sheet_default_is_for_staff_and_is_the_first_value_of_the_form
- test_propose_then_the_operator_applies_the_adjustment_alone

</details>

<details><summary><code>product/service/test_face_redirect.py</code> · 2</summary>

- test_redirect_after_post_is_same_origin_path_not_localhost
- test_refused_post_does_not_redirect_to_another_host

</details>

<details><summary><code>product/service/test_face_refusal.py</code> · 6</summary>

- test_bid_refusal_names_the_rule_and_links_back_on_the_same_origin_path
- test_bid_form_is_opted_into_the_refusal_modal
- test_correction_form_has_a_visible_optional_reason_and_no_hidden_constant
- test_correction_with_empty_reason_is_recorded_without_a_reason
- test_correction_for_a_missing_result_shows_the_reason_in_the_refusal
- test_withdrawal_reject_without_reason_names_the_gap_and_links_back

</details>

<details><summary><code>product/service/test_face_upload_queue.py</code> · 15</summary>

- test_operator_upload_queues_one_job_and_a_file_and_wakes_once
- test_approver_upload_is_403_and_stores_nothing
- test_member_upload_is_403_and_stores_nothing
- test_other_guild_operator_is_403_and_stores_nothing
- test_no_session_is_401_even_with_a_broken_body
- test_oversize_and_non_zip_are_refused_and_store_nothing
- test_second_upload_while_active_is_409
- test_wake_failure_keeps_the_job_queued
- test_panel_reads_the_jobs_status_step_and_issues
- test_panel_shows_the_stored_guide_and_an_action_for_every_open_item
- test_job_list_is_this_guilds_newest_first_and_opens_an_older_job
- test_the_lock_fetch_gets_the_result_path_and_notice_and_a_plain_form_the_303
- test_chunked_8_mb_upload_is_queued_and_stored_byte_for_byte
- test_chunked_two_guilds_at_once_are_both_queued
- test_chunked_upload_refuses_a_member_no_session_a_missing_piece_and_an_oversize_piece

</details>

<details><summary><code>product/service/test_next_face.py</code> · 73</summary>

- test_static_url_digits_are_ignored_and_payload_digits_remain
- test_entry_lists_roles_without_amounts
- test_discord_login_returns_home
- test_member_home_has_status_and_no_forms
- test_member_any_area_period_hides_operator_forms
- test_home_and_bank_do_not_share_lists
- test_guild_tabs_sort_and_missing_combat
- test_bank_tabs_and_check_copy
- test_memo_has_list_and_review_without_amounts
- test_ui_memo_rows_show_source_and_date
- test_ui_memo_grouped_by_sheet_and_folded
- test_ui_memo_id_like_title_not_shown
- test_ui_memo_no_amount_and_staff_hidden
- test_ui_power_intake_copy_trimmed
- test_period_switch_keeps_posted_chip_and_filters_rows
- test_operator_raid_records_attendance_and_shows_draft_preview
- test_reward_result_confirms_that_records_roster_inline
- test_member_tonight_post_is_refused_without_amounts
- test_unconnected_operator_sees_connect_not_tonight
- test_operator_rules_is_placeholder
- test_ui_rules_placeholder_has_no_fake_save
- test_operator_power_has_screenshot_drop
- test_operator_screenshot_read_and_confirm
- test_operator_combat_power_confirm_inserts_snapshots
- test_screenshot_pdf_is_rejected_before_read
- test_member_screenshot_post_is_refused
- test_ui_screenshot_unresolved_blocks_confirm_if_required
- test_ui_screenshot_preview_disposed
- test_ui_raid_wizard_single_drop_and_toggle
- test_ui_raid_wizard_steps_and_hidden_backend_fields
- test_ui_raid_combined_confirm_makes_one_draft
- test_ui_raid_combined_confirm_member_refused
- test_ui_raid_combined_confirm_unknown_name_not_invented
- test_ui_raid_combined_keeps_legacy_confirm
- test_ui_no_draft_for_member
- test_operator_convert_loads_a_matching_workbook_without_names
- test_live_frame_maps_areas_and_keeps_checks_off_the_ledger
- test_approver_desk_and_creator_cannot_approve
- test_ui_approval_creator_forbidden
- test_chat_refuses_approval_and_answers_from_slots
- test_ui_chat_context_and_focus
- test_other_guild_has_no_zeus_amounts
- test_server_binds_loopback_only
- test_no_session_hides_non_demo_guild
- test_demo_guild_is_readable_without_session_and_refuses_writes
- test_member_operator_posts_are_forbidden
- test_invite_is_one_time_and_sets_session_without_raw_token_in_redirect
- test_session_cookie_cannot_read_another_guild
- test_logout_revokes_session
- test_security_headers_and_period_prefetch
- test_shipped_css_uses_v07_tokens
- test_ui_tokens_and_focus_states
- test_d110_menu_invite_sheet_and_old_links
- test_ui_shell_navigation_preserves_period_and_role
- test_ui_home_missing_value_not_zero_and_no_draft
- test_ui_home_groups_bundle_metric_and_list
- test_ui_home_tabs_present_and_all_groups_rendered
- test_ui_home_member_safe_unchanged
- test_ui_roster_filter_does_not_change_values
- test_ui_source_is_read_only
- test_ui_roster_drawer_escape_returns_focus
- test_ui_bank_pending_amount_not_in_member_response
- test_ui_bank_check_not_ledger
- test_ui_unplaced_sheet_cannot_complete
- test_ui_import_preserves_source_and_denies_member
- test_admin_usage_is_404_without_session_or_guild_role
- test_admin_usage_totals_match_fixture_rows
- test_admin_usage_html_has_no_prompt_image_result
- test_admin_usage_css_has_mobile_fold
- test_double_post_opens_one_auction
- test_double_post_makes_one_withdrawal_request
- test_reward_form_key_writes_once
- test_post_forms_are_locked_by_the_shared_guard

</details>

<details><summary><code>product/face/lib/approver-upload.test.mjs</code> · 5</summary>

- fixture path: an approver is refused 403 on every upload step; the operator passes the gate
- fixture path: the one-request intake upload and the job rerun refuse the approver
- session path: an approver's begin, chunk and finish are 403 and nothing is queued
- session path: the operator's begin, chunk and finish still go through
- the approver's nav has no 시트 넣기 link; the operator's has it

</details>

<details><summary><code>product/face/lib/bank-display.test.mjs</code> · 3</summary>

- public bank rows keep provided fields and drop pending amounts
- checks rows never carry amounts even when posted
- bank totals helper does not sum supplied values

</details>

<details><summary><code>product/face/lib/bids/auto-open.test.mjs</code> · 7</summary>

- auctionArgsFromLoot maps sale to start and empty sale to 0
- shouldAutoOpenLoot only allows recorded graded items
- listedLoot hides rows that already have an auction
- ruleBadgeLabel is empty for the default rule
- autoOpenGradedLoot opens graded items once and skips unresolved
- autoOpenGradedLoot keeps going when one open fails
- a loot row's sale price, category and quantity become the auction's start, kind and count (B6-2)

</details>

<details><summary><code>product/face/lib/bids/closed-card.test.mjs</code> · 6</summary>

- a close recorded before 042 (no_bids next to a valid bid) never says 입찰이 없어
- no_bids stays when the only bid was withdrawn
- reasons attach to their bidder once each, names replace ids
- every valid bidder without power → the general-auction note
- paid line: from the bank, given back on cancel, and an old close says it was not taken
- skipped lines count each rule's skipped bidders once

</details>

<details><summary><code>product/face/lib/bids/draw-record.test.mjs</code> · 4</summary>

- an open auction never carries its seed or hash into the screen data, live payload or draw record
- the Postgres read keeps seed and hash back until closed_at is set
- a tied close publishes the seed and a recomputation that reproduces the recorded winner
- a draw record whose seed does not match its hash, or does not reproduce the winner, is not vouched for

</details>

<details><summary><code>product/face/lib/bids/eligibility.test.mjs</code> · 7</summary>

- bid_not_eligible says the guild's rule: only those who attended that reward
- the members policy gives its own sentence, not the attendance one
- no linked character says so instead of blaming attendance
- an unknown or missing policy falls back to the database default (participants)
- store: a member who was not present at the auction's event is refused with the attendance reason
- store: the members policy is what listAuctions and bidEligibility report, and the bid then goes through
- the open bid card shows the rule before the bid form, and the route passes the policy to the refusal

</details>

<details><summary><code>product/face/lib/bids/rules.test.mjs</code> · 0</summary>


</details>

<details><summary><code>product/face/lib/binding/blocks.test.mjs</code> · 6</summary>

- screenKey is area or area/tab, home when nothing is set
- blocksForScreen keeps only the blocks of that screen
- cleanBlock never passes a decision other than keep or combine, and drops odd fields
- loadBoundBlocks refuses a bad guild or role without running python
- every face guild maps to a packet folder; an unmapped guild draws nothing
- 원본 보기 lists the confirmed binding's tabs when there are no intake tabs (QA 2026-12-01 #1)

</details>

<details><summary><code>product/face/lib/binding/member-scope.test.mjs</code> · 6</summary>

- a member with a character reads that only their own rows are shown
- a member whose tables here were kept back reads why, with no table drawn
- a member without a character gets only the note, on every screen that had a table
- staff see every row and no member note
- a malformed scope reads as no character; staff (null) gets no note
- the page gate counts kept-back tables as a confirmed sheet, and the database read passes member_scope

</details>

<details><summary><code>product/face/lib/binding/member-source.test.mjs</code> · 6</summary>

- a member with own rows sees the tab as a grid with their own row, once (P0-2, D96)
- a member with no own row, or without a character, gets the note instead of the empty line
- staff get the empty line, and the operator the 시트 넣기 link, when nothing is confirmed
- the synthetic fixture binding gives a member the 051 shape (own rows and member_scope)
- a member's grid shows only their own cells and no other member (058)
- staff keep the item's cells in the 근거; own is true only when the database says so

</details>

<details><summary><code>product/face/lib/content-kind.test.mjs</code> · 6</summary>

- content kinds are exactly boss and siege (D84 one category)
- parseContentKind defaults to boss and refuses anything else
- labels come from one place
- wizard defaults to boss, switches to siege, ignores unknown
- fixture store refuses an unknown content kind before writing
- siege and boss drafts use the identical split path (no siege-only rule)

</details>

<details><summary><code>product/face/lib/data/as-user.test.mjs</code> · 3</summary>

- role, then the user id as a literal, both started before the body's statement
- a user id that is not a uuid goes as a parameter, never into the text
- a failed setup is the error the caller sees

</details>

<details><summary><code>product/face/lib/data/bank-fixture.test.mjs</code> · 7</summary>

- a member can only request from their own character and within balance
- open requests reserve the balance
- processing writes exactly one negative withdrawal ledger row; only the operator processes
- confirmation is by an approver who did not process it
- rejection needs a reason and leaves the ledger untouched
- opening balances: proposer cannot approve, one batch per guild
- member split results and ledger rows each carry a date, never blank

</details>

<details><summary><code>product/face/lib/data/bids-close.test.mjs</code> · 11</summary>

- run 4: skill item, no combat power, balance short → 미거래 for balance, never 입찰이 없어
- one valid bid with enough balance wins at max(own min, start)
- tie on max → public draw at the tied max, with the draw record
- priority kind with combat power: highest power wins at the start price
- priority kind without any combat power falls to the general auction and says so
- no bids → 미거래 with 입찰이 없어
- closed auction: extend and bid are refused, close again changes nothing
- D99 priority winner below the start price is skipped; the next by power pays from the bank
- D99 priority: nobody with power can pay → no_payable, nothing taken from any bank
- D99 ordinary auction: B11 as before, the winner pays their own price, and a second auction sees it
- D99 cancelling an award gives the price back once

</details>

<details><summary><code>product/face/lib/data/bids-postgres.test.mjs</code> · 4</summary>

- manual open with the fixture's made-up event id uses the guild's latest event, not the uuid cast of it
- manual open with no event id also takes the latest event
- a real event id is used as given and the events table is not read
- a guild with no event at all is refused with a sentence the operator can read, and opens nothing

</details>

<details><summary><code>product/face/lib/data/derived-flow.live.test.mjs</code> · 1</summary>

- derived total: record, operator apply (lift then apply), ledger, bank, CSV, cut change, reject, bad cases

</details>

<details><summary><code>product/face/lib/data/excluded-names.live.test.mjs</code> · 1</summary>

- an excluded sheet name stays out of the next upload until the operator puts it back

</details>

<details><summary><code>product/face/lib/data/face-read.test.mjs</code> · 11</summary>

- fixture faceRead payloads for every area/tab match the contract
- member payload has no settlement_lines, draft fields, or non-posted amounts
- fail payloads 401/404 still match the contract
- postgres faceRead issues exactly one statement and does not begin a transaction
- operator faceRead is still one postgres statement and carries staff pending runs
- Server-Timing formatter prints db duration and statement count
- D84: raids rows, split rows, and pending runs carry content_kind
- D84: a raids row without content_kind fails the contract
- fixture money figures are read from the ledger and move when a run is posted
- a withdrawal lowers the balance chip but not the posted share
- fixture member reads: no other character's name outside 명단, staff still see the guild

</details>

<details><summary><code>product/face/lib/data/fixture.test.mjs</code> · 4</summary>

- fixture store keeps memberships and demo guild
- usage totals match the fixture rows for the period
- only the synthetic admin isAdmin and guild roles are not
- member cannot pass operator role check

</details>

<details><summary><code>product/face/lib/data/images.test.mjs</code> · 8</summary>

- only the operator saves, and only raid_evidence, PNG/JPEG/WebP, up to 2 MB
- a member or an other-guild operator cannot read raid evidence; the operator and approver can
- an expired image is refused for everyone, the same as a missing one
- purge removes only the expired rows and returns how many
- an attached item photo is readable by a member of the guild and outlives the auction by 24 hours
- an image is only shown when it really is a PNG, JPEG or WebP: SVG, GIF and text are refused
- an attached item photo shows on the auction for members; the picker lists kept read photos to staff only
- an expired read photo cannot be attached to an auction

</details>

<details><summary><code>product/face/lib/data/ingest-postgres.test.mjs</code> · 4</summary>

- an upload is queued for the configured runner, as the fourth argument
- without an explicit runner the environment decides (GUILDOPS_JOB_RUNNER, Vercel default modal)
- a configured runner that is not a runner name queues nothing (no job any server could take)
- the panel's status poll is one row of this guild's job, and an id that is not a uuid never reaches SQL

</details>

<details><summary><code>product/face/lib/data/ingest-upload.live.test.mjs</code> · 6</summary>

- an 8 MB synthetic workbook goes in as 1 MiB pieces and is stored byte for byte, queued for the runner
- two guilds uploading at the same moment are both queued
- a missing piece or a corrupt piece is refused at finish and nothing is queued
- a member and the approver (D100, 063) are refused at begin; nobody else can fill or finish someone's upload
- a zip bomb in the last pieces is refused at finish and the staged upload is dropped
- an expired staged upload is refused and cleared by the job server's housekeeping

</details>

<details><summary><code>product/face/lib/data/invite-character.live.test.mjs</code> · 6</summary>

- an invite made through the route with a character links the joining member to it
- 나중에 연결: an invite with no character makes a member with no character (the note stays)
- a character of another guild or one already owned is refused when the invite is made
- redemption refuses when the character got an owner meanwhile, and nothing is taken over
- the operator links and unlinks a member on 명단 (audited); unlink needs the confirm box
- an approver or member cannot link or unlink, through the route or the database

</details>

<details><summary><code>product/face/lib/data/live-payload.test.mjs</code> · 1</summary>

- live memo notes carry date and source without amount

</details>

<details><summary><code>product/face/lib/data/member-privacy.live.test.mjs</code> · 6</summary>

- member: no other character's name on any main area or tab (명단 aside)
- member: 기여 is the member's own character only
- member: 입출금 and 지원 carry only the member's own ledger lines
- member: 명단 still lists the whole roster
- operator and approver still see every character on 기여, 입출금 and 지원
- a member without a character gets no 기여 rows and no ledger lines

</details>

<details><summary><code>product/face/lib/data/postgres-calc.live.test.mjs</code> · 4</summary>

- a calc draft from the Postgres path has the present members as lines and nobody else
- a roster change the engine cannot take is refused; the Postgres draft and its lines stay as they were
- the Postgres reject follows the rules: approver only, a reason, and a draft only
- the Postgres reject of a calc draft runs the calc undo: the restore goes out, and a failed undo rolls the reject back

</details>

<details><summary><code>product/face/lib/data/postgres-reject-calc.test.mjs</code> · 3</summary>

- rejecting a calc draft puts its record back through the engine with the stored restore token
- a draft that was not made by the calc is rejected without touching the engine
- when the engine cannot put the record back, nothing is rejected: the whole transaction rolls back

</details>

<details><summary><code>product/face/lib/data/postgres-whole-shares.test.mjs</code> · 5</summary>

- engine lines with fractions make a draft: each line floored to a whole unit, the rest to the guild remainder
- uneven fractions: every line is floored, never rounded up, and the sum stays exact
- float noise from the engine is not a fraction: 33.99999999999999 is 34, not 33
- a budget that is not a whole unit is still refused with amount_not_whole and no draft
- the fixture store (local screen) follows the same rule

</details>

<details><summary><code>product/face/lib/data/postgres.test.mjs</code> · 4</summary>

- every postgres transaction sets local role guildops_app before app.user_id
- postgres store exposes admin usage methods
- postgres store calls invoker split functions
- session and invite steps call definer functions and skip table grants

</details>

<details><summary><code>product/face/lib/data/ratio-draft.live.test.mjs</code> · 2</summary>

- draft -> author refused -> other approver -> the next reward draft uses the approved method
- approved template weights: split_template_weights gives the participation/power shares of the pot (043)

</details>

<details><summary><code>product/face/lib/data/ratio-reward.live.test.mjs</code> · 4</summary>

- approve 60/40 -> weighted draft with ratio version 1 -> approve -> ledger -> member share and label
- an equal-split reward stays 엔빵 after 60/40 is approved
- missing combat power: no draft, never 0, the reward waits; power added -> roster save makes it
- 참여·전투력 비율 without approved weights is refused and writes nothing

</details>

<details><summary><code>product/face/lib/data/ratio.test.mjs</code> · 8</summary>

- the seeded synthetic version is approved, with w1 and w2 at 50 and one formula literal
- only the operator proposes; a member is refused
- a bad case: 99% is refused with pct_not_100, a fixed row cannot move, 150% is refused
- one draft at a time; the approved version changes only after a different approver approves
- members read the approved version without source cells; staff see sources, the draft and history
- an approval supersedes the old version and keeps it in history
- a member cannot approve, and the sheet default reaches staff only
- the Postgres ratio store names the SQL refusal code that asUser leaves generic

</details>

<details><summary><code>product/face/lib/data/reward-roster.live.test.mjs</code> · 3</summary>

- a reward with no one checked waits for the roster, then reaches a different approver and the ledger
- custom percent with no one checked keeps no terms and makes no draft
- reward terms take only the methods that follow from the roster

</details>

<details><summary><code>product/face/lib/data/session.test.mjs</code> · 12</summary>

- raw invite and session tokens are stored only as hashes
- expired or revoked session is the same as no session
- member of guild A cannot read guild B
- invite redeemed twice is refused and expired invite is refused
- production mode ignores ?role=operator
- demo guild is readable without a session and writes are refused
- guild roles and missing session cannot open admin usage
- production mode ignores ?admin=1
- no session on a non-demo guild is 401
- production cookie options stay secure even with GUILDOPS_FACE_DEV_ROLE=1
- same-origin CSRF: Origin null from a no-referrer page passes only with Sec-Fetch-Site same-origin
- same-origin CSRF accepts matching Origin and rejects a different host

</details>

<details><summary><code>product/face/lib/data/sheet-binding.live.test.mjs</code> · 1</summary>

- a confirmed upload fills a fresh guild's screens, and only the operator turns its names into characters

</details>

<details><summary><code>product/face/lib/data/sheet-calc.test.mjs</code> · 7</summary>

- with the engine on, a sheet-formula draft takes the engine's amounts and the remainder is what it does not give
- an engine refusal keeps the attendance, makes no draft, and says why
- without the engine, a sheet-formula record makes no draft and no equal split is used in its place
- an engine that is down gives engine_unavailable and no draft
- an equal split never calls the engine
- a rejected engine draft puts its record back through the engine
- a derived group with no sale total is refused with its reason, not taken as a roster-only record

</details>

<details><summary><code>product/face/lib/data/showcase.live.test.mjs</code> · 4</summary>

- the app role cannot set the showcase flag, and the owner cannot set it on any guild but g-showcase
- a showcase session reaches g-showcase only; per-IP and per-day caps refuse the next one
- the model-call counter counts the showcase only and refuses the N+1th call of the day
- no invite into the showcase; reset empties g-showcase only and keeps its three users

</details>

<details><summary><code>product/face/lib/data/splits.test.mjs</code> · 6</summary>

- 100 among 3 equal is 33 each and guild remainder 1
- power split with a missing power raises missing_power
- custom pct summing 99 raises pct_not_100
- unknown sheet formula raises formula_unresolved
- weighted participation and power uses input-cell weights
- power split floors shares and leaves guild remainder

</details>

<details><summary><code>product/face/lib/data/sql-literal.test.mjs</code> · 2</summary>

- good values become quoted literals with nothing else in them
- a quote, a backslash, a semicolon or anything outside the set is refused, never escaped

</details>

<details><summary><code>product/face/lib/data/staff.test.mjs</code> · 2</summary>

- face_read state maps to the approve view: pending is a draft, calculated is approved
- the Postgres store supplies the staff roster and the latest split; members get neither

</details>

<details><summary><code>product/face/lib/data/upload-batch.live.test.mjs</code> · 5</summary>

- a one-piece file is queued in one batch for the session's operator, stored byte for byte
- pieces go in with the session's hash and are stored byte for byte; the approver cannot touch it (D100, 063)
- no session, a revoked session, a member, a demo guild and another guild's staff are refused; nothing is kept
- a zip bomb in the tail is refused at finish, the staged upload is dropped, nothing is queued
- store reads through asUser still see the session's rows after the setup is pipelined

</details>

<details><summary><code>product/face/lib/data/upload-batch.test.mjs</code> · 5</summary>

- a piece is one batch: role, the session's user, then the step with the staff check as the actor
- a guild name or upload id outside the literal sets never reaches SQL
- the function's actor refusal becomes no_session or not_member from one more read; other refusals stay
- finish reads the tail, then queues; a refused zip drops the upload and never finishes
- a one-piece file is one batch through the 044 queue function, base64 decoded in SQL

</details>

<details><summary><code>product/face/lib/data/write-once.live.test.mjs</code> · 3</summary>

- two presses at once open one auction, and a new item opens a second
- two withdrawal presses at once make one request; after cancelling, a new one
- a reward form key claims once, even when both presses arrive together

</details>

<details><summary><code>product/face/lib/data/write-once.test.mjs</code> · 5</summary>

- a double open of the same item, kind and qty makes one auction
- a different qty, kind or item is a new auction
- the repeat guard only matches an auction that is still open
- a double withdrawal request makes one request
- a reward form key is claimed once; a release lets the same press go again

</details>

<details><summary><code>product/face/lib/display.test.mjs</code> · 3</summary>

- member memo list hides staff notes and keeps public titles
- memo body and review source render only when supplied
- memoTitle keeps Korean and mixed time text, hides id-like tokens

</details>

<details><summary><code>product/face/lib/excluded-names.test.mjs</code> · 7</summary>

- the operator sees 제외한 이름 N folded under the sheet names, each with 다시 후보로 back to 명단
- only excluded names: the section stays, without 모두 추가
- an approver or member never sees the excluded names or the restore button
- 명단 기록 (not the sheet list) has no excluded list
- the route lets only the operator restore; the page loads the list for the operator only
- fixture store: an excluded sheet name is listed once and 다시 후보로 makes it pending, never a character
- an excluded name is left out of the power column's unmatched list on 명단

</details>

<details><summary><code>product/face/lib/export/csv.test.mjs</code> · 6</summary>

- quotes commas, quotes and line breaks per RFC 4180 and uses CRLF with a BOM
- every formula start is neutralized with a leading apostrophe
- a text cell with an injected start is quoted after neutralizing
- num columns keep whole numbers, negatives stay numeric and unquoted, anything else is blank
- the file name is ASCII and carries the guild, kind and UTC date
- only the four export kinds exist and each has a Korean header

</details>

<details><summary><code>product/face/lib/fresh-banner.test.mjs</code> · 3</summary>

- the whole banner line is one link to 시트 넣기, not just the two words
- the banner keeps its id, and the link is a plain anchor (keyboard reachable, no tabindex trap)
- without a link (the approver) the banner says the operator puts the sheet in, and has no link

</details>

<details><summary><code>product/face/lib/fresh-guild-staff.test.mjs</code> · 4</summary>

- an operator or approver of a guild with no sheet gets the page
- a member of a guild with no sheet still gets the empty notice
- a guild with confirmed sheet results or a LIVE frame is ready for everyone
- the shell uses the gate and points a fresh guild's staff to 시트 넣기

</details>

<details><summary><code>product/face/lib/games/week.test.mjs</code> · 6</summary>

- no reset value falls back to Monday 00:00 KST and is unverified
- boundary just before and just after a synthetic Thursday 05:00 reset
- the same moment lands in different weeks for different game resets
- groupByWeek orders weeks newest first and keeps rows
- game resets stay null until confirmed
- the unverified-reset note says plainly what is unknown and what is assumed

</details>

<details><summary><code>product/face/lib/hardening.test.mjs</code> · 8</summary>

- GET /invite does not redeem and HTML has no token; POST needs the invite cookie
- next headers include CSP frame-ancestors none, nosniff, Permissions-Policy, HSTS
- operator invite form has no staff roles; admin form does
- intake action with another guild's intake_id is not found
- connect is 404 on Vercel and spawned env has no unexpected keys
- operator extras map pending runs from payload.staff
- payload cache skips errors and staff payloads
- a png-named jpeg file is stored as jpeg

</details>

<details><summary><code>product/face/lib/home-groups.test.mjs</code> · 4</summary>

- splitVisibleRows with no rows leaves rest empty
- splitVisibleRows at or below the limit leaves rest empty
- splitVisibleRows above the limit keeps the extra rows in rest
- splitVisibleRows does not mutate the original rows

</details>

<details><summary><code>product/face/lib/intake/calc_graph.test.mjs</code> · 10</summary>

- vector roles and areas match for the synthetic guild workbook
- no-formula unknown tabs stay unplaced
- a result tab is never placed on bank ledger
- a tab referenced by formulas is not classified none
- python and js agree on every vector
- quoted unquoted escaped indirect and external refs
- buildCalcGraph records edges flags and cell counts
- 73 real structure tabs match expected roles and areas
- python and js agree on all 73 real tabs
- exceljs synthetic workbook round-trip keeps calc roles

</details>

<details><summary><code>product/face/lib/intake/classify.test.mjs</code> · 3</summary>

- classifyTabs keeps unknown unplaced and does not pick source
- sheet merge names land in the document areas
- python classify_any and js classifyTabs agree on sheet merge plus unknowns

</details>

<details><summary><code>product/face/lib/intake/parse.test.mjs</code> · 8</summary>

- csv xls and oversized uploads are rejected before parse
- parseWorkbook keeps cached values and formula text
- fixture stores parsed cells and refuses unplaced commit and silent roster
- zip with a 1GB declared entry is rejected before exceljs load
- a 6000-row sheet is stored at 5000 rows and marked truncated
- a queued workbook with one 57MB sheet passes; the in-Node limits still refuse it
- the queue path still refuses a 1GB declared entry and a 100x+ ratio
- a chunked upload's zip check reads the central directory from the last pieces only (052)

</details>

<details><summary><code>product/face/lib/intake/sheet-link.test.mjs</code> · 9</summary>

- a Google Sheets link gives its id and a link without gid/usp; anything else is null
- non-Google, malformed and other-host links are refused before anything is sent
- an approver or a member cannot use it, and a cross-site post is refused
- the operator's link goes to the job server without gid/usp, with the token, and the job is woken
- 다시 가져오기 sends refetch and no link, even if the request carries one
- the same content again answers unchanged and wakes nothing
- a private sheet becomes the share sentence; other refusals keep their meaning
- no job server: 409 intake_sheet_link_off after the role check (the file upload still works)
- the panel: the link field is the main input, the file upload is folded under 파일로 올리기, 다시 가져오기 needs a kept link

</details>

<details><summary><code>product/face/lib/intake-area-approver.test.mjs</code> · 5</summary>

- an approver who opens ?area=intake is sent to 내 현황, not the upload screen
- the operator still gets it and a member is still sent home
- only the operator's nav lists 시트 넣기, and its link resolves to the screen it names
- the approver keeps the read-only areas
- the nav and the resolver agree: an area listed for a role resolves to itself

</details>

<details><summary><code>product/face/lib/invite-used.test.mjs</code> · 4</summary>

- an unrelated database failure still throws (only the invite refusals become answers)
- pressing join on a used invite shows 이미 쓴 초대예요 with a way back, status 409, never 500
- fixture store: a second redeem of the same invite is the same page (409), and the first one still works
- pressing twice: the second press has no invite cookie any more and still gets a page with a way back

</details>

<details><summary><code>product/face/lib/jobs/actions.test.mjs</code> · 10</summary>

- every catalog kind has a plain sentence
- an open item never comes without an action, for every kind, job status and job server state
- an unknown kind is open with the upload action, not dropped
- the walkthrough job: a changed tab in a confirmed job is done, named, and opens the source view
- a changed tab opens the screen it went to; without that screen, the original view
- rerun only through the A19 route and only when the contract allows it
- ratio issues link to the ratio tab; nothing in an action approves an amount
- an unfinished job has no items
- the guide stored in the job row reaches the panel; a row without one is no guide
- decisions read as proposal, then review changes, then the confirmed binding

</details>

<details><summary><code>product/face/lib/jobs/binding-store-failed.test.mjs</code> · 4</summary>

- a confirmed job whose store failed is not a plain 확정됨: one open item says the screens were not filled
- a stored binding (or a job that stored nothing) keeps the plain state and adds no item
- 064: the same file again after a failed store says whether the retry filled the screens
- a malformed stored code is not shown, the item still is

</details>

<details><summary><code>product/face/lib/jobs/db-view.test.mjs</code> · 10</summary>

- rerun only for needs_review with classification_failed or model_failed
- failed has no rerun
- queued and running show the step and are unfinished
- issue lines keep addresses and the catalog sentence, gates come from the summary
- the panel names the server a job was sent to and the one that ran it (044, #61)
- only a uuid picks a job; anything else means the newest
- the job list keeps order, marks the open job, and says when and where each ran
- a running job shows the server it runs on and how long the current step has run
- the job list shows 돌리는 곳 for a running job, not 돌린 곳 -
- a running step shows seconds under a minute, never 방금 시작

</details>

<details><summary><code>product/face/lib/jobs/intake-line-live.test.mjs</code> · 6</summary>

- a running job's visible line names the current step and the seconds on it
- a running job whose first step is not written yet says it is starting, with seconds
- a queued job's visible line says it waits for the job server, with the seconds waited
- a finished job draws no live line
- the clock moves: the same job read a second later reads one second more, and a poll's step replaces the first paint's
- the 시트 넣기 screen hands the line its guild and role (the status read is polled with them)

</details>

<details><summary><code>product/face/lib/jobs/live-poll.test.mjs</code> · 13</summary>

- a queued page that reads 'running' must reload its data; the same status must not
- the wait backs off while nothing changes, caps, and starts over on a change
- the panel line shows the wait or the step with seconds, not a frozen sentence
- a running step that stood still past the stale window says it is taking longer than usual, not a frozen counter
- the poll address is this guild's job status read
- a queued job that the server took reloads the page by itself (no manual reload)
- while nothing changes the polls get slower; a failed read does not reload and keeps polling
- a hidden tab reads nothing; showing it reads at once; stop() ends it
- a finished job stops the loop after the reload
- the status read carries state, step and counters only (no summary, no issues)
- the status answer is staff-only data of this guild's job: bad id, no reader, other guild's id
- a queued job's panel counts the wait and says it updates by itself
- a finished job's panel has no live line

</details>

<details><summary><code>product/face/lib/jobs/panel-counts.test.mjs</code> · 3</summary>

- the header no longer calls every recorded line an error: it says 기록 N줄 and splits them like the body
- header counts equal the body's group counts for every mix of states
- a job still running or with no lines says nothing about lines

</details>

<details><summary><code>product/face/lib/jobs/ratio-note.test.mjs</code> · 6</summary>

- before the operator applies the ratio, the item says it is not applied and links to 분배 비율
- after the operator applied the ratio, the item says so and no longer says it is waiting
- when the state is not known the item claims neither
- the item and 분배 비율 say the same fact in the same words, once, and point to each other
- the header count line is the same whatever the ratio state
- ratioAppliedOf: the sheet's own version is not 'applied'; a later approved version is

</details>

<details><summary><code>product/face/lib/jobs/rerun.test.mjs</code> · 3</summary>

- the button needs review, a job id and the rerun flag from the view
- 409 detail words become sentences; unknown details get the general sentence
- 404 asks for a reload; 503 and an unknown status say the job server is not reachable or failed

</details>

<details><summary><code>product/face/lib/jobs/running-panel.test.mjs</code> · 1</summary>

- the 접수 작업 panel of a running job names the runner and the step's elapsed time

</details>

<details><summary><code>product/face/lib/jobs/wake-soon.test.mjs</code> · 3</summary>

- a server that drains (answers late) gives pending at once, and the wake goes on after the answer
- a server that answers within the budget gives sent; no job server gives off
- a defer that cannot run here (outside a request) still answers

</details>

<details><summary><code>product/face/lib/jobs/wake.test.mjs</code> · 6</summary>

- off without url or token, and nothing is called
- sent on 202, with the token header and POST /jobs/wake
- failed on 401/500 and on connection error
- pending on timeout (cold start or a drain in progress)
- every wake answer says the job stays queued, none says it ran
- the runner a job is queued for: GUILDOPS_JOB_RUNNER, else modal on Vercel and local elsewhere (044)

</details>

<details><summary><code>product/face/lib/labels.test.mjs</code> · 4</summary>

- every known id has a Korean label and an unknown id reads 기타, never itself
- 내 현황 with live-shaped rows prints Korean for ledger kinds and item states
- roster checkboxes are named by the character, and an id never becomes the name
- every checkbox in the screens has an aria-label (source guard)

</details>

<details><summary><code>product/face/lib/member-link.test.mjs</code> · 9</summary>

- the invite form lists only characters with no owner, plus 나중에 연결
- the character select is for member invites only: no list, no select; admin's staff roles hide it
- a long list gets a search box; a short one does not
- the page gives the lists to the operator only
- route: an invite with a free character links the joining member; owned or other-guild characters are refused
- redeem refuses when the invite's character got an owner meanwhile
- route: an operator-made staff invite ignores a character; approver and member cannot link
- 명단 › 구성원 연결: operator only; lists members without a character and the free characters
- the shipped route files are these handlers

</details>

<details><summary><code>product/face/lib/number-format.test.mjs</code> · 5</summary>

- formatNumber groups thousands
- formatNumber shows negatives with the minus sign and zero without a sign
- formatNumber keeps bigint strings exact and leaves non-numbers alone
- formatSigned adds + to positive amounts only
- figureMinor is unchanged (screens move to formatNumber as they are restyled)

</details>

<details><summary><code>product/face/lib/participation.test.mjs</code> · 6</summary>

- ratioText shows n/of and never invents a zero
- participation tab is 명단 기록 for staff and 참여 내역 for members
- roster-only: no items and no sale means no draft
- member reads own attendance and counts, never other names
- operator reads the roster names per event
- a roster-only record shows in 명단 기록 and makes no draft

</details>

<details><summary><code>product/face/lib/plan20b.test.mjs</code> · 6</summary>

- vercel.json pins functions to sin1 and keeps nextjs
- area nav and tabs use next/link with data-nav markers
- period and tab links disable prefetch; area links do not force true
- write routes call revalidateTag via invalidateGuild
- auction live route sends Cache-Control no-store and is force-dynamic
- router cache staleTimes and authenticated HTML headers are set

</details>

<details><summary><code>product/face/lib/power-column-note.test.mjs</code> · 3</summary>

- QA 2026-12-01 #5: no power column in the confirmed sheet -> one sentence; operator gets the photo link
- the fixture store answers members of the guild only
- an empty power column reads the same on 명단, its rows and the intake item

</details>

<details><summary><code>product/face/lib/raid-wizard.test.mjs</code> · 6</summary>

- mergeReads uses the toggle kind and accumulates the same kind
- mergeReads keeps participation and item reads independent of response.kind
- unknown names stay unknown and are not invented in confirm fields
- canAdvance enables next when a read exists or reading is off
- toConfirmFields ships row_kind and sale_minor and skips empty participation
- wizard client reads json over fetch and does not keep a photo preview

</details>

<details><summary><code>product/face/lib/ratio/approve-flow.test.mjs</code> · 8</summary>

- the press says what is happening, with the seconds
- an answer is shown without a reload: applied, refused with the reason, or lost
- the default timer works with this-sensitive timers (the browser's 'Illegal invocation')
- the state read decides, not the page the browser loaded
- the tab remembers a sent approval for a while; no storage is fine
- a draft whose ratios the work server already has reads as applied on the server
- pressing again after a lost answer records the version without recalculating the sheet
- QA 2026-12-01 #4: after the server applied, the state read says so; after the operator's record the draft is gone

</details>

<details><summary><code>product/face/lib/ratio/approve.test.mjs</code> · 10</summary>

- D95: the operator alone asks the lift (actor and approved_by) and the apply, in that order
- a derived number already lifted is not lifted again; apply still runs
- a policy with no derived ratio asks for no lift at all
- bad case: without a known operator nothing is asked of the server
- bad case: when the lift is refused, apply is never called
- bad case: a key that belongs to another guild is refused by the lift, and apply is never called
- a failed apply after a good lift is reported at the apply stage, with the lift already on the server
- bad case: a sheet job of the guild running on the work server (409, 064) says to try after the analysis
- the server off, unreachable, or without a policy file refuses before any change
- lift and apply wait up to two minutes; the read stays short

</details>

<details><summary><code>product/face/lib/ratio/draft.test.mjs</code> · 7</summary>

- bad case: a guild without sheet ratios gets a draft control from its default method
- the template starts from the approved template method and weights
- a server that cannot be reached does not let a template quietly replace possible sheet ratios
- a sheet guild starts from the sheet default values; a fixed row says why it cannot move
- bad case: weights that do not sum to 100 are refused before the store
- sheetRowWhy: only adjustable, non-derived, non-cut rows are editable
- bad case: the preview amount never goes into the address

</details>

<details><summary><code>product/face/lib/ratio/handle.test.mjs</code> · 8</summary>

- bad case: a guild without sheet ratios can start a draft (template), and only the operator can
- bad case: weights that do not sum to 100 are refused, and nothing is stored
- D95: the operator applies ratios alone (own draft); approvers and members cannot apply
- D95 leaves money alone: after the operator applies a ratio alone, a settlement still needs another approver
- operator applies -> the next reward draft starts from the applied method
- an applied template weights version keeps its weights as params for the next draft
- a sheet draft is applied on the work server before the version is recorded; a refusal records nothing
- a first sheet draft starts from the work server's sheet values, read on the server

</details>

<details><summary><code>product/face/lib/ratio/reward.test.mjs</code> · 5</summary>

- approved template weights exist only for an approved template sheet_formula version
- the reward form starts on 참여·전투력 비율 only while weights are approved
- a run says its method and ratio version, never a raw id
- weighted split: shares of the pot, remainder apart, missing power refused
- the 정산 상세 drawer names the method (참여·전투력 비율), not the raw id

</details>

<details><summary><code>product/face/lib/ratio/shares.test.mjs</code> · 4</summary>

- percent input accepts whole numbers 0..100 only
- a sum of 99 is refused with pct_not_100 (bad case); a fixed formula row has no pct and is not counted
- money per ratio row is the budget times pct, and the remainder stays with the guild
- a member sees the approved version without source cells, never a draft or history

</details>

<details><summary><code>product/face/lib/ratio/work-server.test.mjs</code> · 8</summary>

- the sheet default comes from GET /policy/{guild} with the token in a header and the guild name encoded
- with the server off (no URL or token) the default is the store's first version and no request is sent
- a 404 from the server (no policy file) falls back to the store's first version and says so
- a network failure or a server error counts as unavailable, not as a policy
- with the server up, the default takes the server's percents and keeps the store's version for the adjusted check
- with no store version and a server policy, the default has no version number
- members never trigger the server read, and the view keeps its own data
- mapServerRatios keeps formula numbers (pct null), drops rows without a key or with a non-numeric pct

</details>

<details><summary><code>product/face/lib/ratio-reward-flow.test.mjs</code> · 5</summary>

- an approved 60/40 is the reward form's default method and splits the new draft by the weights
- an equal-split reward stays equal after 60/40 is approved, and says 엔빵
- missing combat power is never 0: no draft, the reward waits, the answer names who; power added -> draft
- 참여·전투력 비율 without approved weights is refused before anything is written
- a ratio draft remade by a roster save takes the version approved now and records it

</details>

<details><summary><code>product/face/lib/record/engine-client.test.mjs</code> · 9</summary>

- no URL or token: no call is made and the engine is off
- a 404 from the server (endpoint not there yet) is engine_missing, not an empty success
- bad case: a 409 (a sheet job of the guild runs on the work server, 064) is job_running, never a draft
- a network failure is engine_unavailable
- ok answer maps lines, totals, remainder, sum check, and the restore token
- ok false is unresolved with the server's reasons; nothing is treated as a draft
- restore posts the token and reports failure as not ok
- the layout list maps groups and the default group; 404 is no_layout
- the derived fields of a layout group are mapped; a derived engine answer is passed on

</details>

<details><summary><code>product/face/lib/record/engine-reasons.test.mjs</code> · 4</summary>

- every derived refusal reason from the work server has a Korean sentence
- an unknown reason falls back to the one sentence that says nothing was written
- the rate reasons and the amount reason are Korean sentences that tell the person to check the sheet, never a bare code
- an issue code from the work server reads as a sentence; an unknown code keeps the server's own message

</details>

<details><summary><code>product/face/lib/record/engine-record.test.mjs</code> · 11</summary>

- no layout is unresolved: no draft is made
- budget_marks: the sale and the marks of the present members, with the group id
- budget_marks without a sale or with a member the layout lacks is refused
- rate_rows: only the typed values, no budget and no marks
- rate_rows: a field the layout lacks, a bad number, or no value is refused
- the group: the chosen one, else the default, else the only one; several and none chosen is ambiguous
- valuesFromForm keeps only value: entries
- a derived group takes the sale total as the record's total and the typed values; no budget
- a derived group without a sale total, or with a bad one, is refused
- a fixed group takes no total at all, even when a sale amount is on the form
- a drifted group takes no record: the relation broke on the last upload, so the sale total waits for the sheet check

</details>

<details><summary><code>product/face/lib/redirect.test.mjs</code> · 2</summary>

- redirectFace answers with a same-origin path, never an absolute localhost URL
- redirectFace drops empty params and keeps the role/area/notice query

</details>

<details><summary><code>product/face/lib/refusal.test.mjs</code> · 6</summary>

- refusalMessage reads the sentence from a 403 denied page
- refusalMessage reads a 400 bad-request page and decodes escaped text
- a page without a refusal gives null, so the modal does not open
- refusal statuses open the modal; a redirect or an unexpected server error does not
- the no-JS back link stays on the same-origin path and the message is still first
- bid rule codes map to a reason the member can act on, unknown codes keep the fallback

</details>

<details><summary><code>product/face/lib/reward-roster-flow.test.mjs</code> · 7</summary>

- a reward with no one checked makes no draft, keeps its terms, and is not 'calculated'
- confirming a reward's empty roster is refused; nothing is locked
- roster save -> draft from the terms -> confirm -> other approver's queue -> approve -> ledger
- a rejected draft leaves 반영 대기 (same rows as SQL face_read)
- custom percent and sheet formula with no one checked make nothing and say so
- a manual candidate joins the guild roster only; the record's attendance does not change
- a candidate read on the record joins its attendance, and the waiting reward becomes a draft

</details>

<details><summary><code>product/face/lib/roster-filter.test.mjs</code> · 3</summary>

- public roster rows keep provided fields and drop extras
- roster filter does not change values and empty query restores the list
- missing combat stays unlinked and class choices come from current rows

</details>

<details><summary><code>product/face/lib/roster-mobile.test.mjs</code> · 1</summary>

- at phone width the roster table wraps inside the screen instead of being cut

</details>

<details><summary><code>product/face/lib/roster-power.test.mjs</code> · 5</summary>

- each roster power says where it came from: sheet tab!cell (header) or a screenshot
- a blank sheet cell stays missing with its reason, never shown as 0
- a row without a recorded source gets no made-up source
- sheet names that match no character are listed for staff, never as a power
- fixture store answers the same shape for its guild only

</details>

<details><summary><code>product/face/lib/roster-states.test.mjs</code> · 6</summary>

- a draft roster blocks approval; confirming the roster allows it
- editing a draft roster recalculates the unapproved draft with the same method and budget
- a confirmed roster is locked
- roster edits refuse unknown or other-guild characters and empty rosters
- a new member enters only by operator approval, exact names only
- a rejected candidate never becomes a character

</details>

<details><summary><code>product/face/lib/runtime-json-traced.test.mjs</code> · 4</summary>

- shipped face code never requires a JSON file at runtime
- shipped face code never reads repo files (packs, schemas) from disk at runtime
- the read check catches the old profile.js pattern
- the operator chat's boundary and vectors load (static JSON imports)

</details>

<details><summary><code>product/face/lib/screenshot/confirm.test.mjs</code> · 14</summary>

- rowsFromForm keeps row_kind and sale_minor
- raid confirm makes one draft from participation and loot rows
- raid confirm skips unknown names and does not invent people
- legacy participation loot and combat_power confirm still write separately
- raid confirm auto-opens one auction per graded item
- raid confirm draft survives auction open failure
- an exact roster name links the participation row to that character
- a name that is not on the roster is not linked; it stays a new-member candidate
- two roster members with the same name leave the row unresolved and are not proposed as new
- a roster name that appears only in the read text (no name_guess) is never guessed
- loot rows follow the same rule: exact and unique links, duplicate or missing stays unresolved
- the form's explicit pick is a character id, so a duplicate name can still be resolved by the operator
- the operator can mark an exactly matching row as 모름(미확정): it is not linked and not proposed
- a blank pick keeps the exact-name default; only the explicit 모름 choice overrides it

</details>

<details><summary><code>product/face/lib/screenshot/job-server.test.mjs</code> · 6</summary>

- on Vercel with a job server the backend is job_server; off, local and the old API path stay as they were
- the Vercel default posts the image, game, roster and user to /screenshot/read with the job token
- three photos go side by side and each is one request
- a refusal from the job server (another guild, not the operator) is an empty read with its code
- a non-image or an oversized image never leaves the face
- job server without a key says reading is off; no token, a timeout or a dead server is a coded failure

</details>

<details><summary><code>product/face/lib/screenshot/pack.test.mjs</code> · 5</summary>

- pack.generated.js matches the screenshot-read pack (run npm run sync-pack when it fails)
- every face game profile comes from the pack's games/<game>.json
- an unknown game is refused, not served from another profile
- instruction section and schema body come from the pack
- an edit to a pack game file makes the committed module stale

</details>

<details><summary><code>product/face/lib/screenshot/read.test.mjs</code> · 16</summary>

- deletes the temp file after a successful claude_cli read
- deletes the temp file after a failed claude_cli read
- fixture dump after confirm does not contain image bytes or base64
- grade outside the profile is nulled and marked unsure
- unknown name does not create a character
- approve-all extra fields are dropped and confirm does not post the ledger
- every model call writes a usage log row including errors
- pdf and oversized images never reach the model
- combat power confirm inserts a snapshot and keeps the previous one
- prompt has roster names and no amounts
- parseCliStdout prefers structured_output
- 375px drop zone has a photo upload label
- jpeg bytes named png sniff as jpeg; text png and huge png header are refused
- claude argv scopes Read to the temp file and lists disallowed tools
- off backend makes no model call, writes no usage row, and says reading is off
- a CLI permission denial is a failed read, not an empty success

</details>

<details><summary><code>product/face/lib/screenshot-drop.test.mjs</code> · 2</summary>

- screenshot drop keeps native multipart post and immediate submit
- raid and power keep layout titles and native drop forms

</details>

<details><summary><code>product/face/lib/sheet-candidates.test.mjs</code> · 5</summary>

- the operator gets 모두 추가 and 추가/제외 for each sheet name, back on 명단
- an approver sees the names but no button; no sheet names shows nothing
- 명단 기록 keeps its own list, labels and manual form
- only the operator may add all; the route and the page wire the 명단 tab
- fixture store: 모두 추가 makes characters only from pending sheet names

</details>

<details><summary><code>product/face/lib/showcase.test.mjs</code> · 10</summary>

- /try refuses a cross-origin post and an unknown role, and makes no session
- per-IP cap: the N+1th showcase session from one address is refused (429), another address still enters
- per-day cap: the N+1th showcase session of the day is refused for every address
- model caps: the N+1th chat turn, sheet and screenshot in the showcase are refused; other guilds never count
- the showcase sheet is small: a file over the byte cap is refused before any quota is used
- a store without 067 refuses showcase model calls (fail closed) and passes other guilds
- the showcase refuses invites and member link changes, so the shared guild stays as seeded
- the postgres store answers the 067 refusals as reasons, not as a thrown v07_query_failed
- the home page links to /try, not to the fixture-only /g/g-demo (production 401)
- the face never writes the showcase flag (067: the app role only reads guilds)

</details>

<details><summary><code>product/face/lib/small-ui-2-measured-at.test.mjs</code> · 3</summary>

- a raw ISO timestamp never reaches a screen: 내 현황 전투력 줄
- formatMeasuredAt reads UTC and offsets as KST, and a day boundary moves the date
- the roster shows the same readable time, in the cell and in the detail

</details>

<details><summary><code>product/face/lib/small-ui-3-power-source-hint.test.mjs</code> · 1</summary>

- 전투력 from the sheet says it is the sheet's 장비 점수, and keeps the source text

</details>

<details><summary><code>product/face/lib/small-ui-4-fold-row.test.mjs</code> · 1</summary>

- phone: 펼치기·접기 stays one word, the description goes under the title

</details>

<details><summary><code>product/face/lib/small-ui-5-intake-groups.test.mjs</code> · 3</summary>

- the 6차 job: reviewed tabs are done, the ratio is info, and nothing is listed as needing action
- an item that still keeps something out of the guild is listed under 처리할 것, in every state it can have
- group and open never disagree: only todo is open, and every group is one of the three

</details>

<details><summary><code>product/face/lib/small-ui-6-link-label.test.mjs</code> · 2</summary>

- a link label names the tab it opens, for every screen the guide can name
- 길드관리 › 참여 기록 opens the 명단 기록 tab and says 명단 기록

</details>

<details><summary><code>product/face/lib/submit-lock.test.mjs</code> · 19</summary>

- a guarded press locks the button at once and a second press sends nothing
- a refusal unlocks the form, restores the label and shows the reason
- a lost connection unlocks the form and says the input was kept
- the pressed button's name and value are read before the buttons are disabled
- a plain form submits natively: locked at once, disabled a tick later, second press dropped
- a submit another client handler already took is left alone
- non-POST forms are not touched
- unlockAll lifts every pending form (page restored from the back/forward cache)
- the guild page's guard mounts the shipped lock, resets it on route change and shows the result line
- the fetch asks for the result path, shows the notice at once and loads the result page once
- a navigation that never replaces the page unlocks the form and leaves a link to the result
- an old-style redirect still navigates and still falls back
- an answer path that leaves the site is not followed
- a server error unlocks the form and says so (no endless 처리 중…)
- a request that never answers is cut off and unlocks
- a native submit whose page never leaves unlocks after the fallback
- pageshow unlocks every pending form, from the back/forward cache or not
- a client-side route change resets the lock; unmount removes the listeners
- redirectFace answers the lock's fetch with the path and the notice, and a plain form with the 303

</details>

<details><summary><code>product/face/lib/theme-tokens.test.mjs</code> · 7</summary>

- light and dark schemes both define every §4 token and the older names still resolve
- the theme follows the system: no manual toggle, color-scheme set per scheme
- every text pair is 4.5:1 or more and UI pairs 3:1 in both schemes
- the contrast check fails a low-contrast token and a missing one
- body text: Korean keeps words together, long names wrap, numbers are tabular
- Pretendard is self-hosted: every @font-face url is a file under /fonts/, with the OFL license
- the CSP allows fonts from this origin only

</details>

<details><summary><code>product/face/lib/ui-polish.test.mjs</code> · 9</summary>

- phone: the tab row wraps instead of cutting a tab in half (은행관리 검산)
- phone: the approval card keeps its title and body off the card border
- landing: Korean wraps by word and balances lines, so one syllable never stands alone
- roster sort buttons are spelled 전투력순 and 참여율순
- the same-origin refusal (403) says what to do next and links back
- 보상 등록: 사진 올리기와 직접 적기가 같은 크기의 선택지로 맨 위에 있다
- 보상 등록: 한쪽 방법을 고르면 다른 쪽이 접히는 규칙이 CSS에 있다 (JS 없이)
- 보상 결과: 그 기록의 명단 확정 폼과 명단 링크가 있고, 확정은 기존 roster 경로로 간다
- 보상 등록 경로 둘은 결과 화면으로 보낼 때 그 행사 id를 record_event로 싣는다

</details>

<details><summary><code>product/face/lib/unclear-texts.test.mjs</code> · 2</summary>

- the unnamed-ratio item says what was stored and that the sheet has no adjustable ratio cell, once, in plain words
- 반영 대기 shows the author rule only when a draft is waiting

</details>

<details><summary><code>product/face/lib/usage.test.mjs</code> · 3</summary>

- recordModelCall maps claude json usage fields and stores a row
- recordModelCall maps Anthropic SDK usage
- recordModelCall with prompt or image throws

</details>

