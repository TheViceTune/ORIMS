import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { post, patch, del, upload } from "../api.js";
import { Table, Form, Msg, useMsg, useGet, Tabs, Tag, money } from "../ui.jsx";
import { hasRole } from "../perms.js";

export default function Suppliers() {
  const { user } = useOutletContext();
  const mgr = hasRole(user, "manager");
  const [tab, setTab] = useState("dir");
  const [rows, reload] = useGet("/suppliers");
  const [sid, setSid] = useState("");
  const [m, ok, fail] = useMsg();
  const [edit, setEdit] = useState(null);
  const [contracts, reloadC] = useGet(sid ? `/suppliers/${sid}/contracts` : null, [sid]);
  const [maps, reloadM] = useGet(sid ? `/suppliers/${sid}/products` : null, [sid]);
  const [expiring, reloadE] = useGet("/supplier-contracts/expiring?days=60");
  const [imp, setImp] = useState({ kind: "suppliers", mode: "insert_only", file: null });
  const [report, setReport] = useState(null);
  const supOpts = (rows || []).map((s) => ({ v: s.supplier_id, l: `${s.supplier_id} – ${s.supplier_name}` }));

  const run = async (fn, msg, after) => { try { await fn(); ok(msg); after && after(); } catch (e) { fail(e); } };
  const saveSup = (v) => run(() => (edit.supplier_id ? patch(`/suppliers/${edit.supplier_id}`, { ...v, version: edit.version }) : post("/suppliers", v)), "Supplier saved", () => { setEdit(null); reload(); });
  const doImport = async (e) => {
    e.preventDefault();
    if (!imp.file) return fail(new Error("Choose a CSV file"));
    try { setReport(await upload(`/imports/${imp.kind}?mode=${imp.mode}`, imp.file)); ok("Import finished"); reload(); reloadC(); reloadM(); } catch (x) { fail(x); }
  };

  return (
    <>
      <h1>Suppliers</h1>
      <Tabs value={tab} onChange={setTab} tabs={[["dir", "Directory"], ["con", "Contracts"], ["map", "Supplier products"], ["imp", "CSV import"]]} />
      <Msg m={m} />
      {tab === "dir" && (<>
        {mgr && <div className="row"><button className="primary" onClick={() => setEdit({})}>+ New supplier</button></div>}
        {edit && <div className="panel"><Form key={edit.supplier_id || "new"} initial={edit} onSubmit={saveSup} onCancel={() => setEdit(null)} fields={[
          { name: "supplier_name", label: "Name", required: true }, { name: "phone", label: "Phone" }, { name: "email", label: "Email" },
          { name: "address", label: "Address" }, { name: "lead_time_days", label: "Lead time (days)", type: "number" }]} /></div>}
        <Table rows={rows || []} cols={[{ k: "supplier_id", h: "ID" }, { k: "supplier_name", h: "Name" }, { k: "phone", h: "Phone" }, { k: "email", h: "Email" }, { k: "address", h: "Address" },
          { k: "product_count", h: "Products" }, { k: "contract_until", h: "Contract until" }, { k: "is_active", h: "Status", r: (r) => <Tag v={r.is_active ? "active" : "inactive"} /> },
          ...(mgr ? [{ k: "x", h: "", r: (r) => <span className="actions"><button onClick={() => setEdit(r)}>Edit</button>
            <button onClick={() => run(() => patch(`/suppliers/${r.supplier_id}`, { is_active: r.is_active ? 0 : 1, version: r.version }), "Updated", reload)}>{r.is_active ? "Deactivate" : "Activate"}</button></span> }] : [])]} />
      </>)}

      {tab !== "dir" && tab !== "imp" && (
        <div className="row"><label className="field"><span>Supplier</span>
          <select value={sid} onChange={(e) => setSid(e.target.value)}><option value="">Select…</option>{supOpts.map((o) => <option key={o.v} value={o.v}>{o.l}</option>)}</select></label></div>)}

      {tab === "con" && (<>
        <h3>Contracts expiring within 60 days</h3>
        <Table rows={expiring || []} cols={[{ k: "supplier_name", h: "Supplier" }, { k: "contract_id", h: "Contract" }, { k: "end_date", h: "Ends" }, { k: "days_left", h: "Days left" }]} empty="None" />
        {sid && (<>
          <h3>Contracts for supplier #{sid}</h3>
          {mgr && <div className="panel"><Form inline submit="Add contract" onSubmit={(v) => run(() => post(`/suppliers/${sid}/contracts`, { ...v, status: v.status || "active" }), "Contract added", () => { reloadC(); reloadE(); })}
            fields={[{ name: "start_date", label: "Start", type: "date", required: true }, { name: "end_date", label: "End", type: "date", required: true }, { name: "payment_terms", label: "Payment terms" },
              { name: "status", label: "Status", type: "select", options: ["active", "draft", "expired", "terminated"].map((s) => ({ v: s, l: s })) }]} /></div>}
          <Table rows={contracts || []} cols={[{ k: "contract_id", h: "ID" }, { k: "start_date", h: "Start" }, { k: "end_date", h: "End" }, { k: "days_left", h: "Days left" }, { k: "payment_terms", h: "Terms" },
            { k: "status", h: "Status", r: (r) => <Tag v={r.status} /> },
            ...(mgr ? [{ k: "x", h: "", r: (r) => r.status === "active" && <button onClick={() => run(() => patch(`/supplier-contracts/${r.contract_id}/status?status=terminated`), "Terminated", () => { reloadC(); reloadE(); })}>Terminate</button> }] : [])]} />
        </>)}
      </>)}

      {tab === "map" && sid && (<>
        <h3>Products supplied by #{sid}</h3>
        {mgr && <div className="panel"><Form inline submit="Add / update mapping" onSubmit={(v) => run(() => post(`/suppliers/${sid}/products`, { ...v, is_preferred: v.is_preferred || 0 }), "Mapping saved", reloadM)}
          fields={[{ name: "product_id", label: "Product ID", type: "number", required: true }, { name: "supplier_sku", label: "Supplier SKU" }, { name: "unit_cost", label: "Unit cost", type: "number", step: "0.01", required: true },
            { name: "lead_time_days", label: "Lead time", type: "number" }, { name: "minimum_order_qty", label: "Min order qty", type: "number" }, { name: "is_preferred", label: "Preferred", type: "checkbox" }]} /></div>}
        <Table rows={maps || []} cols={[{ k: "product_id", h: "Product" }, { k: "product_name", h: "Name" }, { k: "supplier_sku", h: "Supplier SKU" }, { k: "unit_cost", h: "Unit cost", r: (r) => money(r.unit_cost) },
          { k: "lead_time_days", h: "Lead time" }, { k: "minimum_order_qty", h: "MOQ" }, { k: "is_preferred", h: "Preferred", r: (r) => (r.is_preferred ? "Yes" : "") },
          ...(mgr ? [{ k: "x", h: "", r: (r) => <button onClick={() => run(() => del(`/suppliers/${sid}/products/${r.product_id}`), "Removed", reloadM)}>Remove</button> }] : [])]} />
      </>)}

      {tab === "imp" && (mgr ? (
        <form onSubmit={doImport} className="panel">
          <h3>Import supplier CSV</h3>
          <p className="muted small">Headers — suppliers: supplier_id,name,phone,email,address,is_active · supplier_contracts: contract_id,supplier_id,start_date,end_date,payment_terms,status · supplier_products: supplier_id,product_id,supplier_sku,unit_cost,lead_time_days,minimum_order_qty,is_preferred. Import in that order.</p>
          <div className="row wrap">
            <label className="field"><span>File type</span><select value={imp.kind} onChange={(e) => setImp({ ...imp, kind: e.target.value })}>
              {["suppliers", "supplier_contracts", "supplier_products"].map((k) => <option key={k}>{k}</option>)}</select></label>
            <label className="field"><span>Mode</span><select value={imp.mode} onChange={(e) => setImp({ ...imp, mode: e.target.value })}>
              <option value="insert_only">insert_only (reject duplicates)</option><option value="upsert">upsert (update existing)</option></select></label>
            <label className="field"><span>CSV file</span><input type="file" accept=".csv" onChange={(e) => setImp({ ...imp, file: e.target.files[0] })} /></label>
            <button className="primary">Import</button>
          </div>
          {report && <div className="info">Inserted {report.inserted} · updated {report.updated} · unchanged {report.unchanged} · rejected {report.rejected}
            {report.errors.length > 0 && <ul>{report.errors.map((x, i) => <li key={i}>{x}</li>)}</ul>}</div>}
        </form>) : <p className="muted">Only managers and admins can import.</p>)}
    </>
  );
}
