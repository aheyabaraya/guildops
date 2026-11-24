import { ENTER_LABEL, GAMES, ROLES } from "../lib/fixture";

export default function EntryPage() {
  return (
    <main className="landing" id="entry">
      <p className="landing-name">GuildOps</p>
      <h1>길드 분배와 잔고를 보는 화면이에요.</h1>
      <p className="landing-lead">
        구성원은 이번 주 분배, 참여, 잔고를 확인해요. 총무는 참석과 내판가를 적어요. 승인자는 초안을 봐요.
      </p>
      <p className="landing-note">Discord 로그인은 없어요. 지금은 길드를 고르고 역할로 들어가요.</p>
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
    </main>
  );
}
