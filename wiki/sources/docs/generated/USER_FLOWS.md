<!-- 생성 문서. `python3 check/docgen.py --write`로 만든다. 손으로 고치지 않는다. CI가 코드와 같은지 검사한다. -->

# 유저 플로우 (생성)

정의는 `wiki/sources/docs/flows.json`. 단계가 가리키는 영역·탭·경로·작업은 생성할 때 코드와 대조한다(없으면 CI 실패). 역할별 열은 누가 그 단계를 하는지다.

## 한눈에

흐름마다 한 줄. 상자는 같은 역할이 이어서 하는 단계 묶음이고, 화살표는 다음 사람에게 넘어가는 지점이다.

```mermaid
flowchart TB
  subgraph f0["공동 콘텐츠 보상: 보탐·공성 기록 → 분배 반영"]
    direction LR
    f0s0["<b>총무</b><br/>보상 등록 → 사진 읽기 → 줄 확인·초안 → 길드관리/명단 기록 → 명단 고치기 …"]:::operator
    f0s1["<b>승인자</b><br/>할 일 → 은행 반영"]:::approver
    f0s2["<b>구성원</b><br/>은행관리/정산 내역"]:::member
    f0s0 --> f0s1
    f0s1 --> f0s2
  end
  subgraph f1["명단 기록(보상 없음) → 참여 내역"]
    direction LR
    f1s0["<b>총무</b><br/>길드관리/명단 기록 → 명단만 기록 → 명단 확정"]:::operator
    f1s1["<b>구성원</b><br/>길드관리/참여 내역"]:::member
    f1s0 --> f1s1
  end
  subgraph f2["신규 인원: 후보 → 총무 승인"]
    direction LR
    f2s0["<b>총무</b><br/>줄 확인·초안 → 길드관리/명단 기록 → 명단에 넣기"]:::operator
  end
  subgraph f3["내 은행 출금: 요청 → 총무 처리 → 사후 확인"]
    direction LR
    f3s0["<b>구성원</b><br/>은행관리/개인 은행 → 출금 요청"]:::member
    f3s1["<b>총무</b><br/>할 일 → 출금 처리"]:::operator
    f3s2["<b>승인자</b><br/>할 일 → 사후 확인"]:::approver
    f3s3["<b>구성원</b><br/>은행관리/개인 은행"]:::member
    f3s0 --> f3s1
    f3s1 --> f3s2
    f3s2 --> f3s3
  end
  subgraph f4["입찰 → 마감 → 아이템 전달"]
    direction LR
    f4s0["<b>총무</b><br/>입찰/open → 경매 열기"]:::operator
    f4s1["<b>구성원</b><br/>입찰"]:::member
    f4s2["<b>총무</b><br/>경매 마감 → 할 일 → 전달함"]:::operator
    f4s3["<b>승인자</b><br/>전달 확인"]:::approver
    f4s0 --> f4s1
    f4s1 --> f4s2
    f4s2 --> f4s3
  end
  subgraph f5["시트의 기존 잔액 → 시작 잔액"]
    direction LR
    f5s0["<b>승인자</b><br/>할 일 → 시작 잔액 승인"]:::approver
    f5s1["<b>구성원</b><br/>은행관리/개인 은행"]:::member
    f5s0 --> f5s1
  end
  subgraph f6["시트 넣기"]
    direction LR
    f6s0["<b>총무</b><br/>시트 넣기 → sheet-link → 길드관리/명단 → roster approve_sheet_all → roster restore_candidate …"]:::operator
    f6s1["<b>구성원</b><br/>길드관리/원본 보기"]:::member
    f6s0 --> f6s1
  end
  subgraph f7["초대와 입장"]
    direction LR
    f7s0["<b>총무</b><br/>초대 링크"]:::operator
    f7s1["<b>구성원</b><br/>링크 열기 → 들어가기 → 내 현황"]:::member
    f7s2["<b>총무</b><br/>길드관리/명단 → members link"]:::operator
    f7s0 --> f7s1
    f7s1 --> f7s2
  end
  subgraph f8["공개 샘플 길드 (채용담당자, D107)"]
    direction LR
    f8s0["<b>구성원</b><br/>try → enter → 내 현황"]:::member
    f8s1["<b>총무</b><br/>enter → 길드관리/명단"]:::operator
    f8s2["<b>승인자</b><br/>enter → 은행관리/정산 내역"]:::approver
    f8s0 --> f8s1
    f8s1 --> f8s2
  end
  subgraph f9["AI 대화창 하나 (세션 역할로 범위, D109)"]
    direction LR
    f9s0["<b>구성원</b><br/>내 현황 → chat"]:::member
    f9s1["<b>총무</b><br/>길드관리/명단 → turn"]:::operator
    f9s2["<b>승인자</b><br/>할 일"]:::approver
    f9s0 --> f9s1
    f9s1 --> f9s2
  end
  classDef member fill:#E6ECF4,stroke:#46678F,color:#1E2229
  classDef operator fill:#F5EDE0,stroke:#87632C,color:#1E2229
  classDef approver fill:#E5F0EA,stroke:#367253,color:#1E2229
```

