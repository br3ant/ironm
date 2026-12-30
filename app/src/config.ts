// 服务地址：开发时连本机的 iron-m（18090），打包时用 EXPO_PUBLIC_API_BASE 换成正式地址（spec §164）。
// 自己部署的还能在登录页换成自己的服务器（存在这台设备上）；发请求、拼图片地址都从 apiBase() 取当前这一个。
let current = (process.env.EXPO_PUBLIC_API_BASE ?? "http://127.0.0.1:18090").replace(/\/$/, "");

export const apiBase = () => current;

/** 换服务器：只收 https 地址（凭证和健康数据不走明文），去掉末尾的 /。地址不合法时不换，返回 false。 */
export function setApiBase(text: string): boolean {
  const url = text.trim().replace(/\/+$/, "");
  if (!/^https:\/\/[^\s/?#]+(\/[^\s?#]*)?$/.test(url)) return false;
  current = url;
  return true;
}
