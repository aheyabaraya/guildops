import { ChatLauncher } from "./ChatLauncher";
import { BidArea } from "./BidArea";
import {
  ApproveArea,
  BankArea,
  GuildArea,
  HomeArea,
  IntakeArea,
  MemoArea,
  PeriodNav,
  PlaceholderArea,
  PowerArea,
  RaidArea,
} from "./areas";
import { DEMO } from "../lib/data/fixture";
import {
  ENTER_LABEL,
  GAMES,
  ROLE_LABEL,
  ROLES,
  ZEUS,
  noticeText,
  one,
  replyText,
} from "../lib/fixture";
import { fixtureModel, liveModel } from "../lib/model";
import { AREAS, MAIN_AREAS, PERIODS, faceHref, linkState, resolveView } from "../lib/query";

function TopBar({ guild, role, state, gameLabel, character, signedIn }) {
  const spec = PERIODS[state.period];
  const extras = Object.entries(AREAS).filter(([id, meta]) => !MAIN_AREAS.includes(id) && meta.roles.includes(role));
  return (
    <header className="topbar" id="topbar">
      <span className="pill">
        길드 <b>{gameLabel}</b>
      </span>
      <span className="pill">
        내 캐릭터 <b>{character}</b>
      </span>
      <PeriodNav guild={guild} state={state} />
      <span className="pill" id="range">
        {spec.range}
      </span>
      <span className="spacer" />
      {extras.length ? (
        <span className="top-extra">
          {extras.map(([id, meta]) => (
            <a key={id} className="pill" href={faceHref(guild, { ...state, area: id, tab: "", sort: "" })}>
              {meta.label}
            </a>
          ))}
        </span>
      ) : null}
      <span className="pill">{`${ROLE_LABEL[role]}으로 보는 중`}</span>
      {signedIn ? (
        <form method="post" action="/logout">
          <button className="pill" type="submit">
            나가기
          </button>
        </form>
      ) : null}
    </header>
  );
}

function AreaNav({ guild, role, state }) {
  const extras = Object.entries(AREAS).filter(([id, meta]) => !MAIN_AREAS.includes(id) && meta.roles.includes(role));
  return (
    <nav className="area-nav" id="area-nav">
      <a className="brand" href="/">
        GuildOps
      </a>
      {MAIN_AREAS.map((id) => (
        <a
          key={id}
          className="nav-main"
          href={faceHref(guild, { ...state, area: id, tab: "", sort: "" })}
          aria-current={state.area === id ? "page" : undefined}
        >
          <span className="nav-full">{AREAS[id].label}</span>
          <span className="nav-short">{AREAS[id].short}</span>
        </a>
      ))}
      {extras.length ? <span className="nav-group nav-extra">{role === "operator" ? "총무" : "승인자"}</span> : null}
      {extras.map(([id, meta]) => (
        <a
          key={id}
          className="nav-extra"
          href={faceHref(guild, { ...state, area: id, tab: "", sort: "" })}
          aria-current={state.area === id ? "page" : undefined}
        >
          {meta.label}
        </a>
      ))}
    </nav>
  );
}

function RolePick({ guild }) {
  const game = GAMES.find((item) => item.id === guild);
  return (
    <div className="workspace">
      <main id="entry">
        <h1>{game ? game.label : "길드"} 역할을 고르고 들어가요.</h1>
        {ROLES.map((role) => (
          <div className="entry-row" key={role}>
            <span>{ROLE_LABEL[role]}</span>
            <a href={faceHref(guild, { role })}>{ENTER_LABEL[role]}</a>
          </div>
        ))}
      </main>
    </div>
  );
}

function EmptyGuild() {
  return (
    <div className="workspace">
      <main>
        <h1>이 길드 칸은 아직 이 면에 없어요.</h1>
        <p className="sub">
          <a href="/">입장으로 돌아가요</a>
        </p>
      </main>
    </div>
  );
}

function WorkBody({ guild, role, view, state, model, frame, extras }) {
  if (view.area === "guild") return <GuildArea guild={guild} state={state} model={model} tab={view.tab} />;
  if (view.area === "bank") return <BankArea guild={guild} state={state} model={model} tab={view.tab} frame={frame} />;
  if (view.area === "memo") return <MemoArea model={model} />;
  if (view.area === "raid") return <RaidArea guild={guild} role={role} model={model} extras={{ ...extras, period: state.period }} />;
  if (view.area === "intake") return <IntakeArea guild={guild} role={role} />;
  if (view.area === "rules") return <PlaceholderArea title="길드 규칙" />;
  if (view.area === "power") return <PowerArea guild={guild} role={role} extras={{ ...extras, period: state.period }} />;
  if (view.area === "approve") return <ApproveArea guild={guild} extras={extras} />;
  if (view.area === "bid") return <BidArea guild={guild} role={role} state={state} />;
  return <HomeArea model={model} />;
}

function InviteForm({ guild, role }) {
  return (
    <form className="invite-form" method="post" action={`/g/${guild}/invites`}>
      <input type="hidden" name="role" value={role} />
      <label>
        초대 역할
        <select name="invite_role" defaultValue="member">
          <option value="member">구성원</option>
          <option value="approver">승인자</option>
          <option value="operator">총무</option>
        </select>
      </label>
      <button className="btn" type="submit">
        초대 링크 만들기
      </button>
    </form>
  );
}

export function GuildFace({ guild, query, frame, signedIn, extras }) {
  const role = one(query.role);
  const notice = noticeText(one(query.notice), one(query.loaded), one(query.records));
  const reply = replyText(one(query.reply), one(query.event));

  if (!ROLES.includes(role)) return <RolePick guild={guild} />;

  const live = Boolean(frame && frame.ok);
  if (!live && guild !== ZEUS && guild !== DEMO) return <EmptyGuild />;

  const view = resolveView(query, role, live ? frame : null);
  const state = linkState(role, view, query);
  const model = live ? liveModel(frame, view) : fixtureModel(view);
  const gameLabel = model.gameLabel;

  return (
    <div className="app">
      <AreaNav guild={guild} role={role} state={state} />
      <div className="workspace">
        <TopBar guild={guild} role={role} state={state} gameLabel={gameLabel} character={model.me} signedIn={signedIn} />
        <main>
          {notice ? <p id="notice" className="notice">{notice}</p> : null}
          {model.emptyFrame ? <p id="empty-frame">시트가 없어도 같은 틀이에요.</p> : null}
          {(model.gaps || []).map((item) => (
            <p key={item} className="gap-line">
              {item}
            </p>
          ))}
          <WorkBody guild={guild} role={role} view={view} state={state} model={model} frame={live ? frame : null} extras={extras || {}} />
          {role === "operator" ? <InviteForm guild={guild} role={role} /> : null}
        </main>
      </div>
      <ChatLauncher
        action={`/g/${guild}/chat`}
        role={role}
        area={view.area}
        tab={view.tab}
        period={view.period}
        reply={reply}
        event={one(query.event)}
        defaultOpen={Boolean(reply)}
      />
    </div>
  );
}
