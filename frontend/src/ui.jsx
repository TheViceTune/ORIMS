import { useCallback, useEffect, useState } from "react";
import { get } from "./api.js";

export const money = (n) => (n == null || n === "" ? "–" : Number(n).toLocaleString(undefined, { maximumFractionDigits: 2 }));
export const cell = (v) => (v == null || v === "" ? "–" : typeof v === "object" ? JSON.stringify(v) : String(v));

export function useMsg() {
  const [m, setM] = useState(null);
  return [m, (text) => setM({ text, error: false }), (e) => setM({ text: e.message || String(e), error: true })];
}
export const Msg = ({ m }) => (m ? <div className={m.error ? "error" : "info"}>{m.text}</div> : null);
export const Tag = ({ v }) => <span className={`tag ${v}`}>{cell(v)}</span>;

// cols: [{ k, h, r?(row) }]
export function Table({ cols, rows, onRow, selected, empty = "No data" }) {
  return (
    <div className="scroll">
      <table>
        <thead><tr>{cols.map((c) => <th key={c.k + c.h}>{c.h}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} onClick={onRow ? () => onRow(r) : undefined} className={(onRow ? "click " : "") + (selected === r ? "sel" : "")}>
              {cols.map((c) => <td key={c.k + c.h}>{c.r ? c.r(r) : cell(r[c.k])}</td>)}
            </tr>
          ))}
          {rows.length === 0 && <tr><td colSpan={cols.length} className="muted">{empty}</td></tr>}
        </tbody>
      </table>
    </div>
  );
}

export function Pager({ page, setPage, total, limit }) {
  const pages = Math.max(1, Math.ceil(total / limit));
  return (
    <div className="row">
      <button disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</button>
      <span className="muted">Page {page + 1} of {pages} · {total.toLocaleString()} rows</span>
      <button disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button>
    </div>
  );
}

// Server-side paginated list. Returns { rows, total, page, setPage, limit, reload, err }
export function useList(path, params = {}, limit = 25) {
  const [page, setPage] = useState(0);
  const [data, setData] = useState({ rows: [], total: 0 });
  const [err, setErr] = useState(null);
  const key = JSON.stringify(params);
  const load = useCallback(() => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== "" && v != null) qs.set(k, v); });
    qs.set("limit", limit); qs.set("offset", page * limit);
    return get(`${path}?${qs}`).then((d) => { setData(d); setErr(null); }).catch(setErr);
  }, [path, key, page, limit]);
  useEffect(() => { setPage(0); }, [key]);
  useEffect(() => { load(); }, [load]);
  return { ...data, page, setPage, limit, reload: load, err };
}
// Non-paginated fetch with reload
export function useGet(path, deps = []) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  const load = useCallback(() => (path ? get(path).then((d) => { setData(d); setErr(null); }).catch(setErr) : Promise.resolve()), [path, ...deps]);
  useEffect(() => { load(); }, [load]);
  return [data, load, err];
}

// fields: [{ name, label, type: text|number|date|select|checkbox, options:[{v,l}], required, placeholder, step }]
export function Form({ fields, onSubmit, submit = "Save", initial = {}, inline = false, onCancel }) {
  const [v, setV] = useState(() => Object.fromEntries(fields.map((f) => [f.name, initial[f.name] ?? (f.type === "checkbox" ? false : "")])));
  const set = (n, x) => setV((o) => ({ ...o, [n]: x }));
  const go = (e) => {
    e.preventDefault();
    const out = {};
    fields.forEach((f) => {
      let x = v[f.name];
      if (f.type === "number" && x !== "") x = Number(x);
      if (f.type === "checkbox") x = x ? 1 : 0;
      out[f.name] = x === "" ? null : x;
    });
    onSubmit(out);
  };
  return (
    <form onSubmit={go} className={inline ? "row wrap" : "formgrid"}>
      {fields.map((f) => (
        <label key={f.name} className="field">
          <span>{f.label}{f.required && " *"}</span>
          {f.type === "select" ? (
            <select value={v[f.name]} onChange={(e) => set(f.name, e.target.value)} required={f.required}>
              <option value="">{f.placeholder || "—"}</option>
              {f.options.map((o) => <option key={o.v} value={o.v}>{o.l}</option>)}
            </select>
          ) : f.type === "checkbox" ? (
            <input type="checkbox" checked={!!v[f.name]} onChange={(e) => set(f.name, e.target.checked)} />
          ) : (
            <input type={f.type || "text"} step={f.step} value={v[f.name]} placeholder={f.placeholder} required={f.required}
                   onChange={(e) => set(f.name, e.target.value)} />
          )}
        </label>
      ))}
      <div className="row"><button className="primary">{submit}</button>{onCancel && <button type="button" onClick={onCancel}>Cancel</button>}</div>
    </form>
  );
}

// Filter bar: fields like Form, applied on button / Enter
export function Filters({ fields, onApply }) {
  return <Form fields={fields} onSubmit={(v) => onApply(Object.fromEntries(Object.entries(v).filter(([, x]) => x != null)))} submit="Apply" inline />;
}
export function Tabs({ tabs, value, onChange }) {
  return <div className="tabs">{tabs.map(([k, l]) => <button key={k} className={value === k ? "active" : ""} onClick={() => onChange(k)}>{l}</button>)}</div>;
}
export const Bars = ({ items, label, value }) => {
  const max = Math.max(1, ...items.map((i) => Number(i[value]) || 0));
  return items.map((i, n) => (
    <div key={n} className="barrow"><span className="barlabel">{i[label]}</span>
      <div className="bar" style={{ width: `${((Number(i[value]) || 0) / max) * 100}%` }} /><span className="muted">{money(i[value])}</span></div>
  ));
};
export const Toolbar = ({ children }) => <div className="row wrap">{children}</div>;
