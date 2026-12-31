import { fireEvent, render, screen } from "@testing-library/react-native";
import { api } from "@/api/client";
import Labs from "@/app/labs";
import { type Lab, labGroups, labHistory, labReports } from "./labs";

jest.mock("@/api/client", () => ({ api: jest.fn() }));
jest.mock("@/auth/session", () => ({ useSession: () => ({ ready: true, token: "mock" }) }));
jest.mock("@/lib/photo", () => ({}));
jest.mock("expo-router", () => ({ router: {} }));
jest.mock("expo-location", () => ({}));
jest.mock("expo-document-picker", () => ({ getDocumentAsync: jest.fn() }));
jest.mock("react-native-safe-area-context", () => ({ SafeAreaView: "View", useSafeAreaInsets: () => ({ bottom: 0 }) }));

const request = jest.mocked(api);
beforeEach(() => { request.mockReset(); });

test("group by date and file, filter reports but compare the full same-key history", () => {
  const row: Lab = { report: "a", reportDate: "2026-03-01", title: "A.pdf", key: "x", date: "2026-03-01", name: "ALT", value: "6", unit: "U/L", ref: "1-5", flag: "high", group: "panel" };
  const rows: Lab[] = [row, { ...row, key: "y", report: "b", unit: "IU/L" }, { ...row, date: "2026-02-01", value: "<1", flag: "low" },
    { ...row, date: "2026-01-01", value: "0", flag: "" }, { ...row, value: "negative", flag: "abnormal", group: "other" }];
  const reports = labReports(rows, "panel", true, " alt ");
  expect(reports.size).toBe(2);
  expect(reports.get("a")).toEqual([rows[0], rows[2]]);
  expect(labReports(rows, "", false, "missing").size).toBe(0);
  // 分类按结果数量从多到少排，和出现顺序无关。
  expect(labGroups([{ ...row, group: "other" }, { ...row, group: "panel" }, { ...row, group: "panel" }])).toEqual(["panel", "other"]);
  expect(labHistory([...rows, { ...row, repeatOf: row.date }], "x")).toEqual({ history: [rows[0], ...rows.slice(2)], series: [["2026-01-01", 0], ["2026-03-01", 6]] });
});

test("open full lab history from abnormal results and reach the report uploader", async () => {
  const row = { report: "a", reportDate: "2026-03-01", title: "A.pdf", key: "x", date: "2026-03-01", name: "ALT", value: "6", unit: "U/L", ref: "1-5", flag: "high", group: "panel" };
  request.mockResolvedValue({ rows: [row, { ...row, date: "2026-01-01", value: "3", flag: "" }] });
  await render(<Labs />);
  await fireEvent.press(await screen.findByText(/A\.pdf/));
  expect(screen.getByText(/检测日期 2026-01-01/)).toBeTruthy();
  await fireEvent.press(await screen.findByText("只看异常"));
  expect(screen.queryByText(/2026-01-01/)).toBeNull();
  await fireEvent.press(screen.getByText("按分类筛选"));
  await fireEvent.press(screen.getByText("panel"));
  expect(screen.getByText("分类：panel")).toBeTruthy();
  await fireEvent.press(screen.getByText("分类：panel"));
  await fireEvent.press(screen.getByText("全部分类"));
  await fireEvent.press(screen.getByText(/ALT/));
  expect(await screen.findByText(/数值趋势.*2026-01-01.*2026-03-01/)).toBeTruthy();
  // 历史行：日期和数值单位一起做标题，文件名和参考范围在副标题。
  expect(screen.getByText("2026-03-01  6 U/L")).toBeTruthy();
  expect(screen.getByText("A.pdf · 参考范围 1-5")).toBeTruthy();
  await fireEvent.press(screen.getAllByLabelText("关闭")[0]);
  await fireEvent.press(screen.getByText("上传报告"));
  expect(await screen.findByText("拍一页或从相册选")).toBeTruthy();
});