## 공동 콘텐츠 보상: 보탐·공성 기록 → 분배 반영

근거: D84, D16, D72, D80

```mermaid
flowchart LR
  subgraph member["구성원"]
    s10["10. 길드 은행 › 분배에서 반영된 분배와 근거(엔빵, 참여 60 / 전투력 40, 비율 버전 1)를 본다<br/><small>은행관리 · split</small>"]
  end
  subgraph operator["총무"]
    s1["1. 보상 등록에서 보탐 / 공성을 고르고 사진을 올린다<br/><small>보상 등록</small>"]
    s2["2. 사진 읽기(참여 명단·아이템). 배포 면은 작업 서버 POST /screenshot/read가 모델을 부른다<br/><small>POST /g/[guild]/screenshot</small>"]
    s3["3. 정리 결과·내판가 확인 → 명단(작성 중)과 분배 초안<br/><small>POST /g/[guild]/screenshot/confirm</small>"]
    s4["4. 또는 사진 없이 직접 적기. 참석자를 안 고르면 보상만 남고(엔빵·전투력·참여·전투력 비율) 초안은 명단을 저장할 때 생긴다. 승인된 참여·전투력 비율이 있으면 그 방식에서 시작한다(전투력은 시트의 장비 점수 또는 사진, 전투력 기록이 없는 참석자가 있으면 초안 없음)<br/><small>POST /g/[guild]/tonight</small>"]
    s5["5. 명단 기록에서 명단을 확인한다<br/><small>길드관리 · raids</small>"]
    s6["6. 명단을 저장·고친다(승인 전 초안 재계산, 기다리던 보상은 이때 초안이 된다)<br/><small>POST /g/[guild]/roster set</small>"]
    s7["7. 명단 확정(잠김). 보상이 있는데 초안이 없으면 거절<br/><small>POST /g/[guild]/roster confirm</small>"]
  end
  subgraph approver["승인자"]
    s8["8. 할 일(반영 대기)에서 근거(분배 방식·비율 버전)를 본다<br/><small>할 일</small>"]
    s9["9. 은행에 반영(초안 작성자와 다른 사람만)<br/><small>POST /g/[guild]/approve</small>"]
  end
  s1 --> s2
  s2 --> s3
  s2 -.->|또는| s4
  s3 --> s5
  s5 -.-> s6
  s6 -.-> s7
  s5 --> s7
  s7 --> s8
  s8 --> s9
  s9 --> s10
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 총무 | 화면 `raid` | 보상 등록에서 보탐 | 공성을 고르고 사진을 올린다 |
| 2 | 총무 | `POST /g/[guild]/screenshot` | 사진 읽기(참여 명단·아이템). 배포 면은 작업 서버 POST /screenshot/read가 모델을 부른다 |
| 3 | 총무 | `POST /g/[guild]/screenshot/confirm` | 정리 결과·내판가 확인 → 명단(작성 중)과 분배 초안 |
| 4 (또는) | 총무 | `POST /g/[guild]/tonight` | 또는 사진 없이 직접 적기. 참석자를 안 고르면 보상만 남고(엔빵·전투력·참여·전투력 비율) 초안은 명단을 저장할 때 생긴다. 승인된 참여·전투력 비율이 있으면 그 방식에서 시작한다(전투력은 시트의 장비 점수 또는 사진, 전투력 기록이 없는 참석자가 있으면 초안 없음) |
| 5 | 총무 | 화면 `guild` / `raids` | 명단 기록에서 명단을 확인한다 |
| 6 (선택) | 총무 | `POST /g/[guild]/roster` `action=set` | 명단을 저장·고친다(승인 전 초안 재계산, 기다리던 보상은 이때 초안이 된다) |
| 7 | 총무 | `POST /g/[guild]/roster` `action=confirm` | 명단 확정(잠김). 보상이 있는데 초안이 없으면 거절 |
| 8 | 승인자 | 화면 `approve` | 할 일(반영 대기)에서 근거(분배 방식·비율 버전)를 본다 |
| 9 | 승인자 | `POST /g/[guild]/approve` | 은행에 반영(초안 작성자와 다른 사람만) |
| 10 | 구성원 | 화면 `bank` / `split` | 길드 은행 › 분배에서 반영된 분배와 근거(엔빵, 참여 60 / 전투력 40, 비율 버전 1)를 본다 |

## 명단 기록(보상 없음) → 참여 내역

근거: D84

```mermaid
flowchart LR
  subgraph member["구성원"]
    s4["4. 참여 내역: 이 기간·전체 누적 참여<br/><small>길드관리 · raids</small>"]
  end
  subgraph operator["총무"]
    s1["1. 명단 기록하기(보탐 / 공성, 참석자)<br/><small>길드관리 · raids</small>"]
    s2["2. 명단만 남긴다(분배 초안 없음)<br/><small>POST /g/[guild]/roster record</small>"]
    s3["3. 명단 확정<br/><small>POST /g/[guild]/roster confirm</small>"]
  end
  s1 --> s2
  s2 --> s3
  s3 --> s4
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 총무 | 화면 `guild` / `raids` | 명단 기록하기(보탐 | 공성, 참석자) |
| 2 | 총무 | `POST /g/[guild]/roster` `action=record` | 명단만 남긴다(분배 초안 없음) |
| 3 | 총무 | `POST /g/[guild]/roster` `action=confirm` | 명단 확정 |
| 4 | 구성원 | 화면 `guild` / `raids` | 참여 내역: 이 기간·전체 누적 참여 |

