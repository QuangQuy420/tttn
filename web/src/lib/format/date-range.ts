// YYYY-MM-DD from the browser's LOCAL calendar day — never toISOString(), which is UTC and
// would shift the day for Vietnamese admins before 07:00.
function toLocalIsoDate(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

// The last `days` calendar days including today: "90 ngày" is exactly 90 days (the API max).
export function rangeOfLastDays(days: number): { from: string; to: string } {
  const to = new Date();
  const from = new Date(to.getFullYear(), to.getMonth(), to.getDate() - (days - 1));
  return { from: toLocalIsoDate(from), to: toLocalIsoDate(to) };
}
