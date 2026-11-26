export default function UnauthorizedPage() {
  return (
    <main className="logged-out" id="logged-out">
      <p className="landing-name">GuildOps</p>
      <h1>세션이 없어요</h1>
      <p>총무가 보낸 링크로 들어와요. 데모 길드는 로그인 없이 볼 수 있어요.</p>
      <p>
        <a className="btn" href="/">
          입장으로 돌아가요
        </a>
      </p>
    </main>
  );
}
