"use client";

import { useEffect, useRef, useState } from "react";

import { DataTable } from "../../../components/ui/DataTable";
import { DetailPanel } from "../../../components/ui/DetailPanel";
import { KindBadge } from "../../../components/ui/KindBadge";
import { StatusLabel } from "../../../components/ui/StatusLabel";
import { closeOtherDialogs } from "../../../components/ui/dialogs";
import {
  evidenceDisplay,
  fieldOrMissing,
  methodDisplay,
  publicBankRows,
} from "../../../lib/bank-display";
import { formatNumber, stateLabel } from "../../../lib/display";
import css from "../Bank.module.css";

function BankDetail({ row }) {
  if (!row) {
    return <p className="sub">줄을 고르면 자세히 봐요.</p>;
  }
  const status = stateLabel(row.state);
  return (
    <dl className="ui-detail-fields">
      <div>
        <dt>상태</dt>
        <dd>
          <StatusLabel status={status} />
        </dd>
      </div>
      <div>
        <dt>날짜</dt>
        <dd>{fieldOrMissing(row.date)}</dd>
      </div>
      <div>
        <dt>항목</dt>
        <dd>
          <KindBadge kind={row.content_kind} />
          {fieldOrMissing(row.label)}
        </dd>
      </div>
      <div>
        <dt>금액</dt>
        <dd>{formatNumber(row.amount_minor)}</dd>
      </div>
      <div>
        <dt>분배 방식</dt>
        <dd>{methodDisplay(row)}</dd>
      </div>
      <div>
        <dt>근거</dt>
        <dd>{evidenceDisplay(row)}</dd>
      </div>
    </dl>
  );
}

export function BankTable({ id, rows, empty, wrapClassName, limit = 5 }) {
  const visible = publicBankRows(rows, { includeAmounts: true });
  const [selected, setSelected] = useState(null);
  const [open, setOpen] = useState(false);
  const dialogRef = useRef(null);
  const openerRef = useRef(null);
  const extra = visible.length - limit;
  const folded = extra > 0 && !open;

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

  const hasWeeks = visible.some((row) => row.week_label);
  const columns = [
    ...(hasWeeks ? [{ key: "week", label: "주", render: (row) => row.week_label || "—" }] : []),
    {
      key: "state",
      label: "상태",
      render: (row) => <StatusLabel status={stateLabel(row.state)} />,
    },
    {
      key: "date",
      label: "날짜",
      hideOnMobile: true,
      render: (row) => fieldOrMissing(row.date),
    },
    {
      key: "label",
      label: "항목",
      render: (row) => (
        <button
          type="button"
          className="text-button bank-item"
          aria-haspopup="dialog"
          aria-controls="bank-detail"
          onClick={(event) => openDetail(row, event)}
        >
          <KindBadge kind={row.content_kind} />
          {row.label}
        </button>
      ),
    },
    {
      key: "amount",
      label: "금액",
      align: "end",
      render: (row) => formatNumber(row.amount_minor),
    },
    {
      key: "evidence",
      label: "근거",
      hideOnMobile: true,
      render: (row) => evidenceDisplay(row),
    },
  ];

  return (
    <div className={`bank-table-panel ${css.panel}`} data-folded={folded ? "true" : undefined}>
      <DataTable
        id={id}
        columns={columns}
        rows={visible}
        empty={empty}
        wrapClassName={wrapClassName || "bank-table-wrap"}
      />
      {extra > 0 ? (
        <button type="button" className={css.more} aria-expanded={open} onClick={() => setOpen((value) => !value)}>
          {open ? "접기" : `더 보기 (${extra})`}
        </button>
      ) : null}
      <dialog id="bank-detail" ref={dialogRef} className="ui-detail-drawer" aria-label="정산 상세">
        <DetailPanel
          title={selected?.label || "정산"}
          action={
            <button type="button" className="text-button" onClick={closeDetail}>
              닫기
            </button>
          }
        >
          <BankDetail row={selected} />
        </DetailPanel>
      </dialog>
    </div>
  );
}