## 신규 인원: 후보 → 총무 승인

근거: D84

```mermaid
flowchart LR
  subgraph operator["총무"]
    s1["1. 사진에서 명단에 없는 이름 → 신규 인원 후보<br/><small>POST /g/[guild]/screenshot/confirm</small>"]
    s3["3. 신규 인원 후보를 본다<br/><small>길드관리 · raids</small>"]
    s4["4. 명단에 넣기(캐릭터 생성, 작성 중 명단에 추가)<br/><small>POST /g/[guild]/roster approve_candidate</small>"]
    s5["5. 또는 빼기<br/><small>POST /g/[guild]/roster reject_candidate</small>"]
  end
  subgraph approver["승인자"]
    s2["2. 승인자·총무도 이름을 후보로 올릴 수 있다<br/><small>POST /g/[guild]/roster candidate</small>"]
  end
  s1 -.-> s2
  s2 -.-> s3
  s1 --> s3
  s3 --> s4
  s3 -.->|또는| s5
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 총무 | `POST /g/[guild]/screenshot/confirm` | 사진에서 명단에 없는 이름 → 신규 인원 후보 |
| 2 (선택) | 승인자 | `POST /g/[guild]/roster` `action=candidate` | 승인자·총무도 이름을 후보로 올릴 수 있다 |
| 3 | 총무 | 화면 `guild` / `raids` | 신규 인원 후보를 본다 |
| 4 | 총무 | `POST /g/[guild]/roster` `action=approve_candidate` | 명단에 넣기(캐릭터 생성, 작성 중 명단에 추가) |
| 5 (또는) | 총무 | `POST /g/[guild]/roster` `action=reject_candidate` | 또는 빼기 |

## 내 은행 출금: 요청 → 총무 처리 → 사후 확인

근거: D76, D16

```mermaid
flowchart LR
  subgraph member["구성원"]
    s1["1. 내 은행에서 잔액을 보고 「출금 요청」 시트로 출금을 요청한다<br/><small>은행관리 · personal</small>"]
    s2["2. 요청(잔액 − 요청 중 합까지)<br/><small>POST /g/[guild]/withdrawals request</small>"]
    s8["8. 내 요청 상태와 내역<br/><small>은행관리 · personal</small>"]
  end
  subgraph operator["총무"]
    s3["3. 할 일(처리함)에서 요청을 본다<br/><small>할 일</small>"]
    s4["4. 게임 안에서 준 뒤 할 일에서 처리 → 음수 원장 줄<br/><small>POST /g/[guild]/withdrawals process</small>"]
    s5["5. 또는 이유를 적고 거절<br/><small>POST /g/[guild]/withdrawals reject</small>"]
  end
  subgraph approver["승인자"]
    s6["6. 할 일의 사후 확인 목록<br/><small>할 일</small>"]
    s7["7. 확인(처리한 사람과 다른 사람). 그 전에는 미확인<br/><small>POST /g/[guild]/withdrawals confirm</small>"]
  end
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s3 -.->|또는| s5
  s4 --> s6
  s6 --> s7
  s7 --> s8
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 구성원 | 화면 `bank` / `personal` | 내 은행에서 잔액을 보고 「출금 요청」 시트로 출금을 요청한다 |
| 2 | 구성원 | `POST /g/[guild]/withdrawals` `action=request` | 요청(잔액 − 요청 중 합까지) |
| 3 | 총무 | 화면 `tasks` | 할 일(처리함)에서 요청을 본다 |
| 4 | 총무 | `POST /g/[guild]/withdrawals` `action=process` | 게임 안에서 준 뒤 할 일에서 처리 → 음수 원장 줄 |
| 5 (또는) | 총무 | `POST /g/[guild]/withdrawals` `action=reject` | 또는 이유를 적고 거절 |
| 6 | 승인자 | 화면 `approve` | 할 일의 사후 확인 목록 |
| 7 | 승인자 | `POST /g/[guild]/withdrawals` `action=confirm` | 확인(처리한 사람과 다른 사람). 그 전에는 미확인 |
| 8 | 구성원 | 화면 `bank` / `personal` | 내 요청 상태와 내역 |

