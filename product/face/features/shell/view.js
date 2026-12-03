import { ShowcaseBanner } from "./ShowcaseBanner";

import { AssistantChat } from "../assistant/client/AssistantChat";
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
} from "../../lib/fixture";
import { AREAS, faceHref, linkState } from "../../lib/query";
import { HomeArea } from "../home/view";
import { GuildArea } from "../guild/view";
import { BankArea } from "../bank/view";
import { MemoArea } from "../memo/view";
import { BidArea } from "../bid/server";
import { IntakeArea } from "../intake/view";
import { ApproveArea, PlaceholderArea, PowerArea, RaidArea } from "../staff/view";
import { PostConfirm, TasksArea } from "../tasks/view";
import { AreaNav, RecordMenu } from "./AreaNav";
import { InviteForm } from "./InviteForm";
import { InviteSheet } from "./InviteSheet";
import { WelcomeHint } from "./WelcomeHint";
import s from "./shell.module.css";
import { PeriodNav } from "./PeriodNav";
import { BoundSheets } from "./BoundSheets";
import { JobsPanel } from "../intake/JobsPanel";
import { FreshBanner } from "./FreshBanner";
import { memberSourceBlocks, screenKey } from "../../lib/binding/blocks.js";
import { guildGate } from "../../lib/fresh-guild.js";

export { InviteForm };

