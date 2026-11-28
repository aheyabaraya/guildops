// Rerun button rules and the sentences for the job server's answers (B4, stream A's A19 contract).
// Pure. The button shows only when the newest run waits for review with a classification failure,
// and the job id is known. A 409 detail becomes a sentence; a 404 asks for a reload.

export function canRerun(job) {
  return Boolean(job && job.can_rerun && job.job_id);
}

export function rerunMessage(status, detail = "") {
  if (status === 409) {
    if (detail === "not_waiting_for_review") return "검토 대기 상태가 아니라서 다시 분류할 수 없어요.";
    if (detail === "model_off") return "모델 호출이 꺼져 있어요. 모델 설정을 켠 뒤 다시 눌러 주세요.";
    if (detail === "job_active") return "이 길드에 진행 중인 작업이 있어요. 끝난 뒤 다시 눌러 주세요.";
    return "지금은 다시 분류할 수 없어요.";
  }
  if (status === 404) return "작업을 찾지 못했어요. 화면을 새로 고쳐 주세요.";
  if (status === 401) return "작업 서버 인증이 맞지 않아요. 총무 설정을 확인해 주세요.";
  if (status === 503) return "작업 서버에 연결하지 못했어요. 지금은 다시 분류할 수 없어요.";
  return "다시 분류 요청을 처리하지 못했어요.";
}
