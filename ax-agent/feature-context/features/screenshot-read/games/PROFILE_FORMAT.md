# 게임 프로필 형식 (D51, D65)

파일 하나가 게임 하나다: `zeus.json`(오만의 신), `lordsnine.json`(로드나인), `hit2.json`(히트2). 새 게임은 파일 하나를 더한다. 값은 공개 출처(공식 사이트, 공식 가이드, 게임 위키, 공개 커뮤니티 공략)에서만 가져오고, 길드 워크북이나 실제 캐릭터 이름에서 가져오지 않는다.

```json
{
  "game": "hit2",
  "display_name": "히트2",
  "status": "unverified",
  "verified_by": null,
  "sources": [{"id": "s1", "url": "https://...", "title": "...", "accessed": "2026-11-24"}],
  "item_grades": [
    {"name": "일반", "rank": 1, "color_hint": "white", "source": "s1"}
  ],
  "item_categories": [
    {"name": "스킬북", "priority_rule_default": "combat_power", "source": "s1"},
    {"name": "무기", "priority_rule_default": "none", "source": "s1"}
  ],
  "classes": [{"name": "...", "role": "tank|healer|dealer|support", "source": "s1"}],
  "combat_power": {"name": "전투력", "unit": "점", "source": "s1"},
  "guild_structure": {"ranks": ["길드장", "부길드장", "길드원"], "alliance": true, "source": "s1"},
  "bosses": [{"name": "...", "kind": "field|world|guild", "source": "s1"}],
  "screens": {
    "participation": {"read": ["캐릭터 이름"], "where": "공대창/파티창 이름 열, 채팅의 닉네임", "source": null},
    "loot": {"read": ["아이템 이름", "등급(색·표기)", "수량", "보스 이름"], "where": "획득 로그/드랍 창", "source": null},
    "combat_power": {"read": ["캐릭터 이름", "전투력 숫자"], "where": "캐릭터 정보창, 길드원 목록", "source": null}
  },
  "notes": ["확인하지 못한 값은 여기 적고 목록에 넣지 않는다"]
}
```

- `status`: `unverified`(조사만) → `verified`(min 확인). 앱은 `unverified`도 쓰지만 화면에 "확인 전 프로필"을 표시한다.
- 모든 목록 항목은 `source`가 있어야 한다. 출처 없는 값은 `notes`로.
- `priority_rule_default`: `none` | `combat_power` | `class` | `queue` (v0.7 05.3). 스킬류 기본은 `combat_power`.
