"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { DataTable } from "../../../components/ui/DataTable";
import { DetailPanel } from "../../../components/ui/DetailPanel";
import { Field } from "../../../components/ui/Field";
import { closeOtherDialogs } from "../../../components/ui/dialogs";
import {
  attendDisplay,
  attendRatio,
  classChoices,
  classDisplay,
  filterRoster,
  powerDisplay,
  sortRosterRows,
} from "../../../lib/roster-filter";
import { formatMeasuredAt } from "../../../lib/display";
import { powerCaption, powerSourceHint } from "../../../lib/roster-power";

function AttendCell({ row }) {
  const text = attendDisplay(row);
  const ratio = attendRatio(row);
  return (
    <div className="attend-meter">
      <span>{text}</span>
      {ratio == null ? null : (
        <span className="attend-bar" aria-hidden="true">
          <span style={{ transform: `scaleX(${ratio})` }} />
        </span>
      )}
    </div>
  );
}

// 046: the power and, under it, where it came from (시트 tab!cell, 사진) or why the newest sheet left it open.
function PowerCell({ row }) {
  const note = row.power_gap || row.power_source || "";
  return (
    <div className="roster-power">
      <span>{powerDisplay(row)}</span>
      {note ? <span className="roster-power-source">{note}</span> : null}
    </div>
  );
}

function RosterDetail({ row }) {
  if (!row) {
    return <p className="sub">줄을 고르면 자세히 봐요.</p>;
  }
  return (
    <dl className="ui-detail-fields">
      <div>
        <dt>클래스·역할</dt>
        <dd>{classDisplay(row)}</dd>
      </div>
      <div>
        <dt>전투력</dt>
        <dd>{powerDisplay(row)}</dd>
      </div>
      <div>
        <dt>전투력 출처</dt>
        <dd>
          {[row.power_source, row.power_gap].filter(Boolean).join(" · ") || "기록 없음"}
          {powerSourceHint(row.power_source) ? <small className="roster-power-hint">{powerSourceHint(row.power_source)}</small> : null}
        </dd>
      </div>
      <div>
        <dt>기간 참여율</dt>
        <dd>{attendDisplay(row)}</dd>
      </div>
      <div>
        <dt>측정 이력</dt>
        <dd>{formatMeasuredAt(row.measured_at) || "아직 연결 전"}</dd>
      </div>
    </dl>
  );
}

export function RosterTable({ rows, sort: initialSort }) {
  const [sort, setSort] = useState(initialSort || "");
  const [query, setQuery] = useState("");
  const [selectedClass, setSelectedClass] = useState("");
  const [selected, setSelected] = useState(null);
  const dialogRef = useRef(null);
  const openerRef = useRef(null);
  const classes = useMemo(() => classChoices(rows), [rows]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    function handleClose() {
      const opener = openerRef.current;
      setSelected(null);
      if (opener && typeof opener.focus === "function") opener.focus();
      openerRef.current = null;
    }
    dialog.addEventListener("close", handleClose);
    return () => dialog.removeEventListener("close", handleClose);
  }, []);
  const ordered = useMemo(() => sortRosterRows(rows, sort), [rows, sort]);
  const visible = useMemo(
    () => filterRoster(ordered, query, selectedClass),
    [ordered, query, selectedClass],
  );

  function openDetail(row, event) {
    openerRef.current = event.currentTarget;
    setSelected(row);
    const dialog = dialogRef.current;
    closeOtherDialogs(dialog);
    if (dialog && !dialog.open) dialog.showModal();
  }

  function closeDetail() {
    dialogRef.current?.close();
  }

  const columns = [
    {
      key: "name",
      label: "캐릭터",
      render: (row) => (
        <button
          type="button"
          className="text-button roster-name"
          aria-haspopup="dialog"
          aria-controls="roster-detail"
          onClick={(event) => openDetail(row, event)}
        >
          {row.name}
        </button>
      ),
    },
    {
      key: "class",
      label: "클래스·역할",
      hideOnMobile: true,
      render: (row) => classDisplay(row),
    },
    {
      key: "power",
      label: "전투력",
      align: "end",
      render: (row) => <PowerCell row={row} />,
    },
    {
      key: "attend",
      label: "기간 참여율",
      align: "end",
      render: (row) => <AttendCell row={row} />,
    },
  ];

  return (
    <div id="roster-panel">
      <div className="roster-toolbar">
        <Field label="지금 이 화면에 있는 이름만 찾아요">
          <input
            id="roster-query"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            autoComplete="off"
            spellCheck="false"
          />
        </Field>
        {classes.length ? (
          <Field label="클래스">
            <select
              id="roster-class"
              value={selectedClass}
              onChange={(event) => setSelectedClass(event.target.value)}
            >
              <option value="">모든 클래스</option>
              {classes.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
      </div>
      <nav className="tabs" id="sort-nav">
        <button type="button" onClick={() => setSort("power")} aria-current={sort === "power" ? "true" : undefined}>
          전투력순
        </button>
        <button type="button" onClick={() => setSort("attend")} aria-current={sort === "attend" ? "true" : undefined}>
          참여율순
        </button>
      </nav>
      {powerCaption(rows) ? <p className="sub" id="roster-power-caption">{powerCaption(rows)}</p> : null}
      <DataTable
        id="roster-table"
        columns={columns}
        rows={visible}
        empty="이 조건에 맞는 이름이 없어요."
        wrapClassName="roster-table-wrap"
      />
      <dialog
        id="roster-detail"
        ref={dialogRef}
        className="ui-detail-drawer"
        aria-label="캐릭터 상세"
      >
        <DetailPanel
          title={selected?.name || "캐릭터"}
          action={
            <button type="button" className="text-button" onClick={closeDetail}>
              닫기
            </button>
          }
        >
          <RosterDetail row={selected} />
        </DetailPanel>
      </dialog>
    </div>
  );
}
