import { useState } from "react";
import { View } from "react-native";

import { api } from "@/api/client";
import { Fold } from "@/features/me/body-data";
import { type Lab, labGroups, labHistory, labReports } from "@/features/me/labs";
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

export default function Labs() {
  const { data, error, reload, loading } = useLoad(() => api<{ rows: Lab[] }>("/iron/api/labs"));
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
