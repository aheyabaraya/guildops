const ICONS = {
  check: "M3.5 8.5 6.5 11.5 12.5 4.5",
  clock: "M8 3.5v4.2l2.5 1.5M8 14.5A6.5 6.5 0 1 0 8 1.5a6.5 6.5 0 0 0 0 13Z",
  alert: "M8 5.5v3M8 11.25v.5M3.2 13h9.6L8 3.5 3.2 13Z",
  square: "M4 4h8v8H4z",
  chevron: "m5 6 3 3 3-3",
  plus: "M8 3.5v9M3.5 8h9",
  close: "m4.5 4.5 7 7M11.5 4.5l-7 7",
  info: "M8 7v4.5M8 5.25v.5M8 14.5A6.5 6.5 0 1 0 8 1.5a6.5 6.5 0 0 0 0 13Z",
};

export function Icon({ name, size = 16 }) {
  const d = ICONS[name];
  if (!d) return null;
  return (
    <svg
      className="ui-icon"
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={d} />
    </svg>
  );
}
