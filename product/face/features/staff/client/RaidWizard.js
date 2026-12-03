"use client";

import { useRef, useState } from "react";

import { PrimaryButton, SecondaryButton } from "../../../components/ui/Button";
import { ContentKindField } from "../../../components/ui/ContentKindField";
import { StepIndicator } from "../../../components/ui/StepIndicator";
import { SPLIT_METHODS } from "../../../lib/data/splits";
import { personLabel } from "../../../lib/labels";
import {
  RAID_STEPS,
  bindParticipant,
  canAdvance,
  emptyWizardState,
  mergeReads,
  photoChips,
  setContentKind,
  toConfirmFields,
} from "../../../lib/raid-wizard.js";
import css from "../Staff.module.css";

export function participantRowProps(row) {
  if (row?.unknown) return { "data-unsure": "true", chip: "누구인지 몰라요" };
  return {};
}

const MAX_IMAGES = 3;

function HiddenRows({ fields }) {
  return (fields.rows || []).map((row, index) => (
    <span key={`${row.row_kind}-${index}`}>
      <input type="hidden" name="row_kind" value={row.row_kind || ""} />
      <input type="hidden" name="row_text" value={row.row_text || ""} />
      <input type="hidden" name="row_name" value={row.row_name || ""} />
      <input type="hidden" name="row_character" value={row.row_character || ""} />
      <input type="hidden" name="row_grade" value={row.row_grade || ""} />
      <input type="hidden" name="row_category" value={row.row_category || ""} />
      <input type="hidden" name="row_qty" value={row.row_qty ?? ""} />
      <input type="hidden" name="row_sale" value={row.row_sale ?? ""} />
      <input type="hidden" name="row_confidence" value={row.row_confidence || ""} />
      <input type="hidden" name="row_power" value={row.row_power || ""} />
    </span>
  ));
}

