export default function ForbiddenPage() {
  return (
    <main className="denied" id="denied">
      <p>이 세션은 이 길드를 볼 수 없어요.</p>
      <p>
        <a href="/">입장으로 돌아가요</a>
      </p>
    </main>
  );
}
