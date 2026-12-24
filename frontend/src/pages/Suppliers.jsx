import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { post, patch, del, upload } from "../api.js";
import { Table, Form, Msg, useMsg, useGet, Tag, money } from "../ui.jsx";
import { hasRole } from "../perms.js";

const INKS = ["#a16207", "#c2410c", "#15803d", "#be123c", "#1d4ed8", "#7e22ce"];
const ink = (s = "?") => INKS[[...s].reduce((a, c) => a + c.charCodeAt(0), 0) % INKS.length];
const code = (id) => "S" + String(id).padStart(4, "0");

import "../theme.css";

const CSS = `
.m-back { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: grid; place-items: center; z-index: 100; }
.m-box { background: #fff; border-radius: 12px; width: min(820px, 94vw); max-height: 90vh; overflow: auto; }
.m-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 24px; border-bottom: 1px solid #e5e7eb; }
.m-head h2 { margin: 0; }
.m-head button { border: none; background: none; font-size: 24px; color: #64748b; }
.m-body { padding: 20px 24px 24px; }
.p-table { overflow: visible; }
.menu-back { position: fixed; inset: 0; z-index: 20; }
.p-table td .menu { position: absolute; right: 0; top: 100%; z-index: 30; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.12); padding: 4px; width: 170px; }
.p-table td .menu button { display: block; width: 100%; text-align: left; font-size: 14px; padding: 8px 12px; }
.p-table td .menu button:hover { background: #f1f5f9; }
.p-table td .menu button.red { color: #dc2626; }
`;

function Modal({ title, onClose, children }) {
  return (
    <div className="m-back" onClick={onClose}>
      <div className="m-box" onClick={(e) => e.stopPropagation()}>
        <div className="m-head"><h2>{title}</h2><button type="button" onClick={onClose}>×</button></div>
        <div className="m-body">{children}</div>
      </div>
    </div>
  );
}