export function RaidWizard({
  guild,
  role,
  period,
  people,
  splitMethod,
  methods,
  grades,
  categories,
  readDisabled,
  layout,
}) {
  const inputRef = useRef(null);
  const layoutGroups = layout?.status === "ok" ? layout.groups : [];
  const [groupId, setGroupId] = useState(() => layout?.defaultGroup || (layoutGroups.length === 1 ? layoutGroups[0].id : ""));
  const [values, setValues] = useState({});
  const [total, setTotal] = useState("");
  const selectedGroup = layoutGroups.find((group) => group.id === groupId) || null;
  const derivedPicked = Boolean(selectedGroup && selectedGroup.acceptsTotal);
  const zoneRef = useRef(null);
  const [step, setStep] = useState(1);
  const [kindHint, setKindHint] = useState("participation");
  const [reading, setReading] = useState(false);
  const [message, setMessage] = useState("");
  const [state, setState] = useState(() =>
    emptyWizardState({
      roster: people || [],
      grades: grades || [],
      categories: categories || [],
      splitMethod: splitMethod || "equal_split",
      readDisabled: Boolean(readDisabled),
    }),
  );

  const chips = photoChips(state);
  const fields = toConfirmFields(state);
  const disabled = Boolean(state.readDisabled);

  function setKind(next) {
    setKindHint(next);
  }

  function onToggleKey(event) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight" && event.key !== "ArrowUp" && event.key !== "ArrowDown") {
      return;
    }
    event.preventDefault();
    setKindHint((current) => (current === "participation" ? "loot" : "participation"));
  }

  async function readFiles(fileList) {
    if (disabled || reading) return;
    const picked = Array.from(fileList || []).slice(0, MAX_IMAGES);
    if (!picked.length) return;
    const form = new FormData();
    form.set("role", role);
    form.set("kind_hint", kindHint);
    form.set("period", period || "7d");
    for (const file of picked) form.append("image", file);
    setReading(true);
    setMessage("");
    try {
      const response = await fetch(`/g/${guild}/screenshot?format=json`, {
        method: "POST",
        body: form,
        credentials: "same-origin",
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data || data.ok === false) {
        setMessage((data && data.error) || "사진을 읽지 못했어요");
        return;
      }
      setState((current) => mergeReads(current, kindHint, data, picked.length));
    } catch {
      setMessage("사진을 읽지 못했어요");
    } finally {
      setReading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function assignFiles(fileList) {
    readFiles(fileList);
  }

  function addParticipant() {
    setState((current) => {
      const id = `p-${current.nextId}`;
      return {
        ...current,
        nextId: current.nextId + 1,
        participants: [
          ...current.participants,
          bindParticipant({ id, name: "", text: "", included: false, unknown: true }, current.roster),
        ],
      };
    });
  }

  function addItem() {
    setState((current) => ({
      ...current,
      nextId: current.nextId + 1,
      items: [
        ...current.items,
        { id: `i-${current.nextId}`, name: "", grade: "", category: "", quantity: 1, saleMinor: "" },
      ],
    }));
  }

  function patchParticipant(id, patch) {
    setState((current) => ({
      ...current,
      participants: current.participants.map((row) => {
        if (row.id !== id) return row;
        return bindParticipant({ ...row, ...patch }, current.roster);
      }),
    }));
  }

  function patchItem(id, patch) {
    setState((current) => ({
      ...current,
      items: current.items.map((row) => (row.id === id ? { ...row, ...patch } : row)),
    }));
  }

  return (
    <div id="raid-wizard" className="raid-wizard" data-step={step}>
      <StepIndicator steps={RAID_STEPS} current={step - 1} />
      {step === 1 ? (
        <div className="raid-wizard-panel">
          <ContentKindField
            idPrefix="wizard-content-kind"
            value={state.contentKind}
            onChange={(kind) => setState((current) => setContentKind(current, kind))}
          />
          <div id="screenshot-drop" className="raid-wizard-shot">
            <div
              className="raid-wizard-toggle"
              role="radiogroup"
              aria-label="이 사진은"
              onKeyDown={onToggleKey}
            >
              <label className={kindHint === "participation" ? "is-selected" : undefined}>
                <input
                  type="radio"
                  name="kind_hint"
                  value="participation"
                  checked={kindHint === "participation"}
                  onChange={() => setKind("participation")}
                />
                참여 명단
              </label>
              <label className={kindHint === "loot" ? "is-selected" : undefined}>
                <input
                  type="radio"
                  name="kind_hint"
                  value="loot"
                  checked={kindHint === "loot"}
                  onChange={() => setKind("loot")}
                />
                아이템
              </label>
            </div>
            {disabled ? (
              <p id="screenshot-disabled">이 배포본에서는 아직 사진 읽기를 쓰지 않아요. 위에서 「직접 적기」를 골라 적어 주세요.</p>
            ) : null}
            <label
              ref={zoneRef}
              className="drop drop-zone raid-wizard-dropzone"
              tabIndex={0}
              aria-busy={reading ? "true" : undefined}
              onKeyDown={(event) => {
                if (event.key !== "Enter" && event.key !== " ") return;
                event.preventDefault();
                inputRef.current?.click();
              }}
              onDragOver={(event) => {
                event.preventDefault();
                zoneRef.current?.classList.add("drop-over");
              }}
              onDragLeave={() => zoneRef.current?.classList.remove("drop-over")}
              onDrop={(event) => {
                event.preventDefault();
                zoneRef.current?.classList.remove("drop-over");
                assignFiles(event.dataTransfer.files);
              }}
              onPaste={(event) => {
                const files = event.clipboardData?.files;
                if (files?.length) {
                  event.preventDefault();
                  assignFiles(files);
                }
              }}
            >
              <span className="drop-desktop">사진을 끌어다 놓거나 눌러서 고르세요</span>
              <span className="drop-mobile">사진 올리기</span>
              <input
                ref={inputRef}
                className="drop-input"
                type="file"
                name="image"
                accept="image/*"
                multiple
                disabled={disabled || reading}
                onChange={(event) => {
                  if (event.target.files?.length) assignFiles(event.target.files);
                }}
              />
            </label>
          </div>
          {chips.length ? (
            <ul className="raid-wizard-chips">
              {chips.map((chip) => (
                <li key={chip} className="raid-wizard-chip">
                  {chip}
                </li>
              ))}
            </ul>
          ) : null}
          {message ? <p className="raid-wizard-message">{message}</p> : null}
        </div>
      ) : null}
      {step === 2 ? (
        <div className="raid-wizard-panel">
          {disabled ? (
            <p id="screenshot-disabled">이 배포본에서는 아직 사진 읽기를 쓰지 않아요. 위에서 「직접 적기」를 골라 적어 주세요.</p>
          ) : null}
          <div className="raid-wizard-list">
            <section className="raid-wizard-group">
              <h2>참여자</h2>
              {state.participants.length ? (
                <p data-read-summary="">
                  {`읽은 참석자 ${state.participants.length}명 · 확인할 줄 ${state.participants.filter((row) => row.unknown).length}개`}
                </p>
              ) : null}
              {state.participants.length ? (
                state.participants.map((row) => {
                  const unsure = participantRowProps(row);
                  return (
                  <div
                    className={row.unknown ? `raid-wizard-row ${css.unsure}` : "raid-wizard-row"}
                    data-unsure={unsure["data-unsure"]}
                    key={row.id}
                  >
                    <label>
                      이름
                      <select
                        value={row.unknown ? "" : row.name}
                        onChange={(event) => patchParticipant(row.id, { name: event.target.value, included: true })}
                      >
                        <option value="">누구인지 몰라요</option>
                        {(state.roster || []).map((person) => (
                          <option key={person.id} value={person.name}>
                            {person.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    {unsure.chip ? <span className={`unknown-chip ${css.unknownChip}`}>{unsure.chip}</span> : null}
                    <label>
                      <input
                        type="checkbox"
                        aria-label={`${personLabel(row)} 포함`}
                        checked={Boolean(row.included)}
                        onChange={(event) => patchParticipant(row.id, { included: event.target.checked })}
                      />
                      포함
                    </label>
                    <SecondaryButton type="button" onClick={() => setState((current) => ({ ...current, participants: current.participants.filter((item) => item.id !== row.id) }))}>
                      지우기
                    </SecondaryButton>
                  </div>
                  );
                })
              ) : (
                <p className="sub">읽은 줄이 없어요. 줄을 추가할 수 있어요.</p>
              )}
              <SecondaryButton type="button" onClick={addParticipant}>
                줄 추가
              </SecondaryButton>
            </section>
            <section className="raid-wizard-group">
              <h2>아이템</h2>
              {state.items.length ? (
                state.items.map((row) => (
                  <div className="raid-wizard-row" key={row.id}>
                    <label>
                      이름
                      <input
                        type="text"
                        value={row.name}
                        onChange={(event) => patchItem(row.id, { name: event.target.value })}
                      />
                    </label>
                    <label>
                      등급
                      <select value={row.grade || ""} onChange={(event) => patchItem(row.id, { grade: event.target.value })}>
                        <option value="">고르지 않아요</option>
                        {(state.grades || []).map((grade) => (
                          <option key={grade} value={grade}>
                            {grade}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      분류
                      <select
                        value={row.category || ""}
                        onChange={(event) => patchItem(row.id, { category: event.target.value })}
                      >
                        <option value="">고르지 않아요</option>
                        {(state.categories || []).map((category) => (
                          <option key={category} value={category}>
                            {category}
                          </option>
                        ))}
                      </select>
                    </label>
                    <SecondaryButton type="button" onClick={() => setState((current) => ({ ...current, items: current.items.filter((item) => item.id !== row.id) }))}>
                      지우기
                    </SecondaryButton>
                  </div>
                ))
              ) : (
                <p className="sub">읽은 줄이 없어요. 줄을 추가할 수 있어요.</p>
              )}
              <SecondaryButton type="button" onClick={addItem}>
                줄 추가
              </SecondaryButton>
            </section>
          </div>
        </div>
      ) : null}
      {step === 3 ? (
        <div className="raid-wizard-panel">
          <form className="raid-wizard-form" method="post" action={`/g/${guild}/screenshot/confirm`}>
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="kind" value="raid" />
            <input type="hidden" name="period" value={period || "7d"} />
            <input type="hidden" name="boss_name" value={state.bossName || "침공"} />
            <input type="hidden" name="content_kind" value={fields.content_kind} />
            {derivedPicked ? (
              <label className="raid-total">
                판매 합계
                <input type="number" inputMode="numeric" min="1" name="sale_minor" value={total} required onChange={(event) => setTotal(event.target.value)} />
                <span className="sub">판매 합계와 점수로 몫을 계산해요. 뗄 비율은 정책에서 가져와요.</span>
              </label>
            ) : (
              <input type="hidden" name="sale_minor" value={saleSum(state.items)} />
            )}
            {layoutGroups.length ? (
              <div className="raid-group-picker">
                <label>
                  그룹 고르기
                  <select name="group" value={groupId} onChange={(event) => setGroupId(event.target.value)} required>
                    <option value="">고르세요</option>
                    {layoutGroups.map((group) => (
                      <option key={group.id} value={group.id}>
                        {`${group.tab || "탭"} · ${group.content === "boss" ? "보탐" : group.content === "siege" ? "공성" : "기타"}`}
                      </option>
                    ))}
                  </select>
                </label>
                {selectedGroup && selectedGroup.shape === "rate_rows" ? (
                  <div className="raid-value-grid">
                    {selectedGroup.fields.filter((field) => field.startsWith("value:")).map((field) => (
                      <label key={field}>
                        {field.slice(6)}
                        <input
                          type="number"
                          inputMode="decimal"
                          min="0"
                          name={field}
                          value={values[field] ?? ""}
                          onChange={(event) => setValues((current) => ({ ...current, [field]: event.target.value }))}
                        />
                      </label>
                    ))}
                  </div>
                ) : null}
              </div>
            ) : null}
            <HiddenRows fields={fields} />
            <div className="raid-wizard-list">
              {state.items.length ? (
                state.items.map((row) => (
                  <div className="raid-wizard-row" key={row.id}>
                    <span className="main">{row.name || "이름 없는 아이템"}</span>
                    <label>
                      내판가
                      <input
                        type="text"
                        inputMode="numeric"
                        value={row.saleMinor}
                        onChange={(event) => patchItem(row.id, { saleMinor: event.target.value })}
                      />
                    </label>
                  </div>
                ))
              ) : (
                <p className="sub">아이템이 없어요. 참여자만으로 초안을 만들 수 있어요.</p>
              )}
            </div>
            <details className="raid-wizard-split">
              <summary>
                분배 방식 바꾸기{" "}
                <span className="ui-fold-meta" id="raid-split-current">
                  {((methods || SPLIT_METHODS).find((item) => item.id === (state.splitMethod || "equal_split")) || {}).label || ""}
                </span>
              </summary>
              <label>
                분배 방식
                <select
                  name="split_method"
                  value={state.splitMethod || "equal_split"}
                  onChange={(event) => setState((current) => ({ ...current, splitMethod: event.target.value }))}
                >
                  {(methods || SPLIT_METHODS).map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
              {state.splitMethod === "ratio_weights" ? (
                <p className="sub" id="ratio-weights-note">
                  승인된 비율로 이 보상의 새 초안을 나눠요. 전투력 기록이 없는 참석자가 있으면 0으로 치지 않고 초안을 만들지 않아요.
                </p>
              ) : null}
              <label>
                비율
                <input
                  type="text"
                  name="split_pcts"
                  value={state.splitPcts}
                  placeholder="40,40,20"
                  onChange={(event) => setState((current) => ({ ...current, splitPcts: event.target.value }))}
                />
              </label>
            </details>
            <div className="raid-wizard-actions">
              <SecondaryButton type="button" onClick={() => setStep(2)}>
                이전
              </SecondaryButton>
              <PrimaryButton type="submit">분배 초안 만들기</PrimaryButton>
            </div>
            <p className="dim">은행 반영은 승인자가 해요</p>
          </form>
        </div>
      ) : null}
      {step !== 3 ? (
        <div className="raid-wizard-actions">
          {step > 1 ? (
            <SecondaryButton type="button" onClick={() => setStep((current) => current - 1)}>
              이전
            </SecondaryButton>
          ) : null}
          <PrimaryButton type="button" disabled={!canAdvance(step, state)} onClick={() => setStep((current) => current + 1)}>
            다음
          </PrimaryButton>
        </div>
      ) : null}
    </div>
  );
}

// The item sale amounts of the record (내판가) add up to its budget. Empty when none is typed.
function saleSum(items) {
  const total = (items || []).reduce((sum, row) => sum + (Number(String(row.saleMinor || "").replace(/[^\d]/g, "")) || 0), 0);
  return total ? String(total) : "";
}
