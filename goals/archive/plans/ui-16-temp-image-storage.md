# UI-16 · 스크린샷 임시 보관 (24시간 뒤 삭제)
상태: DRAFT / 미실행. 저장 방식은 2026-11-26 min이 **A(비공개 표 `bytea`)**로 정했다(D77). 2차 F5 배포 점검 전에 실행한다.

- 근거: `wiki/decisions.md` **D70**(2026-11-26, D61 개정). 보관 24시간(경매 아이템 사진은 경매 마감 뒤 24시간), 위치는 ax-guildops의 비공개 저장소, 총무·승인자는 확인용, 구성원은 경매 아이템 사진만.
- 이전: [UI-15b 입찰](ui-15b-bid-simplify-and-hours.md), [UI-14 보탐 위저드](ui-14-raid-wizard.md)

## 저장 방식 결정 (사용자 확인 필요)
사용자가 고른 것은 "Supabase 비공개 저장소"다. 구현 방식은 둘이다.

| | A. 비공개 **표**(`bytea`) — 권장 | B. Supabase Storage bucket |
|---|---|---|
| 삭제 | 표 줄을 지우면 사진도 같이 사라진다. SQL 한 줄. 삭제 보장이 쉽다 | Storage 파일은 SQL로 지우면 파일이 남을 수 있어 Storage API가 필요하다 |
| 필요한 키 | 지금 쓰는 DB 접속(`GUILDOPS_DATABASE_URL`)만 | 서비스 롤 키가 서버에 필요하다(저장소 규칙상 키를 두지 않았다) |
| 권한 | 기존 RLS·역할 함수 그대로 | bucket 정책을 따로 만든다 |
| 한계 | 사진이 수 장, 한 장 2MB 이하일 때 적합 | 큰 파일에 적합 |

사용자 말대로 몇 장 안 되는 사진이라 **A를 권장**한다. B를 고르면 이 플랜의 "작업 B"가 바뀐다.

## 목표
1. 총무가 올린 스크린샷을 **읽은 뒤 24시간 동안 보관**하고, 기한이 지나면 **보이지 않고 저장소에서도 지운다.**
2. 총무·승인자는 보탐 증거 사진을 확인용으로 다시 본다.
3. 경매 카드에 **아이템 사진**이 보인다(길드 구성원 포함). 사진은 경매 마감 뒤 24시간까지.
4. 화면에 `N시간 뒤 사라져요` 표시.

## 작업 A — SQL (새 파일, 추가만)
- `product/db/v07/020_temp_images.sql`. 기존 파일 수정 금지. (UI-17 할 일 화면은 `021`을 쓴다.)
- 표 `guildops_v07.temp_images`: `id uuid pk`, `guild_id`(길드 복합 키 규칙, D58), `uploaded_by uuid`, `purpose text check in ('raid_evidence','item_photo')`, `mime text check in ('image/png','image/jpeg','image/webp')`, `bytes bytea`(크기 제한 `octet_length(bytes) <= 2097152`), `created_at`, `expires_at not null`(기본 `now() + interval '24 hours'`), `auction_id uuid null`(경매 아이템 사진용). RLS 켬. anon 접근 없음.
- 함수(모두 `security definer`, `set search_path`, 권한 검사는 기존 함수 규칙 그대로):
  - `save_temp_image(p_guild, p_actor, p_purpose, p_mime, p_bytes) returns uuid` — 총무만. 
  - `read_temp_image(p_image, p_actor) returns table(mime, bytes, expires_at)` — **만료됐으면 0행.** `raid_evidence`는 총무·승인자만. `item_photo`는 그 경매가 있는 길드의 구성원 누구나(다른 길드는 0행).
  - `attach_temp_image_to_auction(p_image, p_auction, p_actor)` — 총무만, 같은 길드만. 첨부하면 `expires_at = closes_at 또는 now() + 24h` 중 더 늦은 시각 + 24시간(경매 마감 뒤 24시간 규칙)으로 늘린다. 경매가 이미 닫혔으면 `closed_at + 24h`.
  - `purge_expired_temp_images() returns int` — 만료된 줄을 지우고 개수를 돌려준다. 앱 역할은 이 함수만 실행할 수 있다.
- `check/check_v07_schema.py`, `product/bin/guildops-v07-apply`의 목록에 `020` 추가. **원격 적용은 하지 않는다.**

