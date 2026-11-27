# 로컬 Computer Use / 레퍼런스 캡처 프로토콜

담당: Luna High(사용 가능한 경우) 또는 로컬 브라우저를 사용할 수 있는 감독자. 이 패키지에서 실제 제품 캡처는 실행하지 않았다. 외부 원본 이미지도 링크만 포함되어 있다. 모델 이름/도구 접근 가능 여부를 먼저 확인. 불가하면 Playwright/DevTools/수동 합성 localhost 캡처로 대체한다. 원격 Cloud Browser가 로컬 127.0.0.1에 접속된다고 가정하지 않는다.

## 1. 저장 위치
저장소 외부 `~/guildops-ui-artifacts/<sha>/` (사용자 지정 가능):
```
baseline/      # 합성 제품 화면만
references/    # 공개 외부 화면, 개인용 참고
iterations/ui-02/ ... ui-11/
final/         # 합성 제품 화면만
reports/       # 텍스트 보고·캡처 인덱스
```
Grok wrapper에게 이 폴더/스크린샷을 읽히지 않는다. 검증자가 보고 관찰 결과를 텍스트로 전달. 파일·토큰·실제 거래값·닉네임 없음. 외부 캡처는 재배포/제품 자산으로 사용하지 않는다.

## 2. 로컬 제품 캡처
1. 현재 SHA, fixture env, viewport/theme/role/time 기록. `GUILDOPS_FACE_BACKEND=fixture GUILDOPS_FACE_DEV_ROLE=1 GUILDOPS_FACE_LIVE=0 ./bin/guildops-face` 후 root에서 fixture role link를 통해 진입한다. 실제 slug는 fixture/entry UI에서 확인; 실제 데이터 접근 금지. `frame=1`, live, remote, 실제 xlsx 입력 금지.
2. desktop 1440x900, tablet 1024x768, mobile 375x812. 라이트/다크 prefers-color-scheme 설정. 각 role의 기본 화면과 허용 작업 화면 촬영. browser 주소와 개인 브라우저 chrome을 노출하지 않음.
3. route matrix: `/g/<fixture>?area=home`, `area=guild&tab=roster|raids|contribution|source`, `area=bank&tab=split|sales|ledger|support|checks|warehouse`(게임 제한), `area=memo`, `area=raid|power|intake|rules|approve|bid` 역할별, `/`, invite fixture, `/admin/usage` dev fixture. `period=1d|7d|30d` 확인. 권한 없는 route는 거절 또는 안전한 홈 fallback이 기존과 일치하는지 확인.
4. 파일명 `UI04-home-member-1440x900-light-default-before.png` 같은 규칙. 상태 `default/empty/error/loading/denied/review/closed` 지원하는 경우만. before/after 같은 합성 데이터·조건 사용.
5. 캡처 index: plan, path, sha, role, route (토큰 제외), viewport, theme, state, source_type=synthetic, notes. 실제 실패/기능 미지원은 따로 기록.

## 3. 외부 레퍼런스 캡처
`manifest.json` / `reference-board.html`을 먼저 열고, R01/R02/R05/R07은 확인된 공식 이미지 원본 링크에서 화면을 볼 수 있다. R03/R09/R10 이미지 링크는 기존 조사 자료에서 가져온 것으로 재확인. 나머지는 공식 페이지에서 해당 화면을 찾는다. 로그인·구독·결제·계정생성·개인 데이터 접근 금지. 공개 demo가 열리는 경우에만 사용. 서명 URL 실패 시 원본 문서에서 해당 이미지 클릭. `R01-linear-header.png` 같은 이름과 URL, 캡처 시각, 어떤 요소를 차용할지, 제한을 기록한다. 접근 불가면 `unavailable`로 표시하고 유사 공식 문서/정적 와이어프레임을 쓴다.

### 수집 최소 목표
- R01/R02: location/view bar와 sidebar 비교
- R03: 개인 요약/거래
- R04: roster에 대응할 list/detail drawer
- R05: 금융 집계와 거래표
- R06/R20: 검토/근거/승인
- R07/R11: 원본→target 매핑/미배치 오류
- R08: 모바일 ListRow/CTA
- R09/R10/R13/R14: 아이템, 게임 명단, 입찰 안내
외부 이미지 수집이 실패해도 제품 기준선과 텍스트 규격이 확보되면 다음 단계로 진행. 캡처 여부를 사실대로 보고한다.

## 4. 감독자 전달용 prompt
“기준 main SHA를 확인하고 AGENTS.md→master plan→UI-01을 읽어라. 합성 fixture localhost만 실행한다. 공개 레퍼런스 및 각 역할의 실제 화면을 캡처해 로컬 artifact에 저장하고, 변경하지 말아야 할 action/ID/권한/계약 및 시각 문제를 텍스트 inventory에 기록해라. 기준선 테스트를 실행하고 기존 실패와 신규 실패를 구분해라. 외부 로그인, 실제 데이터, 원격 DB, 배포는 금지. 이미지 파일은 Grok 입력에 포함하지 말고 적용할 특징을 텍스트로 제공해라. 완료 gate에 도달하면 UI-02에 필요한 보고를 남겨라.”