## 입찰 → 마감 → 아이템 전달

근거: D16

```mermaid
flowchart LR
  subgraph member["구성원"]
    s3["3. 내 현황 입찰 카드 → 입찰 화면(메뉴 항목 없음, D110)<br/><small>입찰</small>"]
    s4["4. 봉인 범위 입찰<br/><small>POST /g/[guild]/bids place</small>"]
  end
  subgraph operator["총무"]
    s1["1. ＋ 기록하기 › 입찰 열기 화면(올라온 아이템·열기 폼)<br/><small>입찰 · open</small>"]
    s2["2. 경매 열기(등급 있는 아이템은 보상 등록 때 자동)<br/><small>POST /g/[guild]/auctions open</small>"]
    s5["5. 마감과 결정<br/><small>POST /g/[guild]/auctions close</small>"]
    s6["6. 할 일(처리함)의 아이템 전달<br/><small>할 일</small>"]
    s7["7. 게임 안에서 준 뒤 전달함<br/><small>POST /g/[guild]/deliveries done</small>"]
  end
  subgraph approver["승인자"]
    s8["8. 사후 확인<br/><small>POST /g/[guild]/deliveries confirm</small>"]
  end
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s4 --> s5
  s5 --> s6
  s6 --> s7
  s7 --> s8
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 총무 | 화면 `bid` / `open` | ＋ 기록하기 › 입찰 열기 화면(올라온 아이템·열기 폼) |
| 2 | 총무 | `POST /g/[guild]/auctions` `action=open` | 경매 열기(등급 있는 아이템은 보상 등록 때 자동) |
| 3 | 구성원 | 화면 `bid` | 내 현황 입찰 카드 → 입찰 화면(메뉴 항목 없음, D110) |
| 4 | 구성원 | `POST /g/[guild]/bids` `action=place` | 봉인 범위 입찰 |
| 5 | 총무 | `POST /g/[guild]/auctions` `action=close` | 마감과 결정 |
| 6 | 총무 | 화면 `tasks` | 할 일(처리함)의 아이템 전달 |
| 7 | 총무 | `POST /g/[guild]/deliveries` `action=done` | 게임 안에서 준 뒤 전달함 |
| 8 | 승인자 | `POST /g/[guild]/deliveries` `action=confirm` | 사후 확인 |

## 시트의 기존 잔액 → 시작 잔액

근거: D16

```mermaid
flowchart LR
  subgraph member["구성원"]
    s3["3. 내 잔액에 시작 잔액이 보인다<br/><small>은행관리 · personal</small>"]
  end
  subgraph approver["승인자"]
    s1["1. 할 일에서 시작 잔액 초안을 본다<br/><small>할 일</small>"]
    s2["2. 만든 사람과 다른 승인자가 승인 → 원장<br/><small>POST /g/[guild]/opening approve</small>"]
  end
  s1 --> s2
  s2 --> s3
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 승인자 | 화면 `approve` | 할 일에서 시작 잔액 초안을 본다 |
| 2 | 승인자 | `POST /g/[guild]/opening` `action=approve` | 만든 사람과 다른 승인자가 승인 → 원장 |
| 3 | 구성원 | 화면 `bank` / `personal` | 내 잔액에 시작 잔액이 보인다 |

