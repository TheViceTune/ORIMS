import { useState } from "react";
import { post, put } from "../api.js";
import { Pager, Form, Msg, useMsg, useList, useGet } from "../ui.jsx";

const pid = (id) => "PR" + String(id).padStart(4, "0");
const day = (n) => {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return d.toLocaleDateString("en-CA"); // YYYY-MM-DD
};

const CSS = `
.m-back { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: grid; place-items: center; z-index: 100; }
.m-box { background: #fff; border-radius: 12px; width: min(640px, 92vw); max-height: 90vh; overflow: auto; }
.m-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 24px; border-bottom: 1px solid #e5e7eb; }
.m-head h2 { margin: 0; }
.m-head button { border: none; background: none; font-size: 24px; color: #64748b; }
.m-body { padding: 20px 24px 24px; }
.p-table { overflow: visible; }
.menu-back { position: fixed; inset: 0; z-index: 20; }
.p-table td .menu { position: absolute; right: 0; top: 100%; z-index: 30; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.12); padding: 4px; width: 160px; }
.p-table td .menu button { display: block; width: 100%; text-align: left; font-size: 14px; padding: 8px 12px; }
.p-table td .menu button:hover { background: #f1f5f9; }
`;

export default function Promotions() {
  const [f, setF] = useState({});
  const list = useList("/promotions", f);
  const [cats] = useGet("/categories");
  const [edit, setEdit] = useState(null);
  const [menu, setMenu] = useState(null);
  const [m, ok, fail] = useMsg();
  const rows = list.rows ?? [];

  const filter = (k, v) => {
    const n = { ...f, [k]: v };
    if (!v) delete n[k];
    setF(n);
  };
  const save = async (v) => {
    try {
      edit.promo_id ? await put(`/promotions/${edit.promo_id}`, v) : await post("/promotions", v);
      ok("Promotion saved"); setEdit(null); list.reload();
    } catch (e) { fail(e); }
  };
  const toggle = async (r) => {
    setMenu(null);
    let { start_date, end_date } = r;
    if (r.is_active_now) {
      end_date = day(-1);
      if (start_date > end_date) start_date = end_date;
    } else {
      if (start_date > day(0)) start_date = day(0);
      if (end_date < day(0)) end_date = day(30);
    }
    if (!window.confirm(`${r.is_active_now ? "Deactivate" : "Activate"} ${r.promo_name}? Dates will be ${start_date} to ${end_date}.`)) return;
    const { promo_name, promo_type, discount_value, applicable_category } = r;
    try {
      await put(`/promotions/${r.promo_id}`, { promo_name, promo_type, discount_value, applicable_category, start_date, end_date });
      ok("Promotion updated");
      list.reload();
    } catch (e) { fail(e); }
  };
  const exportCsv = () => {
    const keys = ["promo_id", "promo_name", "promo_type", "discount_value", "start_date", "end_date", "applicable_category"];
    const csv = [keys, ...rows.map((r) => keys.map((k) => r[k]))]
      .map((line) => line.map((v) => `"${String(v ?? "").replaceAll('"', '""')}"`).join(","))
      .join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "promotions.csv";
    a.click();
  };

  return (
    <>
      <style>{CSS}</style>
      <div className="p-actions">
        <button onClick={exportCsv}>Export</button>
        <button className="dark" onClick={() => setEdit({})}>+ Add Promotion</button>
      </div>

      {menu && <div className="menu-back" onClick={() => setMenu(null)} />}

      <div className="p-panel">
        <h1>Promotions</h1>
        <p className="muted">Manage your promotions and their details.</p>
        <div className="row wrap">
          <input placeholder="Search anything..." style={{ width: 320 }} onChange={(e) => filter("q", e.target.value)} />
          <select onChange={(e) => filter("active", e.target.value)}>
            <option value="">All promotions</option>
            <option value="1">Active today</option>
          </select>
        </div>
        {!edit && <Msg m={m} />}
        <table className="p-table">
          <thead>
            <tr><th></th><th>ID</th><th>Name</th><th>Discount</th><th>Start</th><th>End</th><th>Category</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.promo_id}>
                <td><div className="p-icon" style={{ background: "#1d4ed8", color: "#fff" }}>%</div></td>
                <td>{pid(r.promo_id)}</td>
                <td>{r.promo_name}<div className="muted">{r.promo_type}</div></td>
                <td>{r.promo_type === "percentage" ? `${Number(r.discount_value)}%` : `${r.discount_value} / unit`}</td>
                <td>{r.start_date}</td>
                <td>{r.end_date}</td>
                <td><span className="p-badge">{r.applicable_category || "All"}</span></td>
                <td><span className="p-badge" style={{ color: r.is_active_now ? "#15803d" : "#be123c" }}>{r.is_active_now ? "active" : "inactive"}</span></td>
                <td style={{ position: "relative" }}>
                  <button onClick={() => setMenu(r.promo_id)}>⋯</button>
                  {menu === r.promo_id && (
                    <div className="menu">
                      <button onClick={() => { setEdit(r); setMenu(null); }}>Edit</button>
                      <button onClick={() => toggle(r)}>{r.is_active_now ? "Deactivate" : "Activate"}</button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Pager {...list} />
      </div>

      {edit && (
        <div className="m-back" onClick={() => setEdit(null)}>
          <div className="m-box" onClick={(e) => e.stopPropagation()}>
            <div className="m-head">
              <h2>{edit.promo_id ? `Edit ${pid(edit.promo_id)}` : "Add Promotion"}</h2>
              <button type="button" onClick={() => setEdit(null)}>×</button>
            </div>
            <div className="m-body">
              <Msg m={m} />
              <Form key={edit.promo_id || "new"} initial={edit} onSubmit={save} onCancel={() => setEdit(null)} fields={[
                { name: "promo_name", label: "Name", required: true },
                { name: "promo_type", label: "Type", type: "select", required: true, options: [{ v: "percentage", l: "Percentage (e.g. 10 = 10%)" }, { v: "fixed", l: "Fixed amount per unit" }] },
                { name: "discount_value", label: "Value", type: "number", step: "0.01", required: true },
                { name: "start_date", label: "Start", type: "date", required: true },
                { name: "end_date", label: "End", type: "date", required: true },
                { name: "applicable_category", label: "Category (blank = all)", type: "select", options: (cats || []).map((c) => ({ v: c.name, l: c.name })) }]} />
            </div>
          </div>
        </div>
      )}
    </>
  );
}