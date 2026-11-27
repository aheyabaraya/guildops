export function closeOtherDialogs(keep) {
  if (typeof document === "undefined") return;
  document.querySelectorAll("dialog[open]").forEach((node) => {
    if (node !== keep && typeof node.close === "function") node.close();
  });
}
