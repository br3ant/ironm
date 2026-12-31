export type Lab = {
  state?: "normal" | "abnormal" | "unknown" | "pending";
  report: string; reportDate: string; repeatOf?: string; title: string; date: string; key: string; name: string;
  value: string; unit: string; ref: string; flag: "high" | "low" | "abnormal" | ""; group: string;
};

export type LabYear = { year: string; total: number; assessed: number; abnormal: number; rate: string };

export function compareLabs(rows: Lab[], base: string, target: string) {
  function unique(report: string) {
    const results = new Map<string, Lab | null>();
    for (const row of rows) {
      if (row.report !== report || row.repeatOf || row.state === "pending" || !row.key) continue;
      results.set(row.key, results.has(row.key) ? null : row);
    }
    return results;
  }
  const previous = unique(base);
  const changes = { 新增异常: 0, 持续异常: 0, 恢复正常: 0 };
  const groups = new Map<string, { row: Lab; values: string; change: string }[]>();
  for (const row of unique(target).values()) {
    if (!row) continue;
    const before = previous.get(row.key);
    if (!before) continue;
    const change = row.state === "abnormal" && before.state === "normal" ? "新增异常"
      : row.state === "abnormal" && before.state === "abnormal" ? "持续异常"
      : row.state === "normal" && before.state === "abnormal" ? "恢复正常" : "";
    if (change) changes[change]++;
    const [start, end] = labHistory([row, before], row.key).series;
    const delta = end && start[1] !== 0 ? (end[1] - start[1]) / Math.abs(start[1]) * 100 : NaN;
    const percent = Number.isFinite(delta) ? ` · ${delta > 0 ? "+" : ""}${delta.toFixed(1)}%` : "";
    const values = `${before.value} → ${row.value} ${row.unit}`.trim() + percent;
    if (!groups.has(row.group)) groups.set(row.group, []);
    groups.get(row.group)!.push({ row, values, change });
  }
  return { changes, groups };
}

/** 分类按结果数量从多到少排，常用的排在前面。 */
export function labGroups(rows: Lab[]) {
  const counts = new Map<string, number>();
  for (const row of rows) if (row.group) counts.set(row.group, (counts.get(row.group) ?? 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([group]) => group);
}

export function labReports(rows: Lab[], group: string, abnormal: boolean, search: string) {
  const query = search.trim().toLowerCase();
  const reports = new Map<string, Lab[]>();
  for (const row of rows) {
    if ((group && row.group !== group) || (abnormal && !row.flag)) continue;
    if (query && !`${row.name} ${row.title} ${row.reportDate} ${row.date} ${row.group}`.toLowerCase().includes(query)) continue;
    // 同一天可能有多份同名文件，按服务端报告标识分开，保留返回顺序。
    const id = row.report;
    const report = reports.get(id);
    if (report) report.push(row);
    else reports.set(id, [row]);
  }
  return reports;
}

export function labHistory(rows: Lab[], key: string) {
  // key 包含单位。保留所有原文，只有明确的数值才画点，不能把 <0.1 当成 0.1。
  const history = rows.filter((row) => row.key === key && !row.repeatOf);
  const series: [string, number][] = [];
  for (const row of history) {
    const value = row.value.trim();
    if (row.date && /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(value) && Number.isFinite(Number(value))) {
      series.push([row.date, Number(value)]);
    }
  }
  return { history, series: series.reverse() };
}