## 작업 B — 서버
- `product/face/lib/data/images-fixture.js`(신규): 로컬·테스트용. 메모리 또는 `var/temp-images/`. 같은 함수 모양. **실제 이미지·`var/`를 읽지 않는다.** 테스트는 합성 바이트(작은 PNG 헤더)만 쓴다.
- `product/face/lib/data/images-postgres.js`(신규): 위 SQL 함수 호출. `store.js`가 백엔드에 따라 고른다.
- `product/face/app/g/[guild]/screenshot/route.js`: 읽기 직후, 읽기 결과와 별개로 `saveTempImage`를 한 번 부른다(최대 3장). 저장 실패는 읽기 결과를 막지 않고 `[images] save_failed` 로그만 남긴다(내용 없음). JSON 응답에 `images: [{id, expires_at}]`를 더한다. 저장은 사진을 읽는 모델 호출 **뒤**에 한다. 모델 입력·`model_usage_logs`에는 사진 바이트나 이름이 들어가지 않는다(기존 단언 유지).
- `product/face/app/g/[guild]/images/[id]/route.js`(신규, `GET`): 세션 필요. `read_temp_image`가 0행이면 `404`(만료와 권한 없음을 구분하지 않는다). 응답 헤더 `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline`, `Content-Type`은 저장된 `mime`만. 업로드 때 **매직 바이트로 형식을 검증**한다(기존 `limits.js`의 검사를 재사용·강화; SVG·GIF 거절).
- `product/face/app/g/[guild]/screenshot/confirm/route.js`: `kind=raid` 확정 때 아이템 사진 id를 받아 해당 아이템에 연결할 수 있게 숨은 필드 `image_id`를 받는다(없어도 동작).
- 경매 열기(`auctions` 라우트, UI-15b): 총무가 올라온 아이템에서 열 때 연결된 사진이 있으면 `attach_temp_image_to_auction`을 부른다. 없으면 사진 없이 열린다.
- 만료 삭제: (1) 위 읽기 함수는 만료 줄을 **항상** 거절한다. (2) 모든 업로드 시 `purge_expired_temp_images()`를 한 번 부른다. (3) `product/face/app/api/purge-images/route.js`(신규)와 `vercel.json`의 `crons`(하루 한 번)로도 지운다. 이 라우트는 `Authorization: Bearer ${CRON_SECRET}`가 맞을 때만 동작한다(값은 코드가 환경에서 읽을 뿐 저장소에 두지 않는다). Hobby 요금제는 크론이 하루 한 번이라 **물리 삭제는 최대 하루 늦을 수 있고, 그동안에도 읽기는 거절된다.** 이 한계를 보고서에 적는다.

## 작업 C — 화면
- 보탐 위저드 2단계: 읽은 사진의 작은 썸네일(총무만, 같은 세션의 `/images/[id]`)과 `N시간 뒤 사라져요`. 3단계 이후에는 숨겨도 된다.
- 경매 카드(UI-15b의 카드): 사진이 있으면 이름 왼쪽에 작은 썸네일(`img`, `loading="lazy"`, `alt="아이템 사진"`)을 두고 누르면 `<dialog>`로 크게 연다(Escape·포커스 복귀). 사진이 없으면 칸을 만들지 않는다(빈 이미지 칸 금지). 구성원에게 `raid_evidence` 사진 링크는 나오지 않는다.
- 문구는 한 줄 `N시간 뒤 사라져요`뿐. 설명 문장을 추가하지 않는다.

## 완료 조건 (DoD)
새 테스트는 나쁜 경우를 실패시켜야 한다.
- `test_ui_image_expired_is_refused` — 만료된 사진은 총무에게도 404다(픽스처 시계 조작 또는 `expires_at` 과거).
- `test_ui_image_member_cannot_read_raid_evidence` — 구성원·다른 길드 총무는 `raid_evidence`를 읽을 수 없다.
- `test_ui_image_member_can_read_auction_item_photo` — 같은 길드 구성원은 경매 `item_photo`만 읽는다. 다른 길드는 404.
- `test_ui_image_headers_are_private_no_store` — `Cache-Control: private, no-store`, `nosniff`, 저장된 `mime`.
- `test_ui_image_rejects_non_image_and_svg` — 매직 바이트가 이미지가 아니거나 SVG·GIF면 저장하지 않는다.
- `test_ui_image_purge_deletes_rows` — `purge_expired_temp_images`가 만료 줄만 지운다. 만료 전 줄은 남는다.
- `test_ui_image_bytes_not_in_model_log_or_html` — 이미지 바이트·base64가 `model_usage_logs`, 서버 로그, 일반 HTML에 없다.
- 기존의 "사진 미저장" 단언(`test_ui_screenshot_preview_disposed` 등)은 **의미를 지키며 바꾼다**: 사진 미리보기가 읽기 응답 HTML에 인라인으로 박히지 않고, 접근은 인증된 `/images/[id]`로만 간다. 어떤 줄을 바꿨는지 보고한다.
- 모두 통과: `python3 -m unittest product.service.test_next_face product.service.test_face_bids`, `cd face && npm run test`, `npm run build`, `python3 check/check_v07_schema.py`, `python3 check/check_remote_schema.py`(있다면), `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`.
- 브라우저 확인은 감독자가 한다.

## 금지 범위
- 원격 SQL 적용, Supabase·Vercel 접속·환경변수 열람, 실제 사진·워크북·`var/`·`.env`·토큰 읽기, 실제 사진을 테스트·문서에 넣기.
- 사진을 모델 학습·분석·원장에 쓰는 일. 사진 자르기·좌표 추출(모델 출력 스키마 변경은 min 승인 전 금지). 이번 플랜의 경매 사진은 **올린 사진 전체**이고 아이템별 자르기는 하지 않는다(gap으로 기록).
- 금액 계산, 승인·입찰 규칙, 세션·권한 규칙의 변경(위 새 함수의 권한 검사는 기존 규칙을 따른다), `VERSION`, 매핑 계약.
- 문서 갱신, commit, push, 배포. 감독자가 `ax-agent/feature-context/MODEL_CONTEXT.md`, `ax-agent/feature-context/features/screenshot-read/README.md`, `FUNCTIONAL_SPEC`, `wiki/*`의 "저장 안 함" 문구를 D70에 맞춰 고친다.

## 완료 보고
변경 파일, 실행한 명령과 결과, 바꾼 기존 단언과 이유, 크론 한계(Hobby 일 1회), 아이템별 자르기가 없는 gap, `020` 원격 미적용 상태.
