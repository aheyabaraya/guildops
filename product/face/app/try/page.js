import { ShowcaseRolePick } from "../../features/shell/ShowcaseBanner";

export const dynamic = "force-dynamic";

export const metadata = { title: "GuildOps 샘플 길드" };

// D107: the stable entry for the portfolio. No invite; the guild behind it is synthetic only (D56).
export default function TryPage() {
  return (
    <main className="landing" id="try">
      <p className="landing-name">GuildOps</p>
      <h1>샘플 길드로 들어가 봐요.</h1>
      <p className="landing-lead">
        합성 데이터로 만든 길드예요. 시트 분석, 명단, 분배 비율, 정산과 원장, 경매, 스크린샷 읽기, 총무 AI 대화가 이미 한 바퀴 돌아 있어요.
        역할을 골라 그 사람의 화면을 보고, 직접 눌러 볼 수도 있어요.
      </p>
      <ShowcaseRolePick />
      <p className="landing-note">
        초대 없이 들어가는 세션은 두 시간이고, 이 샘플 길드만 열려요. 실제 길드는 총무가 보낸 초대 링크로만 들어가요.
      </p>
      <p className="landing-note">AI 호출(시트 분석, 총무 AI, 스크린샷 읽기)은 하루 횟수가 정해져 있어요.</p>
    </main>
  );
}
