import { fireEvent, render, screen } from "@testing-library/react-native";
import { api } from "@/api/client";
import { EatSection } from "./eat";

jest.mock("@/api/client", () => ({ api: jest.fn(), isNoModel: () => false }));
jest.mock("@/lib/photo", () => ({ getPhoto: async () => ({ uri: "file:///meal.jpg" }), appendPhoto: jest.fn() }));
jest.mock("@/lib/authed-image", () => ({ useAuthedImage: () => null }));
jest.mock("expo-router", () => ({ router: {} }));

const macros = { kcal: 100, protein_g: 5, fat_g: 4, carbs_g: 11 };
const day = { meals: [], totals: macros, target: null };
const meal = { id: "new", kind: "午餐", name: "Test meal", macros, has_photo: true, foods: [{ name: "Test food", grams: 50, macros }] };

test.each([[true, false], [false, false], [true, true], [false, true]])("photo result: compact=%s, dismissed=%s", async (compact, dismiss) => {
  const request = jest.mocked(api);
  request.mockReset().mockImplementation(async (path, options) => {
    if (path === "/iron/api/meals" && options?.method === "POST") {
      if (dismiss) await fireEvent.press(screen.getByText("关闭"));
      return { ...day, meal, meals: [meal, { ...meal, name: "Other", id: "old" }] };
    }
    if (path === "/iron/api/meals/new" && options?.method === "PATCH") return { ...day, meals: [{ ...meal, name: "New name" }] };
    if (path === "/iron/api/meals") return day;
    return path === "/iron/api/metrics" ? { metrics: [] } : null;
  });
  await render(<EatSection compact={compact} />);
  await fireEvent.press(await screen.findByText("拍照记"));
  await fireEvent.press(screen.getByText("记下，估算热量"));
  expect(request.mock.calls.filter(([, opts]) => opts?.method === "POST")).toHaveLength(1);
  if (dismiss) expect(screen.queryByText("午餐 · Test meal")).toBeNull();
  else {
    expect(screen.getByText("午餐 · Test meal")).toBeTruthy();
    expect(screen.getByText("保存份量")).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText("餐名"), " New name ");
    await fireEvent.press(screen.getByText("保存餐名"));
    expect(request).toHaveBeenCalledWith("/iron/api/meals/new", { method: "PATCH", json: { name: "New name" } });
    expect(screen.queryByText("午餐 · Test meal")).toBeNull();
  }
});
