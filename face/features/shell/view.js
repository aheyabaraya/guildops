import Link from "next/link";

import { ChatLauncher } from "../../components/ChatLauncher";
import { DEMO } from "../../lib/data/fixture";
import { liveAreaData } from "../../lib/data/live-payload";
import { liveModel } from "../../lib/model";
import { formatRange } from "../../lib/display";
import {
  ENTER_LABEL,
  GAMES,
  ROLE_LABEL,
  ROLES,
  ZEUS,
  noticeText,
  one,
  replyText,
} from "../../lib/fixture";
import { AREAS, MAIN_AREAS, faceHref, linkState } from "../../lib/query";
import { HomeArea } from "../home/view";
import { GuildArea } from "../guild/view";
import { BankArea } from "../bank/view";
import { MemoArea } from "../memo/view";
import { BidArea } from "../bid/server";
import { IntakeArea } from "../intake/view";
import { ApproveArea, PlaceholderArea, PowerArea, RaidArea } from "../staff/view";
import { AreaNav } from "./AreaNav";
import { PeriodNav } from "./PeriodNav";

function TopBar({ guild, role, state, gameLabel, character, signedIn, rangeText }) {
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
        {rangeText}
      </span>
      <span className="spacer" />
      {extras.length ? (
        <span className="top-extra">
          {extras.map(([id, meta]) => (
            <Link key={id} className="pill" href={faceHref(guild, { ...state, area: id, tab: "", sort: "" })} prefetch data-nav="area">
              {meta.label}
            </Link>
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

function WorkBody({ guild, role, view, state, data, frame, extras, emptyFrame, people }) {
  if (view.area === "guild") return <GuildArea guild={guild} state={state} data={data} tab={view.tab} />;
  if (view.area === "bank") return <BankArea guild={guild} state={state} data={data} tab={view.tab} frame={frame} />;
  if (view.area === "memo") return <MemoArea data={data} />;
  if (view.area === "raid") return <RaidArea guild={guild} role={role} people={people} extras={{ ...extras, period: state.period }} />;
  if (view.area === "intake") return <IntakeArea guild={guild} role={role} />;
  if (view.area === "rules") return <PlaceholderArea title="길드 규칙" />;
  if (view.area === "power") return <PowerArea guild={guild} role={role} extras={{ ...extras, period: state.period }} />;
  if (view.area === "approve") return <ApproveArea guild={guild} extras={extras} />;
  if (view.area === "bid") return <BidArea guild={guild} role={role} state={state} />;
  return <HomeArea data={data} emptyFrame={emptyFrame} />;
}

export function GuildFace({ payload, query, view, extras, frame, signedIn }) {
  const role = payload?.role || one(query.role);
  const notice = noticeText(one(query.notice), one(query.loaded), one(query.records));
  const reply = replyText(one(query.reply), one(query.event));
  const guild = payload?.guild?.slug || one(query.guild);

  if (!ROLES.includes(role)) return <RolePick guild={guild} />;

  const live = Boolean(frame && frame.ok);
  if (!live && guild !== ZEUS && guild !== DEMO) return <EmptyGuild />;

  const state = linkState(role, view, query);
  let data = payload.data;
  let emptyFrame = false;
  let gaps = [];
  let gameLabel = payload.guild?.name || "길드";
  let character = payload.me?.name || "아직 연결 전";
  let people = extras?.roster || [];

  if (live) {
    const model = liveModel(frame, view);
    data = liveAreaData(frame, view);
    emptyFrame = Boolean(model.emptyFrame);
    gaps = model.gaps || [];
    gameLabel = model.gameLabel;
    character = model.me;
    people = model.people || people;
  }

  return (
    <div className="app">
      <AreaNav guild={guild} role={role} state={state} />
      <div className="workspace">
        <TopBar
          guild={guild}
          role={role}
          state={state}
          gameLabel={gameLabel}
          character={character}
          signedIn={signedIn}
          rangeText={formatRange(payload.range)}
        />
        <main>
          {notice ? <p id="notice" className="notice">{notice}</p> : null}
          {emptyFrame ? <p id="empty-frame">시트가 없어도 같은 틀이에요.</p> : null}
          {gaps.map((item) => (
            <p key={item} className="gap-line">
              {item}
            </p>
          ))}
          <WorkBody
            guild={guild}
            role={role}
            view={view}
            state={state}
            data={data}
            frame={live ? frame : null}
            extras={extras || {}}
            emptyFrame={emptyFrame}
            people={people}
          />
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
