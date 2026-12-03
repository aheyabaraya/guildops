// D107: the public showcase. Plain forms (no script): each button is a same-origin POST to /try/enter with a role.
import { SHOWCASE_ROLES, SHOWCASE_ROLE_LABEL } from "../../lib/showcase.js";
import s from "./ShowcaseBanner.module.css";
import { ShowcaseHint } from "./ShowcaseHint";

// The task's wording (2026-12-02): 총무로 보기 / 승인자로 보기 / 구성원으로 보기.
const ENTER_AS = { operator: "총무로 보기", approver: "승인자로 보기", member: "구성원으로 보기" };

const ROLE_COPY = {
  operator: "시트 분석 결과, 명단과 전투력, 분배 비율, 보상 초안, 경매, 스크린샷 읽기, 총무 AI",
  approver: "승인 대기 초안, 승인된 정산 내역과 원장",
  member: "내 현황: 내 몫, 내 은행, 참여, 입찰",
};

function RoleButton({ role, current }) {
  return (
    <form method="post" action="/try/enter" className="showcase-role-form">
      <input type="hidden" name="role" value={role} />
      <button className="showcase-role" type="submit" aria-current={current === role ? "true" : undefined} disabled={current === role}>
        {ENTER_AS[role]}
      </button>
    </form>
  );
}

export function ShowcaseRolePick() {
  return (
    <section className="landing-guild showcase-pick" id="showcase-pick" aria-label="샘플 길드 역할 고르기">
      <strong>샘플 길드 (합성 데이터)</strong>
      {SHOWCASE_ROLES.map((role) => (
        <div className="showcase-pick-row" key={role}>
          <RoleButton role={role} current="" />
          <span className="landing-copy">{ROLE_COPY[role]}</span>
        </div>
      ))}
    </section>
  );
}

export function ShowcaseBanner({ role }) {
  const current = SHOWCASE_ROLES.includes(role) ? role : "member";
  return (
    <div className={s.wrap}>
      <div className={s.strip} id="showcase-banner" role="note" data-role={current}>
        <span className={s.label}><b>샘플 길드</b> · 합성 데이터</span>
        <span className={s.segment} role="group" aria-label="역할 바꾸기">
          {SHOWCASE_ROLES.map((item) => (
            <form key={item} method="post" action="/try/enter" className={s.segForm}>
              <input type="hidden" name="role" value={item} />
              <button className={s.seg} type="submit"
                aria-current={item === current ? "true" : undefined}
                disabled={item === current}
                aria-label={`${SHOWCASE_ROLE_LABEL[item]}로 보기`}>
                {SHOWCASE_ROLE_LABEL[item]}
              </button>
            </form>
          ))}
        </span>
      </div>
      <ShowcaseHint role={current} />
    </div>
  );
}
