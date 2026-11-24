# 개발 플랜 목록 (아카이브)

이 폴더는 끝난 01–09 원문이다. 다음 손은 `NEXT.md`다. 새 플랜은 `goals/`에 둔다.

이 폴더가 당시 다음 구현의 순서였다. 한 플랜이 끝나기 전에 다음 플랜의 코드를 치지 않는다. 모델 한계 때문에 일을 노드처럼 한 입씩 한다. 노드 아홉 개는 유지하고, 작업 단위는 `ax-agent/graph.yaml`의 `work_units`와 적용 팩에 있다. `sheet_merge`와 `game_essentials`가 그 목록에 있다. 설계 추가본은 `sources/implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md`다. 칸 규격은 `sources/docs/DASHBOARD_SPEC.md`, 병합은 `sources/docs/SHEET_MERGE.md`.

**01부터 09는 PR #11에 모였고 그 슬라이스는 끝났다.** 10 로컬 Next 면 원문도 여기 있다. Discord 로그인은 아직이다.

문제와 해결은 PURPOSE, 기원 대화, D14–D20, D27–D38에 있다. 같은 문제 정의를 다시 묻지 않는다.

| 단계 | 파일 | 한 줄 |
| --- | --- | --- |
| 01 | `01-dashboard-spec.md` | 7일 대시보드 칸, 게임 필수, 토스 UX 규칙 |
| 02 | `02-sheet-merge.md` | 여러 원본 탭 → 핵심 병합 시트 몇 장 |
| 03 | `03-adapters-essentials.md` | 전투력·참여·포인트를 어댑터가 뽑게 |
| 04 | `04-local-dashboard.md` | 실파일로 로컬 대시보드 화면 |
| 05 | `05-chatbot-grok.md` | Grok 4.6 medium이 칸을 설명 |
| 06 | `06-connect-and-record.md` | 처음 연결과 기록할 때만 시트에 붙음 |
| 07 | `07-supabase.md` | 확정 기록은 `ax-guildops`. DualConn 읽기·쓰기 |
| 08 | `08-sheets-mcp.md` | Drive/Sheets + 우리 MCP |
| 09 | `09-ax-agent-after.md` | 서비스가 보인 뒤 제작 그래프 |
| 10 | `10-next-face.md` | 로컬 Next 면. 본문의 D46 시각 금지는 철회. 현재 배치는 D47 |

로컬 실파일은 연결의 대타다. 닉네임과 xlsx는 저장소에 넣지 않는다. 금액은 승인 뒤에만 원장에 간다.
