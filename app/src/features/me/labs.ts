export type Lab = {
  report: string; reportDate: string; repeatOf?: string; title: string; date: string; key: string; name: string;
  value: string; unit: string; ref: string; flag: "high" | "low" | "abnormal" | ""; group: string;
};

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
