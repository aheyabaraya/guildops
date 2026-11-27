import { CONTENT_KINDS, contentKindLabel } from "../../lib/content-kind";

// 보탐 | 공성 radio group (D84). Controlled when `value` and `onChange` are given,
// otherwise a plain form field that defaults to boss.
export function ContentKindField({ value, onChange, name = "content_kind", idPrefix = "content-kind" }) {
  const controlled = typeof onChange === "function";
  return (
    <fieldset className="content-kind" data-field="content-kind">
      <legend>콘텐츠</legend>
      {CONTENT_KINDS.map((kind) => {
        const id = `${idPrefix}-${kind}`;
        const checkedProps = controlled
          ? { checked: value === kind, onChange: () => onChange(kind) }
          : { defaultChecked: kind === "boss" };
        return (
          <label key={kind} htmlFor={id}>
            <input id={id} type="radio" name={name} value={kind} {...checkedProps} />
            {contentKindLabel(kind)}
          </label>
        );
      })}
    </fieldset>
  );
}
