import { escapeHtml } from "../http.js";
import { categoryNames, gradeNames } from "./profile.js";

function options(values, selected) {
  const items = ["<option value=\"\">고르지 않아요</option>"];
  for (const value of values || []) {
    const pick = value === selected ? " selected" : "";
    items.push(`<option value="${escapeHtml(value)}"${pick}>${escapeHtml(value)}</option>`);
  }
  return items.join("");
}

// 선택 값은 명단 id다. 동명이인도 총무가 고를 수 있다.
function rosterOptions(roster, selectedId) {
  const items = [`<option value="">고르지 않아요(읽은 이름으로 정확히 맞는 한 명만)</option>`];
  for (const row of roster || []) {
    const pick = row.id && String(row.id) === String(selectedId || "") ? " selected" : "";
    items.push(`<option value="${escapeHtml(row.id)}"${pick}>${escapeHtml(row.name)}</option>`);
  }
  // 정확히 맞는 줄도 총무가 이 칸으로 미확정을 고를 수 있다.
  items.push(`<option value="__unresolved__"${selectedId === "__unresolved__" ? " selected" : ""}>모름(미확정)</option>`);
  return items.join("");
}

function previousOf(snapshots, characterId, powers) {
  if (characterId && powers && powers[characterId] != null) return String(powers[characterId]);
  const mine = (snapshots || []).filter((row) => row.characterId === characterId);
  if (!mine.length) return "아직 연결 전";
  return String(mine[mine.length - 1].value);
}

