// The sentence the intake screen shows after a queued upload (plan 23). Client-safe: no environment access.
export function wakeNotice(wake) {
  if (wake === "sent") return "시트를 작업 대기열에 올렸어요. 분석이 끝나면 접수 작업에 결과가 보여요.";
  if (wake === "pending") return "시트를 작업 대기열에 올렸어요. 작업 서버가 켜지는 중이에요. 잠시 뒤 새로 고쳐 주세요.";
  return "시트를 작업 대기열에 올렸어요. 작업 서버를 깨우지 못해 작업은 대기로 남았어요. 이 화면을 다시 열면 다시 깨워요.";
}
