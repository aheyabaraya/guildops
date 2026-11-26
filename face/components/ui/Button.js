function classNames(parts) {
  return parts.filter(Boolean).join(" ");
}

export function PrimaryButton({ children, className, type = "button", ...props }) {
  return (
    <button type={type} className={classNames(["btn", className])} {...props}>
      {children}
    </button>
  );
}

export function SecondaryButton({ children, className, type = "button", ...props }) {
  return (
    <button type={type} className={classNames(["btn", "ghost", className])} {...props}>
      {children}
    </button>
  );
}