export function confirmationPage({
  guild,
  role,
  kind,
  rows,
  loginRequired,
  readDisabled,
  errorKind,
  profile,
  roster,
  snapshots,
  powers,
  period,
  message,
  images = [],
}) {
  const grades = gradeNames(profile);
  // UI-16: the read photos are shown to the operator only, from the authenticated image route.
  const thumbs = (images || [])
    .map(
      (image) => `<figure class="read-photo">
      <img src="/g/${escapeHtml(guild)}/images/${escapeHtml(image.id)}" alt="읽은 사진" loading="lazy" width="160">
      <figcaption class="dim">24시간 뒤 사라져요</figcaption>
    </figure>`,
    )
    .join("");
  const categories = categoryNames(profile);
  const action = `/g/${escapeHtml(guild)}/screenshot/confirm`;
  const title = kind === "combat_power" ? "전투력 줄 확인" : kind === "loot" ? "아이템 줄 확인" : "참여 줄 확인";
  const login = readDisabled
    ? `<p id="screenshot-disabled">이 배포본에서는 아직 사진 읽기를 쓰지 않아요. 아래에 직접 적어 주세요.</p>`
    : loginRequired
      ? `<p id="screenshot-login">로그인이 필요해요</p>`
      : "";
  const err =
    message ||
    (errorKind && errorKind !== "login_required" && errorKind !== "read_disabled"
      ? `<p id="screenshot-error">${escapeHtml(String(errorKind))}</p>`
      : "");
  const body = (rows || [])
    .map((row, index) => {
      // 읽은 이름과 정확히 같은 명단 사람이 한 명일 때만 미리 고른다. 둘이면 골라야 한다(미정).
      const sameName = (roster || []).filter((item) => item.name === row.name_guess);
      const character = sameName.length === 1 ? sameName[0] : undefined;
      const unsure = row.confidence === "unsure" || !character;
      const unknown = !character;
      const chip = sameName.length > 1 ? "같은 이름이 둘 이상이에요. 골라 주세요." : "누구인지 몰라요";
      const previous = kind === "combat_power" ? previousOf(snapshots, character?.id, powers) : "";
      return `<div class="row${unsure ? " unsure" : ""}" data-index="${index}">
        <input type="hidden" name="row_text" value="${escapeHtml(row.text)}">
        <input type="hidden" name="row_confidence" value="${escapeHtml(row.confidence)}">
        <input type="hidden" name="row_read" value="${escapeHtml(row.name_guess || "")}">
        <p class="main">${escapeHtml(row.text || "읽은 글자가 없어요")}</p>
        ${unknown ? `<span class="unknown-chip">${escapeHtml(chip)}</span>` : ""}
        <label>이름
          <select name="row_name">${rosterOptions(roster, character ? character.id : "")}</select>
        </label>
        ${
          kind === "loot"
            ? `<label>등급
          <select name="row_grade">${options(grades, row.item_grade || "")}</select>
        </label>
        <label>분류
          <select name="row_category">${options(categories, row.item_category || "")}</select>
        </label>
        <label>수량
          <input type="text" name="row_qty" value="${escapeHtml(row.quantity ?? 1)}">
        </label>
        <label>내판가
          <input type="text" name="row_sale" value="">
        </label>`
            : `<input type="hidden" name="row_grade" value="">
        <input type="hidden" name="row_category" value="">
        <input type="hidden" name="row_qty" value="">
        <input type="hidden" name="row_sale" value="">`
        }
        ${
          kind === "combat_power"
            ? `<label>전투력
          <input type="text" name="row_power" value="${escapeHtml(row.combat_power ?? "")}">
        </label>
        <p class="dim">이전 값 ${escapeHtml(previous)}</p>`
            : `<input type="hidden" name="row_power" value="">`
        }
      </div>`;
    })
    .join("");

  return `<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GuildOps</title>
<style>
  html,body{margin:0;overflow-x:hidden;max-width:100%;background:#F5F6F8;color:#1E2229;font:13px/1.5 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif}
  main{max-width:720px;margin:0 auto;padding:24px 16px;box-sizing:border-box}
  .row{background:#fff;border:1px solid #E3E6EB;border-radius:12px;padding:12px;margin:0 0 10px}
  .row.unsure{border-color:#B8904F;background:#F5EDE0}
  .unknown-chip{display:inline-block;border:1px dashed #E3E6EB;border-radius:999px;padding:2px 8px;color:#6A717D;font-size:12px}
  label{display:flex;flex-direction:column;gap:4px;margin:8px 0;color:#6A717D}
  input,select{width:100%;min-width:0;border:1px solid #E3E6EB;border-radius:8px;padding:8px 10px;box-sizing:border-box}
  .btn{background:#5C7BA8;color:#fff;border:0;border-radius:8px;padding:8px 12px;font-weight:600}
  #screenshot-login{color:#B86E6E}
</style>
</head>
<body>
<main id="screenshot-confirm">
  <h1>${escapeHtml(title)}</h1>
  <p>확인한 줄만 남아요. 사진은 저장하지 않아요. 금액은 여기서 승인되지 않아요.</p>
  ${login}
  ${err}
  <form method="post" action="${action}">
    <input type="hidden" name="role" value="${escapeHtml(role || "operator")}">
    <input type="hidden" name="kind" value="${escapeHtml(kind || "unknown")}">
    <input type="hidden" name="period" value="${escapeHtml(period || "7d")}">
    ${kind === "loot" || kind === "participation" ? `<label>보스 <input type="text" name="boss_name" value="침공"></label>
    <label>내판가 <input type="text" name="sale_minor" value=""></label>
    <label>분배 방식
      <select name="split_method">
        <option value="equal_split">엔빵</option>
        <option value="combat_power">전투력</option>
        <option value="sheet_formula">시트 공식</option>
        <option value="custom">기타 %</option>
      </select>
    </label>` : ""}
    ${thumbs}
    ${body || "<p>읽은 줄이 없어요. 손으로 적을 수 있어요.</p>"}
    <button class="btn" type="submit">이 줄을 확인해요</button>
  </form>
  <p><a href="/g/${escapeHtml(guild)}?role=${escapeHtml(role || "operator")}&area=${kind === "combat_power" ? "power" : "raid"}">돌아가기</a></p>
</main>
</body>
</html>`;
}

export function screenshotErrorPage(message) {
  return `<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GuildOps</title>
</head>
<body>
<main id="screenshot-error"><p>${escapeHtml(message || "사진을 읽지 못했어요")}</p></main>
</body>
</html>`;
}
