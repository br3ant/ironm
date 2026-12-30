import { api, configureApi } from "./client";

test.each([[200, false], [401, false], [200, true], [503, true]] as const)("uploads once with HTTP %i, meal=%s", async (status, meal) => {
  const onUnauthorized = jest.fn();
  configureApi({ token: () => "test", onUnauthorized });
  const form = new FormData();
  if (meal) form.append("photo", { uri: "file:///test.jpg", name: "meal.jpg", type: "image/jpeg" } as unknown as Blob);
  const progress = jest.fn();
  const xhr = {
    open: jest.fn(), setRequestHeader: jest.fn(), status,
    upload: { onprogress: (_event: { loaded: number; total: number }) => {} },
    onload: () => {}, responseText: '{"job":{"id":"example"}}',
    send: jest.fn(() => {
      xhr.upload.onprogress?.({ loaded: 1, total: 2 });
      xhr.onload();
    }),
  };
  const original = globalThis.XMLHttpRequest;
  const fetch = jest.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Network request failed"));
  try {
    globalThis.XMLHttpRequest = jest.fn(() => xhr) as unknown as typeof XMLHttpRequest;
    const result = api(meal ? "/iron/api/meals" : "/upload", { method: "POST", body: form }, meal ? undefined : progress);
    if (status === 401) await expect(result).rejects.toMatchObject({ kind: "unauthorized" });
    else if (status === 503) await expect(result).rejects.toMatchObject({ kind: "server" });
    else await expect(result).resolves.toEqual({ job: { id: "example" } });
    expect(onUnauthorized).toHaveBeenCalledTimes(status === 401 ? 1 : 0);
    expect(xhr.setRequestHeader).toHaveBeenCalledWith("Authorization", "Bearer test");
    expect(fetch).not.toHaveBeenCalled();
    expect(xhr.send).toHaveBeenCalledTimes(1);
    expect(xhr.send).toHaveBeenCalledWith(form);
    expect(xhr).not.toHaveProperty("responseType", "blob");
    if (!meal) expect(progress).toHaveBeenCalledWith(50);
  } finally {
    fetch.mockRestore();
    globalThis.XMLHttpRequest = original;
  }
});
