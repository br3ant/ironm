import { api, configureApi } from "./client";

test.each([200, 401])("uploads once with text response and handles HTTP %i", async (status) => {
  const onUnauthorized = jest.fn();
  configureApi({ token: () => "test", onUnauthorized });
  const form = new FormData();
  const progress = jest.fn();
  const xhr = {
    open: jest.fn(), setRequestHeader: jest.fn(), status,
    upload: { onprogress: (_event: { loaded: number; total: number }) => {} },
    onload: () => {}, responseText: '{"job":{"id":"example"}}',
    send: jest.fn(() => {
      xhr.upload.onprogress({ loaded: 1, total: 2 });
      xhr.onload();
    }),
  };
  const original = globalThis.XMLHttpRequest;
  try {
    globalThis.XMLHttpRequest = jest.fn(() => xhr) as unknown as typeof XMLHttpRequest;
    const result = api("/upload", { method: "POST", body: form }, progress);
    if (status === 401) await expect(result).rejects.toMatchObject({ kind: "unauthorized" });
    else await expect(result).resolves.toEqual({ job: { id: "example" } });
    expect(onUnauthorized).toHaveBeenCalledTimes(status === 401 ? 1 : 0);
    expect(xhr.setRequestHeader).toHaveBeenCalledWith("Authorization", "Bearer test");
    expect(xhr.send).toHaveBeenCalledTimes(1);
    expect(xhr.send).toHaveBeenCalledWith(form);
    expect(xhr).not.toHaveProperty("responseType", "blob");
    expect(progress).toHaveBeenCalledWith(50);
  } finally {
    globalThis.XMLHttpRequest = original;
  }
});