// D110 (P1-1): one line at every width — where you are · period · 나가기. On a phone the place is the guild name and
// the date range is dropped (the period buttons stay); the role and character sit in the side menu on a desktop.
function LocationBar({ guild, role, state, gameLabel, rangeText, signedIn }) {
  const areaLabel = AREAS[state.area]?.label || "";
  return (
    <header className={`topbar ${s.bar}`} id="topbar">
      <p className={s.place} id="loc">
        <b>{gameLabel}</b>
        <span className={s.placeArea}>{areaLabel ? ` / ${areaLabel}` : ""}</span>
      </p>
      <div className={`viewbar-inline ${s.period}`} id="viewbar">
        <PeriodNav guild={guild} state={state} />
        <span className={s.range} id="range">
          {rangeText}
        </span>
      </div>
      {signedIn ? (
        <form className={s.leave} method="post" action="/logout">
          <button className="pill" type="submit" aria-label="나가기">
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
      <main className="landing" id="entry">
        <p className="landing-name">GuildOps</p>
        <h1>{game ? game.label : "길드"} 역할을 고르고 들어가요.</h1>
        <p className="landing-note">이 역할 고르기는 로컬 합성 화면에서만 열려요.</p>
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
      <main className="logged-out">
        <p className="landing-name">GuildOps</p>
        <h1>이 길드 칸은 아직 이 면에 없어요.</h1>
        <p className="sub">
          <a className="btn" href="/">
            입장으로 돌아가요
          </a>
        </p>
      </main>
    </div>
  );
}

function WorkBody({ guild, role, game, view, state, data, frame, extras, emptyFrame, people, noticeCode, auctionFailed, recordEvent }) {
  if (view.area === "guild") {
    return (
      <>
        {/* D110 (P0-6) interim slot: 「초대」 above 명단 until S-B's 명단 header renders <InviteSheet> itself. */}
        {view.tab === "roster" ? (
          <InviteSheet guild={guild} role={role} isAdmin={Boolean(extras?.isAdmin)} characters={extras?.memberLinks?.unowned ?? null} />
        ) : null}
        <GuildArea guild={guild} role={role} state={state} data={data} tab={view.tab} people={people} ratio={extras?.ratio} ratioResults={extras?.ratioResults} openEvent={recordEvent} bound={extras?.bound} sheetPower={extras?.sheetPower} memberLinks={extras?.memberLinks ?? null} />
      </>
    );
  }
  if (view.area === "bank") {
    return <BankArea guild={guild} role={role} game={game} state={state} data={data} tab={view.tab} frame={frame} />;
  }
  if (view.area === "tasks") {
    return (
      <>
        {/* D110: on a phone 「＋ 기록하기」 sits at the top of 할 일 (no floating button next to the AI modal, L2). */}
        <RecordMenu guild={guild} role={role} state={state} id="record-top" className={s.recordTop} />
        <TasksArea guild={guild} role={role} state={state} live={Boolean(frame)} />
      </>
    );
  }
  if (view.area === "memo") return <MemoArea data={data} role={role} />;
  if (view.area === "raid") return <RaidArea guild={guild} role={role} people={people} extras={{ ...extras, period: state.period, notice: noticeCode, auctionFailed, recordEvent }} />;
  if (view.area === "intake") return <IntakeArea guild={guild} role={role} job={extras?.jobs} sheetLink={extras?.sheetLink ?? null} linkEnabled={Boolean(extras?.rerunEnabled)} />;
  if (view.area === "rules") return <PlaceholderArea title="길드 규칙" />;
  if (view.area === "power") return <PowerArea guild={guild} role={role} extras={{ ...extras, period: state.period }} />;
  if (view.area === "approve") {
    return (
      <>
        <ApproveArea guild={guild} extras={extras} />
        <PostConfirm guild={guild} role={role} state={state} live={Boolean(frame)} />
      </>
    );
  }
  if (view.area === "bid") return <BidArea guild={guild} role={role} state={state} />;
  return <HomeArea guild={guild} role={role} state={state} data={data} emptyFrame={emptyFrame} sheetPower={extras?.sheetPower} />;
}

// Which CSV a screen offers (B5). Staff and members both get the link; the server limits the rows.
function exportKindFor(view) {
  const key = screenKey(view);
  return { "guild/raids": "participation", "bank/split": "splits", "bank/ledger": "ledger", "bank/personal": "balances" }[key] || "";
}

export function GuildFace({ payload, query, view, extras, frame, signedIn }) {
  const role = payload?.role || one(query.role);
  const notice = noticeText(one(query.notice), one(query.loaded), one(query.records));
  const guild = payload?.guild?.slug || one(query.guild);

  if (!ROLES.includes(role)) return <RolePick guild={guild} />;

  const live = Boolean(frame && frame.ok);
  // A guild with confirmed sheet results (B3) has a real page even without the LIVE frame.
  // D96: tables kept from a member (only their own rows reach them) still mean a sheet is confirmed.
  const hasBound =
    Boolean(extras?.bound?.blocks?.length) || Boolean(extras?.bound?.memberScope?.hiddenScreens?.length) || Boolean(extras?.ratio);
  // A brand-new guild has no sheet yet. Staff still get the page, so the first sheet can go in (QA 2026-12-01);
  // a member has nothing to see until a sheet is confirmed.
  const gate = guildGate({ guild, role, live, hasBound });
  // D96 (QA 2026-12-01 #2): a member's 원본 보기 draws every table that reached them (only their own rows); the note is
  // the one SourceTabs shows above.
  const memberSource = Boolean(extras?.bound?.memberScope) && screenKey(view) === "guild/source";
  // D107: the showcase keeps its banner (role switch) even before a sheet is confirmed.
  if (gate === "empty" && extras?.showcase) {
    return (
      <>
        <ShowcaseBanner role={role} />
        <EmptyGuild />
      </>
    );
  }
  if (gate === "empty") return <EmptyGuild />;
  const fresh = gate === "fresh";

  const state = linkState(role, view, query);
  let data = payload.data;
  let emptyFrame = fresh;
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
      <AreaNav
        guild={guild}
        role={role}
        state={state}
        gameLabel={gameLabel}
        character={character}
        pendingRuns={extras?.pendingRuns ?? null}
        candidates={Array.isArray(data?.sheet_candidates) ? data.sheet_candidates : null}
        live={live}
      />
      <div className="workspace">
        <div className="shell-head">
          <LocationBar
            guild={guild}
            role={role}
            state={state}
            gameLabel={gameLabel}
            rangeText={formatRange(payload.range)}
            signedIn={signedIn}
          />
        </div>
        <main>
          {extras?.showcase ? <ShowcaseBanner role={role} /> : null}
          {one(query.welcome) === "1" && view.area === "home" ? (
            <WelcomeHint character={payload.me?.name || ""} guildName={gameLabel} role={role} />
          ) : null}
          {notice ? <p id="notice" className="notice">{notice}</p> : null}
          {fresh && view.area !== "intake" ? (
            <FreshBanner href={role === "operator" ? faceHref(guild, { ...state, area: "intake", tab: "", sort: "" }) : null} />
          ) : null}
          {gaps.map((item) => (
            <p key={item} className="gap-line">
              {item}
            </p>
          ))}
          <WorkBody
            guild={guild}
            role={role}
            game={payload.guild?.game || ""}
            view={view}
            state={state}
            data={data}
            frame={live ? frame : null}
            extras={extras || {}}
            emptyFrame={emptyFrame}
            people={people}
            noticeCode={one(query.notice)}
            auctionFailed={one(query.auction_failed)}
            recordEvent={one(query.record_event)}
          />
          {extras?.jobs !== undefined && view.area === "intake" && role === "operator" ? (
            <details id="intake-record" className="ui-fold jobs-fold" open={Boolean(one(query.job)) || undefined}>
              <summary>기록</summary>
              <JobsPanel
                guild={guild}
                role={role}
                job={extras.jobs}
                list={extras.jobList}
                missing={Boolean(extras.jobMissing)}
                ratioApplied={typeof extras.ratioApplied === "boolean" ? extras.ratioApplied : null}
                rerunEnabled={Boolean(extras.rerunEnabled)}
              />
            </details>
          ) : null}
          {exportKindFor(view) ? (
            <p className="export-row">
              <a className="export-link" href={`/g/${guild}/export?kind=${exportKindFor(view)}&period=${one(query.period) || "7d"}`} download>
                CSV 내려받기
              </a>
            </p>
          ) : null}
          {extras?.bound ? (
            <BoundSheets
              blocks={memberSource ? memberSourceBlocks(extras.bound.blocks) : extras.bound.blocks}
              sourceOnly={extras.bound.sourceOnly}
              memberScope={memberSource ? null : extras.bound.memberScope || null}
              screen={screenKey(view)}
            />
          ) : null}
        </main>
      </div>
      {/* D109: one AI chat modal for every role, fixed at the bottom-right. The scope comes from the session's role. */}
      {guild !== DEMO ? (
        <AssistantChat
          guild={guild}
          guildLabel={gameLabel}
          role={role}
          roleHint={one(query.role) || ""}
          period={view.period || ""}
          hasSheet={hasBound}
        />
      ) : null}
    </div>
  );
}