## 시트 넣기

근거: D75, D82

```mermaid
flowchart LR
  subgraph member["구성원"]
    s13["13. 원본 보기<br/><small>길드관리 · source</small>"]
  end
  subgraph operator["총무"]
    s1["1. 시트 넣기<br/><small>시트 넣기</small>"]
    s2["2. 구글 시트 링크 붙여 넣기(D108, 068): docs.google.com/spreadsheets/d/<id> 링크만 받고, 작업 서버가 xlsx 내보내기를 가져와 sharedStrings를 칸 순으로 정규화한 뒤 052 조각 경로로 넣고 작업 서버를 깨움. 공유 안 된 시트는 「링크가 있는 사람 보기로 공유해 주세요」, 같은 내용이면 바뀌지 않음. 「다시 가져오기」는 남은 링크를 다시 가져옴<br/><small>POST /g/[guild]/intake/sheet-link</small>"]
    s3["3. 파일로 올리기(접힌 칸): 1 MiB 조각으로 보내며 진행 줄(052, begin → chunk × n → finish에서 크기·sha256·zip 한도 확인) → 작업 대기열(깨울 작업 서버 이름을 적음)·작업 서버 깨우기(작업 서버가 있을 때, 총무만 D100)<br/><small>POST /g/[guild]/intake/upload</small>"]
    s4["4. 한 요청 올리기(조각 경로가 없을 때: fixture·작업 서버 없음·Web Crypto 없음)<br/><small>POST /g/[guild]/intake</small>"]
    s5["5. 접수 작업 패널: 상태·단계·이슈<br/><small>시트 넣기</small>"]
    s6["6. 첫 분석(structure)이 전투력 열을 답한다(D94: 분배 수식의 전투력 비중 열, 없으면 장비점수·스펙 같은 머리글). 못 찾으면 접수 패널 「처리할 것」에 power_unresolved(049). 작업이 확정되면 그 열이 캐릭터별 전투력이 된다(046). 명단에서 전투력과 출처(시트 탭!칸, 사진)·열린 칸(빈칸, 명단에 없는 이름)을 본다<br/><small>길드관리 · roster</small>"]
    s7["7. 작업이 확정되면 작업 서버가 확정 결과를 화면 칸에 넣고 시트의 이름을 명단 후보로 올린다(048). 명단에서 모두 추가·추가·제외(총무만, AI는 사람을 만들지 않음 D93). 추가된 사람에게 시트 전투력이 붙는다. 표의 이름·머리글 글자 칸도 같이 넣어 구성원이 원본 보기에서 자기 줄을 찾는다(056). 글자 칸이 한도(40만 칸·16 MB)를 넘으면 버리지 않고 「처리할 것」에 labels_capped(066)<br/><small>POST /g/[guild]/roster approve_sheet_all</small>"]
    s8["8. 제외한 시트 이름은 다음 확정 업로드에서도 후보로 올라오지 않는다(053 skipped_excluded, D97). 명단의 「제외한 이름 N」에서 「다시 후보로」(총무만, 캐릭터는 만들지 않음)<br/><small>POST /g/[guild]/roster restore_candidate</small>"]
    s9["9. 원본 보기는 옛 시트 넣기 탭이 없으면 확정된 바인딩의 탭과 그 탭이 그려지는 화면 링크를 보인다(R182)<br/><small>길드관리 · source</small>"]
    s10["10. 최근 확정 작업에 전투력 열이 없으면 명단·내 현황이 그 사실과 전투력 올리기 링크를 보인다(050 sheet_power_status, 구성원은 안내만)<br/><small>길드관리 · roster</small>"]
    s11["11. 탭 자리 정하기(작업 서버가 없을 때의 예전 Node 읽기)<br/><small>POST /g/[guild]/intake place</small>"]
    s12["12. 넣기(원본 칸은 바꾸지 않음)<br/><small>POST /g/[guild]/intake commit</small>"]
  end
  s1 --> s2
  s1 -.->|또는| s3
  s1 -.->|또는| s4
  s2 --> s5
  s5 --> s6
  s6 --> s7
  s7 --> s8
  s8 --> s9
  s9 --> s10
  s9 -.->|또는| s11
  s10 --> s12
  s12 --> s13
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 총무 | 화면 `intake` | 시트 넣기 |
| 2 | 총무 | `POST /g/[guild]/intake/sheet-link` | 구글 시트 링크 붙여 넣기(D108, 068): docs.google.com/spreadsheets/d/<id> 링크만 받고, 작업 서버가 xlsx 내보내기를 가져와 sharedStrings를 칸 순으로 정규화한 뒤 052 조각 경로로 넣고 작업 서버를 깨움. 공유 안 된 시트는 「링크가 있는 사람 보기로 공유해 주세요」, 같은 내용이면 바뀌지 않음. 「다시 가져오기」는 남은 링크를 다시 가져옴 |
| 3 (또는) | 총무 | `POST /g/[guild]/intake/upload` | 파일로 올리기(접힌 칸): 1 MiB 조각으로 보내며 진행 줄(052, begin → chunk × n → finish에서 크기·sha256·zip 한도 확인) → 작업 대기열(깨울 작업 서버 이름을 적음)·작업 서버 깨우기(작업 서버가 있을 때, 총무만 D100) |
| 4 (또는) | 총무 | `POST /g/[guild]/intake` | 한 요청 올리기(조각 경로가 없을 때: fixture·작업 서버 없음·Web Crypto 없음) |
| 5 | 총무 | 화면 `intake` | 접수 작업 패널: 상태·단계·이슈 |
| 6 | 총무 | 화면 `guild` / `roster` | 첫 분석(structure)이 전투력 열을 답한다(D94: 분배 수식의 전투력 비중 열, 없으면 장비점수·스펙 같은 머리글). 못 찾으면 접수 패널 「처리할 것」에 power_unresolved(049). 작업이 확정되면 그 열이 캐릭터별 전투력이 된다(046). 명단에서 전투력과 출처(시트 탭!칸, 사진)·열린 칸(빈칸, 명단에 없는 이름)을 본다 |
| 7 | 총무 | `POST /g/[guild]/roster` `action=approve_sheet_all` | 작업이 확정되면 작업 서버가 확정 결과를 화면 칸에 넣고 시트의 이름을 명단 후보로 올린다(048). 명단에서 모두 추가·추가·제외(총무만, AI는 사람을 만들지 않음 D93). 추가된 사람에게 시트 전투력이 붙는다. 표의 이름·머리글 글자 칸도 같이 넣어 구성원이 원본 보기에서 자기 줄을 찾는다(056). 글자 칸이 한도(40만 칸·16 MB)를 넘으면 버리지 않고 「처리할 것」에 labels_capped(066) |
| 8 | 총무 | `POST /g/[guild]/roster` `action=restore_candidate` | 제외한 시트 이름은 다음 확정 업로드에서도 후보로 올라오지 않는다(053 skipped_excluded, D97). 명단의 「제외한 이름 N」에서 「다시 후보로」(총무만, 캐릭터는 만들지 않음) |
| 9 | 총무 | 화면 `guild` / `source` | 원본 보기는 옛 시트 넣기 탭이 없으면 확정된 바인딩의 탭과 그 탭이 그려지는 화면 링크를 보인다(R182) |
| 10 | 총무 | 화면 `guild` / `roster` | 최근 확정 작업에 전투력 열이 없으면 명단·내 현황이 그 사실과 전투력 올리기 링크를 보인다(050 sheet_power_status, 구성원은 안내만) |
| 11 (또는) | 총무 | `POST /g/[guild]/intake` `action=place` | 탭 자리 정하기(작업 서버가 없을 때의 예전 Node 읽기) |
| 12 | 총무 | `POST /g/[guild]/intake` `action=commit` | 넣기(원본 칸은 바꾸지 않음) |
| 13 | 구성원 | 화면 `guild` / `source` | 원본 보기 |

## 초대와 입장

근거: D62, D98

```mermaid
flowchart LR
  subgraph member["구성원"]
    s2["2. 링크 열기(세 줄 확인 화면, 초대를 쓰지 않음)<br/><small>GET /invite/[token]</small>"]
    s3["3. 들어가기 → 세션<br/><small>POST /invite</small>"]
    s4["4. 내 현황(한 번만 「○○로 들어왔어요」)<br/><small>내 현황</small>"]
  end
  subgraph operator["총무"]
    s1["1. 명단 머리 「초대」 시트 → 초대 링크 만들기(구성원은 주인 없는 캐릭터 하나, 또는 나중에 연결)<br/><small>POST /g/[guild]/invites</small>"]
    s5["5. 명단 › 구성원 연결<br/><small>길드관리 · roster</small>"]
    s6["6. 캐릭터 없는 구성원 연결(끊기는 확인 뒤)<br/><small>POST /g/[guild]/members link</small>"]
  end
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s4 --> s5
  s5 --> s6
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 총무 | `POST /g/[guild]/invites` | 명단 머리 「초대」 시트 → 초대 링크 만들기(구성원은 주인 없는 캐릭터 하나, 또는 나중에 연결) |
| 2 | 구성원 | `GET /invite/[token]` | 링크 열기(세 줄 확인 화면, 초대를 쓰지 않음) |
| 3 | 구성원 | `POST /invite` | 들어가기 → 세션 |
| 4 | 구성원 | 화면 `home` | 내 현황(한 번만 「○○로 들어왔어요」) |
| 5 | 총무 | 화면 `guild` / `roster` | 명단 › 구성원 연결 |
| 6 | 총무 | `POST /g/[guild]/members` `action=link` | 캐릭터 없는 구성원 연결(끊기는 확인 뒤) |