export default function Suppliers() {
  const { user } = useOutletContext();
  const mgr = hasRole(user, "manager");
  const [data, reload] = useGet("/suppliers");
  const [q, setQ] = useState("");
  const [inactive, setInactive] = useState(false);
  const [menu, setMenu] = useState(null);
  const [view, setView] = useState(null);
  const [edit, setEdit] = useState(null);
  const [remove, setRemove] = useState(null);
  const [importing, setImporting] = useState(false);
  const [imp, setImp] = useState({ kind: "suppliers", mode: "insert_only", file: null });
  const [report, setReport] = useState(null);
  const [m, ok, fail] = useMsg();
  const sid = view?.supplier_id;
  const [maps, reloadM] = useGet(sid ? `/suppliers/${sid}/products` : null, [sid]);
  const [contracts, reloadC] = useGet(sid ? `/suppliers/${sid}/contracts` : null, [sid]);

  const rows = (data || []).filter((s) => (inactive ? !s.is_active : s.is_active) &&
    `${s.supplier_id} ${code(s.supplier_id)} ${s.supplier_name} ${s.email || ""} ${s.phone || ""}`.toLowerCase().includes(q.toLowerCase()));

  const run = async (fn, msg, after) => { try { await fn(); ok(msg); after && after(); } catch (e) { fail(e); } };
  const save = (v) => run(() => (edit.supplier_id ? patch(`/suppliers/${edit.supplier_id}`, { ...v, version: edit.version }) : post("/suppliers", v)), "Supplier saved", () => { setEdit(null); reload(); });
  const setActive = (s, is_active) => run(() => patch(`/suppliers/${s.supplier_id}`, { is_active, version: s.version }), "Updated", () => { setRemove(null); setMenu(null); reload(); });
  const doImport = async (e) => {
    e.preventDefault();
    if (!imp.file) return fail(new Error("Choose a CSV file"));
    try { setReport(await upload(`/imports/${imp.kind}?mode=${imp.mode}`, imp.file)); ok("Import finished"); reload(); } catch (x) { fail(x); }
  };
  const exportCsv = () => {
    const keys = ["supplier_id", "supplier_name", "phone", "email", "address", "product_count", "contract_until", "is_active"];
    const csv = [keys, ...rows.map((r) => keys.map((k) => r[k]))]
      .map((line) => line.map((v) => `"${String(v ?? "").replaceAll('"', '""')}"`).join(","))
      .join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "suppliers.csv";
    a.click();
  };

  return (
    <>
      <style>{CSS}</style>
      <div className="hero blue">
        <div>
          <h1>Suppliers</h1>
          <span>Manage your suppliers and their details.</span>
        </div>
        <div>
          {mgr && <button onClick={() => setImporting(true)}>Import CSV</button>}
          <button onClick={exportCsv}>Export</button>
          {mgr && <button className="add" onClick={() => setEdit({})}>+ Add Supplier</button>}
        </div>
      </div>

      {menu && <div className="menu-back" onClick={() => setMenu(null)} />}

      <div className="p-panel">
        <div className="row wrap">
          <input placeholder="Search anything..." style={{ width: 320 }} value={q} onChange={(e) => setQ(e.target.value)} />
          <label className="muted"><input type="checkbox" checked={inactive} onChange={(e) => setInactive(e.target.checked)} /> Show deleted</label>
        </div>
        <Msg m={m} />
        <table className="p-table">
          <thead>
            <tr><th></th><th>ID</th><th>Name</th><th>Phone</th><th>Address</th><th>Products</th><th>Contract until</th><th></th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.supplier_id}>
                <td><div className="p-icon" style={{ background: ink(r.supplier_name), color: "#fff" }}>{r.supplier_name?.[0]}</div></td>
                <td>{code(r.supplier_id)}</td>
                <td>{r.supplier_name}<div className="muted">{r.email}</div></td>
                <td>{r.phone || "–"}</td>
                <td>{r.address || "–"}</td>
                <td>{r.product_count}</td>
                <td>{r.contract_until || "–"}</td>
                <td style={{ position: "relative" }}>
                  <button onClick={() => setMenu(r.supplier_id)}>⋯</button>
                  {menu === r.supplier_id && (
                    <div className="menu">
                      <button onClick={() => { setView(r); setMenu(null); }}>View details</button>
                      {mgr && <button onClick={() => { setEdit(r); setMenu(null); }}>Edit supplier</button>}
                      {mgr && (r.is_active
                        ? <button className="red" onClick={() => { setRemove(r); setMenu(null); }}>Delete supplier</button>
                        : <button onClick={() => setActive(r, 1)}>Restore supplier</button>)}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {view && (
        <Modal title={`${code(sid)} · ${view.supplier_name}`} onClose={() => setView(null)}>
          <Msg m={m} />
          <h4>Products of this supplier</h4>
          {mgr && <Form inline submit="Add / update product" onSubmit={(v) => run(() => post(`/suppliers/${sid}/products`, { ...v, is_preferred: v.is_preferred || 0 }), "Product saved", () => { reloadM(); reload(); })}
            fields={[{ name: "product_id", label: "Product ID", type: "number", required: true }, { name: "supplier_sku", label: "Supplier SKU" }, { name: "unit_cost", label: "Unit cost", type: "number", step: "0.01", required: true },
              { name: "lead_time_days", label: "Lead time", type: "number" }, { name: "minimum_order_qty", label: "Min order qty", type: "number" }, { name: "is_preferred", label: "Preferred", type: "checkbox" }]} />}
          <div style={{ maxHeight: 320, overflow: "auto" }}>
            <Table rows={maps || []} empty="No products" cols={[{ k: "product_id", h: "Product ID" }, { k: "product_name", h: "Name" }, { k: "supplier_sku", h: "Supplier SKU" },
              { k: "unit_cost", h: "Unit cost", r: (r) => money(r.unit_cost) }, { k: "lead_time_days", h: "Lead time" }, { k: "minimum_order_qty", h: "MOQ" },
              ...(mgr ? [{ k: "x", h: "", r: (r) => <button onClick={() => window.confirm("Remove this product from the supplier?") && run(() => del(`/suppliers/${sid}/products/${r.product_id}`), "Removed", () => { reloadM(); reload(); })}>Remove</button> }] : [])]} />
          </div>

          <h4>Contracts</h4>
          {mgr && <Form inline submit="Add contract" onSubmit={(v) => run(() => post(`/suppliers/${sid}/contracts`, { ...v, status: v.status || "active" }), "Contract added", () => { reloadC(); reload(); })}
            fields={[{ name: "start_date", label: "Start", type: "date", required: true }, { name: "end_date", label: "End", type: "date", required: true }, { name: "payment_terms", label: "Payment terms" },
              { name: "status", label: "Status", type: "select", options: ["active", "draft", "expired", "terminated"].map((s) => ({ v: s, l: s })) }]} />}
          <Table rows={contracts || []} empty="No contracts" cols={[{ k: "contract_id", h: "ID" }, { k: "start_date", h: "Start" }, { k: "end_date", h: "End" }, { k: "payment_terms", h: "Terms" },
            { k: "status", h: "Status", r: (r) => <Tag v={r.status} /> },
            ...(mgr ? [{ k: "x", h: "", r: (r) => r.status === "active" && <button onClick={() => window.confirm("Terminate this contract?") && run(() => patch(`/supplier-contracts/${r.contract_id}/status?status=terminated`), "Terminated", () => { reloadC(); reload(); })}>Terminate</button> }] : [])]} />
        </Modal>
      )}

      {edit && (
        <Modal title={edit.supplier_id ? `Edit ${code(edit.supplier_id)}` : "Add Supplier"} onClose={() => setEdit(null)}>
          <Msg m={m} />
          <Form key={edit.supplier_id || "new"} initial={edit} onSubmit={save} onCancel={() => setEdit(null)} fields={[
            { name: "supplier_name", label: "Name", required: true }, { name: "phone", label: "Phone" }, { name: "email", label: "Email" },
            { name: "address", label: "Address" }, { name: "lead_time_days", label: "Lead time (days)", type: "number" }]} />
        </Modal>
      )}

      {remove && (
        <Modal title={`Delete ${code(remove.supplier_id)}`} onClose={() => setRemove(null)}>
          <p>Are you sure you want to delete {remove.supplier_name}? It will be hidden and can be restored.</p>
          <div className="p-actions">
            <button onClick={() => setRemove(null)}>No, cancel</button>
            <button className="dark" onClick={() => setActive(remove, 0)}>Yes, I'm sure</button>
          </div>
        </Modal>
      )}

      {importing && (
        <Modal title="Import CSV" onClose={() => setImporting(false)}>
          <Msg m={m} />
          <form onSubmit={doImport}>
            <p className="muted small">Import suppliers first, then contracts, then supplier products.</p>
            <div className="row wrap">
              <select value={imp.kind} onChange={(e) => setImp({ ...imp, kind: e.target.value })}>
                {["suppliers", "supplier_contracts", "supplier_products"].map((k) => <option key={k}>{k}</option>)}
              </select>
              <select value={imp.mode} onChange={(e) => setImp({ ...imp, mode: e.target.value })}>
                <option value="insert_only">insert_only</option>
                <option value="upsert">upsert</option>
              </select>
              <input type="file" accept=".csv" onChange={(e) => setImp({ ...imp, file: e.target.files[0] })} />
              <button className="primary">Import</button>
            </div>
            {report && <div className="info">Inserted {report.inserted} · updated {report.updated} · unchanged {report.unchanged} · rejected {report.rejected}
              {report.errors?.length > 0 && <ul>{report.errors.map((x, i) => <li key={i}>{x}</li>)}</ul>}</div>}
          </form>
        </Modal>
      )}
    </>
  );
}