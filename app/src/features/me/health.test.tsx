import { fireEvent, render, screen } from "@testing-library/react-native";
import { getDocumentAsync } from "expo-document-picker";
import { api } from "@/api/client";
import { BodyData } from "./body-data";
import { LemonUpload } from "./settings";

jest.mock("@/api/client", () => ({ api: jest.fn() }));
jest.mock("@/auth/session", () => ({ useSession: () => ({ ready: true, token: "mock" }) }));
jest.mock("@/lib/photo", () => ({}));
jest.mock("expo-router", () => ({ router: {} }));
jest.mock("expo-location", () => ({}));
jest.mock("expo-document-picker", () => ({ getDocumentAsync: jest.fn() }));
jest.mock("react-native-safe-area-context", () => ({ SafeAreaView: "View", useSafeAreaInsets: () => ({ bottom: 0 }) }));

const request = jest.mocked(api);
beforeEach(() => { request.mockReset(); });

test("reject oversized JSON and post a valid local file at the limit", async () => {
  const file = { name: "demo.JSON", uri: "file:///demo.JSON", lastModified: 0, size: 8 * 1024 * 1024 };
  jest.mocked(getDocumentAsync).mockResolvedValueOnce({ canceled: false, assets: [{ ...file, size: file.size + 1 }] })
    .mockResolvedValueOnce({ canceled: false, assets: [file] });
  request.mockResolvedValue({ added: 1, duplicates: 2, conflicts: 3, ignored: 4, invalid: 5 });
  await render(<LemonUpload />);
  await fireEvent.press(screen.getByText(/选择柠檬轻语/));
  expect(screen.getByText(/文件超过/)).toBeTruthy();
  expect(request).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByText(/选择柠檬轻语/));
  expect(request).toHaveBeenCalledWith("/iron/api/import/lemon", { method: "POST", body: expect.any(FormData) });
  expect(screen.getByText(/新增 1 条，重复 2 条，冲突 3 条，忽略 4 条，无效 5 条/)).toBeTruthy();
});

test("show six circumferences and record glucose", async () => {
  request.mockImplementation(async (path) => {
    if (path === "/iron/api/measurements") return { rows: [] };
    if (path.includes("?kind=glucose")) return { kind: "glucose", title: "血糖", unit: "mmol/L", rows: [] };
    return { metrics: [] };
  });
  await render(<BodyData />);
  await fireEvent.press(await screen.findByText("身体围度"));
  expect(screen.queryByText("血糖记录")).toBeNull();
  for (const name of ["腰围", "臀围", "胸围", "上臂围", "大腿围", "小腿围"]) expect(screen.getByText(name)).toBeTruthy();
  await fireEvent.press(screen.getByText("血糖"));
  await fireEvent.press(await screen.findByText("血糖记录"));
  await fireEvent.changeText(await screen.findByLabelText("血糖（mmol/L）"), "5.4");
  await fireEvent.press(screen.getByText("记下"));
  expect(request).toHaveBeenCalledWith("/iron/api/readings", { method: "POST", json: { kind: "glucose", value: 5.4, day: expect.any(String) } });
});
