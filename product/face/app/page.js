import { DEMO } from "../lib/data/fixture";
import { ENTER_LABEL, GAMES, ROLES } from "../lib/fixture";
import { allowDevRoleOverride } from "../lib/data/session";

export const dynamic = "force-dynamic";

export default function EntryPage() {
  // Role-pick links exist only in local fixture mode. Production uses invite sessions (D62).
  const devRoles = allowDevRoleOverride();
  return (
    <main className="landing" id="entry">
      <p className="landing-name">GuildOps</p>
      <h1>길드 분배와 잔고를 보는 화면이에요.</h1>
      <p className="landing-lead">
        구성원은 이번 주 분배, 참여, 잔고를 확인해요. 총무는 참석과 내판가를 적어요. 승인자는 초안을 봐요.
      </p>
      <p className="landing-note">Discord 로그인은 없어요.</p>
      <p className="landing-note">
        데모 길드는 로그인 없이 둘러볼 수 있어요. 실제 길드는 총무가 보낸 링크로 들어가고, 한 번 더 확인한 뒤에 세션이 생겨요.
      </p>
      <section className="landing-guild">
        <strong>데모 길드</strong>
        <p className="landing-copy">세션 없이 구성원 화면만 봐요. 쓰기는 막혀 있어요.</p>
        <span>
          <a href={`/g/${DEMO}`}>데모 길드 둘러보기</a>
        </span>
      </section>
      {devRoles ? (
        <div className="landing-dev">
          <p className="landing-note">아래 역할 고르기는 로컬 합성 화면에서만 열려요.</p>
          {GAMES.map((game) => (
            <section className="landing-guild" key={game.id}>
              <strong>{game.label}</strong>
              <span>
                {ROLES.map((role) => (
                  <a key={role} href={`/g/${game.id}?role=${role}`}>
                    {ENTER_LABEL[role]}
                  </a>
                ))}
              </span>
            </section>
          ))}
        </div>
      ) : null}
    </main>
  );
}
