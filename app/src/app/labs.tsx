import { useState } from "react";
import { View } from "react-native";

import { api } from "@/api/client";
import { Fold } from "@/features/me/body-data";
import { type Lab, type LabYear, compareLabs, labGroups, labHistory, labReports } from "@/features/me/labs";
import { ReportUpload } from "@/features/me/settings";
import { Spark } from "@/features/me/trend-chart";
import { BackLink, Caption, Chip, Failed, kit, NeedLogin, Pills, Row, Sheet, Sub, useLoad } from "@/features/record/kit";
import { Button, Field, LinkButton, PageTitle, Screen } from "@/ui/pixel";

const flags = { high: "↑ 偏高", low: "↓ 偏低", abnormal: "异常", "": "" };

function Result({ row, onPress }: { row: Lab; onPress?: () => void }) {
  // 数值和单位连在一起；历史里文件名放到副标题，免得换行把数值和单位拆开。
  const value = [row.value, row.unit].filter(Boolean).join(" ");
  const note = row.date !== row.reportDate ? `${row.repeatOf ? "往期对照" : "检测日期"} ${row.date}` : "";
  return <Row title={`${onPress ? row.name : row.date}  ${value}`}
    sub={[onPress ? row.group : row.title, note, row.ref && `参考范围 ${row.ref}`].filter(Boolean).join(" · ")}
    end={<Chip text={flags[row.flag]} tone="attention" />} onPress={onPress} />;
}

function History({ rows, selected }: { rows: Lab[]; selected: Lab }) {
  const { history, series } = labHistory(rows, selected.key);
  return (
    <>
      {series.length > 1 ? (
        <>
          <Caption>{`数值趋势（按检测顺序） ${series[0][0]} 至 ${series[series.length - 1][0]} ${selected.unit}`}</Caption>
          <Spark series={series} height={140} />
        </>
      ) : <Caption>有两次带日期的数值结果后可查看趋势。</Caption>}
      <Sub>历次结果</Sub>
      <View style={kit.card}>{history.map((row, i) => <Result key={i} row={row} />)}</View>
    </>
  );
}

function Statistics({ rows, annual, select }: { rows: Lab[]; annual: LabYear[]; select: (row: Lab) => void }) {
  const reports = Array.from(labReports(rows, "", false, "").values(), (items) => items[0]);
  const [pair, setPair] = useState([reports[1]?.report, reports[0].report]);
  const [base, target] = pair;
  const { changes, groups } = compareLabs(rows, base, target);
  return (
    <>
      <Sub>年度概览</Sub>
      <View style={kit.card}>{annual.map((year) => (
        <Row key={year.year} title={`${year.year} 年 · ${year.total} 项`} end={year.rate}
          sub={`异常 ${year.abnormal} 项 / 可判定 ${year.assessed} 项`} />
      ))}</View>
      <Caption>异常率按可判定结果计算。排除往期重复和待核对项。</Caption>
      {reports.length < 2 ? <Caption>再上传一份报告即可对比。</Caption> : (
        <>
          <Sub>报告对比</Sub>
          {["基准报告", "对比报告"].map((label, index) => (
            <View key={label}>
              <Caption>{`${label} · ${reports.find((row) => row.report === pair[index])?.title}`}</Caption>
              <Pills label={label} options={reports.map((row, pos) => [row.report, `${pos + 1} · ${row.reportDate}`] as const)}
                value={pair[index]} onPick={(id) => {
                  const next = [...pair];
                  if (id === pair[1 - index]) next[1 - index] = pair[index];
                  next[index] = id;
                  setPair(next);
                }} />
            </View>
          ))}
          <Sub>异常变化</Sub>
          <Caption>{Object.entries(changes).map(([label, count]) => `${label} ${count}`).join(" · ")}</Caption>
          <Caption>基准 → 对比。仅比较两份报告中能唯一匹配的同单位、同标本项目。点指标看历次结果。</Caption>
          {!groups.size ? <Caption>没有可比较的指标。</Caption> : null}
          {Array.from(groups, ([group, items]) => (
            <Fold small key={group} title={group} sub={`${items.length} 项 · 异常变化 ${items.filter((item) => item.change).length} 项`}>
              <View style={kit.card}>{items.map(({ row, values, change }) => (
                <Row key={row.key} title={row.name} sub={values} onPress={() => select(row)}
                  end={<Chip text={change} tone={change === "恢复正常" ? undefined : "attention"} />} />
              ))}</View>
            </Fold>
          ))}
        </>
      )}
    </>
  );
}

export default function Labs() {
  const { data, error, reload, loading } = useLoad(() => api<{ rows: Lab[]; annual?: LabYear[] }>("/iron/api/labs"));
  const [search, setSearch] = useState("");
  const [group, setGroup] = useState("");
  const [choosing, setChoosing] = useState(false);
  const [filter, setFilter] = useState("all");
  const [open, setOpen] = useState<Lab | "upload" | null>(null);
  const rows = data?.rows ?? [];
  const groups = labGroups(rows);
  const reports = labReports(rows, group, filter === "abnormal", search);
  return (
    <NeedLogin>
      <Screen>
        <BackLink label="我" fallback="/me" />
        <PageTitle>体检与化验</PageTitle>
        {data?.annual?.length && rows.length ? (
          <Fold title="趋势统计" sub={`${data.annual.length} 个年度 · 异常变化与报告对比`}>
            <Statistics key={JSON.stringify(data.annual)} rows={rows} annual={data.annual} select={setOpen} />
          </Fold>
        ) : null}
        <Button title="上传报告" onPress={() => setOpen("upload")} />
        <LinkButton title={loading ? "正在读取…" : "刷新报告"} onPress={reload} />
        {error ? <Failed error={error} retry={reload} /> : null}
        {rows.length ? (
          <>
            <Field accessibilityLabel="搜索报告" placeholder="搜索指标、文件名或日期" value={search} onChangeText={setSearch} />
            <Pills options={[["all", "全部指标"], ["abnormal", "只看异常"]]} value={filter} onPick={setFilter} />
            <LinkButton title={choosing ? "收起分类" : group ? `分类：${group}` : "按分类筛选"} onPress={() => setChoosing(!choosing)} />
            {choosing ? <Pills options={[["", "全部分类"], ...groups.map((g) => [g, g] as const)]} value={group}
              onPick={(key) => { setGroup(key); setChoosing(false); }} /> : null}
            {!reports.size ? <Caption>没有符合条件的指标。</Caption> : null}
            {Array.from(reports, ([id, items]) => (
              <Fold key={id} title={`${items[0].reportDate} · ${items[0].title}`}
                sub={`${items.length} 条结果 · ${items.filter((r) => r.flag).length} 条异常`}>
                <View style={kit.card}>{items.map((row, i) => <Result key={i} row={row} onPress={() => setOpen(row)} />)}</View>
              </Fold>
            ))}
          </>
        ) : data ? <Caption>还没有化验结果。上传报告后，等识别完成再刷新。</Caption> : null}
        <Sheet visible={!!open} title={open === "upload" ? "上传报告" : open?.name ?? ""} onClose={() => setOpen(null)}>
          {open === "upload" ? <ReportUpload /> : open ? <History rows={rows} selected={open} /> : null}
        </Sheet>
      </Screen>
    </NeedLogin>
  );
}
