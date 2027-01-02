import type { Amount } from "./api";
export const validMonth = (value: string) =>
  /^[0-9]{4}-(0[1-9]|1[0-2])$/.test(value) && !value.startsWith("0000");
export function currentMonth(now = new Date()) {
  return (
    String(now.getFullYear()).padStart(4, "0") +
    "-" +
    String(now.getMonth() + 1).padStart(2, "0")
  );
}
export function previousMonth(month: string): string {
  if (!validMonth(month)) return "";
  const [y, m] = month.split("-").map(Number);
  if (m === 1 && y === 1) return "";
  return (
    String(m === 1 ? y - 1 : y).padStart(4, "0") +
    "-" +
    String(m === 1 ? 12 : m - 1).padStart(2, "0")
  );
}
// Trust the server's decimal arithmetic. Format the decimal text without
// rounding through JS floating point (Postgres NUMERIC may exceed safe integers).
export function money(value: Amount | null | undefined): string {
  if (value == null) return "—";
  const text = String(value);
  const m = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(text);
  if (!m) return "—";
  return (
    (m[1] ? "−" : "") +
    "$" +
    m[2].replace(/\B(?=(\d{3})+(?!\d))/g, ",") +
    "." +
    (m[3] || "").padEnd(2, "0")
  );
}
export function magnitude(value: Amount | null | undefined) {
  const num = Number(value);
  return Number.isFinite(num) ? Math.abs(num) : 0;
}
export function monthLabel(value: string) {
  if (!validMonth(value)) return "Select a month";
  const [y, m] = value.split("-").map(Number);
  return (
    new Intl.DateTimeFormat("en-US", { month: "long" }).format(
      new Date(2000, m - 1, 15),
    ) +
    " " +
    y
  );
}
export function timestamp(value: string) {
  const date = new Date(value);
  return Number.isFinite(date.valueOf())
    ? new Intl.DateTimeFormat("en-US", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date)
    : "Unknown date";
}
