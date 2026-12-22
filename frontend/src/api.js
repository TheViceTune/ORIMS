const API = import.meta.env.VITE_API || "http://localhost:8000";
export const getToken = () => localStorage.getItem("t");
export const logout = () => { localStorage.removeItem("t"); window.location.href = "/login"; };

async function raw(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (getToken()) headers.Authorization = `Bearer ${getToken()}`;
  const r = await fetch(API + path, { ...opts, headers });
  if (r.status === 401 && path !== "/auth/login") { logout(); throw new Error("Session expired"); }
  return r;
}
async function json(path, method = "GET", body) {
  const r = await raw(path, { method, headers: body !== undefined ? { "Content-Type": "application/json" } : {},
                              body: body !== undefined ? JSON.stringify(body) : undefined });
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    const d = data?.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => `${x.loc?.slice(1).join(".")}: ${x.msg}`).join("; ") : r.statusText);
  }
  return data;
}
export const get = (p) => json(p);
export const post = (p, b) => json(p, "POST", b ?? {});
export const patch = (p, b) => json(p, "PATCH", b);
export const put = (p, b) => json(p, "PUT", b);
export const del = (p) => json(p, "DELETE");

export async function upload(path, file) {
  const fd = new FormData(); fd.append("file", file);
  const r = await raw(path, { method: "POST", body: fd });
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof data?.detail === "string" ? data.detail : JSON.stringify(data?.detail));
  return data;
}
export async function download(path, filename) {
  const r = await raw(path);
  if (!r.ok) throw new Error("Download failed");
  const url = URL.createObjectURL(await r.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  a.click(); URL.revokeObjectURL(url);
}
export async function login(username, password) {
  const r = await fetch(API + "/auth/login", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ username, password }) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || "Login failed");
  localStorage.setItem("t", d.access_token);
}