## 공개 샘플 길드 (채용담당자, D107)

근거: D56, D107

```mermaid
flowchart LR
  subgraph member["구성원"]
    s1["1. /try에서 역할 고르기(총무·승인자·구성원)<br/><small>GET /try</small>"]
    s2["2. 구성원으로 보기 → g-showcase 두 시간 세션(IP·하루 한도)<br/><small>POST /try/enter</small>"]
    s3["3. 내 현황(배너 · 역할 바꾸기)<br/><small>내 현황</small>"]
  end
  subgraph operator["총무"]
    s4["4. 총무로 보기<br/><small>POST /try/enter</small>"]
    s5["5. 명단과 전투력(시드가 만든 결과)<br/><small>길드관리 · roster</small>"]
  end
  subgraph approver["승인자"]
    s6["6. 승인자로 보기<br/><small>POST /try/enter</small>"]
    s7["7. 길드 은행 › 분배(승인된 결과)<br/><small>은행관리 · split</small>"]
  end
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s4 --> s5
  s5 --> s6
  s6 --> s7
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 구성원 | `GET /try` | /try에서 역할 고르기(총무·승인자·구성원) |
| 2 | 구성원 | `POST /try/enter` | 구성원으로 보기 → g-showcase 두 시간 세션(IP·하루 한도) |
| 3 | 구성원 | 화면 `home` | 내 현황(배너 · 역할 바꾸기) |
| 4 | 총무 | `POST /try/enter` | 총무로 보기 |
| 5 | 총무 | 화면 `guild` / `roster` | 명단과 전투력(시드가 만든 결과) |
| 6 | 승인자 | `POST /try/enter` | 승인자로 보기 |
| 7 | 승인자 | 화면 `bank` / `split` | 길드 은행 › 분배(승인된 결과) |

## AI 대화창 하나 (세션 역할로 범위, D109)

근거: D92, D96, D100, D109

```mermaid
flowchart LR
  subgraph member["구성원"]
    s1["1. 오른쪽 아래 런처 → 내 현황 AI<br/><small>내 현황</small>"]
    s2["2. 「내 은행 잔액은?」 → 세션으로 역할 확인 → 자기 내 현황으로 코드 답(모델 없음)<br/><small>POST /g/[guild]/chat</small>"]
  end
  subgraph operator["총무"]
    s3["3. 같은 런처 → 총무 AI(시트 첨부 가능)<br/><small>길드관리 · roster</small>"]
    s4["4. 질문 한 턴 → 작업 서버 대화(D92)<br/><small>POST /g/[guild]/operator-chat/api/[id]/turn</small>"]
  end
  subgraph approver["승인자"]
    s5["5. 같은 런처 → 승인자 AI(첨부 없음)<br/><small>할 일</small>"]
  end
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s4 --> s5
```

| # | 누가 | 화면·호출 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 구성원 | 화면 `home` | 오른쪽 아래 런처 → 내 현황 AI |
| 2 | 구성원 | `POST /g/[guild]/chat` | 「내 은행 잔액은?」 → 세션으로 역할 확인 → 자기 내 현황으로 코드 답(모델 없음) |
| 3 | 총무 | 화면 `guild` / `roster` | 같은 런처 → 총무 AI(시트 첨부 가능) |
| 4 | 총무 | `POST /g/[guild]/operator-chat/api/[id]/turn` | 질문 한 턴 → 작업 서버 대화(D92) |
| 5 | 승인자 | 화면 `approve` | 같은 런처 → 승인자 AI(첨부 없음) |

