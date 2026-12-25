import { useState } from "react";
import { useOutletContext, useNavigate } from "react-router-dom";
import { get, post, patch } from "../api.js";
import { Table, Pager, useList, Tag, money } from "../ui.jsx";
import { hasRole } from "../perms.js";

const INKS = ["#a16207", "#c2410c", "#15803d", "#be123c", "#1d4ed8", "#7e22ce"];
const ink = (s) => INKS[[...s].reduce((a, c) => a + c.charCodeAt(0), 0) % INKS.length];
const cid = (id) => "C" + String(id).padStart(4, "0");

import "../theme.css";

const CSS = `
.m-back { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: grid; place-items: center; z-index: 100; }
.m-box { background: #fff; border-radius: 12px; width: min(520px, 92vw); max-height: 90vh; overflow: auto; }
.m-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 24px; border-bottom: 1px solid #e5e7eb; }
.m-head h2 { margin: 0; }
.m-head button { border: none; background: none; font-size: 24px; color: #64748b; }
.m-body { padding: 20px 24px 24px; }
.m-form { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.m-form label { display: flex; flex-direction: column; gap: 6px; font-weight: 600; }
.m-form input { width: 100%; }
.m-form .full { grid-column: 1 / -1; }
.m-form .save { justify-self: start; background: #1e3a8a; color: #fff; padding: 10px 20px; }
.p-table { overflow: visible; }
.menu-back { position: fixed; inset: 0; z-index: 20; }
.p-table td .menu { position: absolute; right: 0; top: 100%; z-index: 30; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.12); padding: 4px; width: 170px; }
.p-table td .menu button { display: block; width: 100%; text-align: left; font-size: 14px; padding: 8px 12px; }
.p-table td .menu button:hover { background: #f1f5f9; }
.p-table td .menu button.red { color: #dc2626; }
.del { text-align: center; color: #475569; }
.del .mark { width: 56px; height: 56px; margin: 0 auto 12px; border: 4px solid #9ca3af; border-radius: 50%; display: grid; place-items: center; font-size: 30px; font-weight: 700; color: #9ca3af; }
.del .btns { display: flex; justify-content: center; gap: 24px; margin-top: 20px; }
.del .btns button { padding: 12px 22px; font-weight: 600; }
.del .btns button.yes { background: #dc2626; border-color: #dc2626; color: #fff; }
`;

function Modal({ title, onClose, children }) {
  return (
    <div className="m-back" onClick={onClose}>
      <div className="m-box" onClick={(e) => e.stopPropagation()}>
        <div className="m-head"><h2>{title}</h2><button onClick={onClose}>×</button></div>
        <div className="m-body">{children}</div>
      </div>
    </div>
  );
}

export default function Customers() {
  const { user } = useOutletContext();
  const navigate = useNavigate();
  const canEdit = hasRole(user, "sales", "manager");
  const [f, setF] = useState({});
  const list = useList("/customers", { ...f, active: 1 });
  const [form, setForm] = useState(null); // {} = add, customer = edit
  const [del, setDel] = useState(null);
  const [history, setHistory] = useState(null);
  const [menu, setMenu] = useState(null);
  const rows = (list.rows ?? []).filter((r) => r.is_active);
  const editing = form?.customer_id;

  const run = async (action) => {
    try { await action(); setForm(null); setDel(null); list.reload(); }
    catch (e) { alert(e.message); }
  };
  const save = (e) => {
    e.preventDefault();
    // when editing, an emptied box must be sent as null, otherwise the old value silently stays
    const body = Object.fromEntries([...new FormData(e.target)]
      .filter(([, v]) => editing || v !== "").map(([k, v]) => [k, v === "" ? null : v]));
    run(() => (editing ? patch(`/customers/${editing}`, { ...body, version: form.version }) : post("/customers", body)));
  };
  const remove = () => run(() => patch(`/customers/${del.customer_id}/active?active=0`));
  const viewOrders = async (c) => {
    setMenu(null);
    try { setHistory(await get(`/customers/${c.customer_id}`)); }
    catch (e) { alert(e.message); }
  };
  const exportCsv = () => {
    const keys = ["customer_id", "full_name", "phone", "email", "zip", "signup_date", "acquisition_channel"];
    const csv = [keys, ...rows.map((r) => keys.map((k) => r[k]))]
      .map((line) => line.map((v) => `"${String(v ?? "").replaceAll('"', '""')}"`).join(","))
      .join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "customers.csv";
    a.click();
  };

  const field = (label, name, props = {}, full = false) => (
    <label className={full ? "full" : ""}>
      {label}
      <input name={name} defaultValue={form?.[name] ?? ""} readOnly={!canEdit} {...props} />
    </label>
  );

  return (
    <>
      <style>{CSS}</style>
      <div className="hero teal">
        <div>
          <h1>Customers</h1>
          <span>Manage your customers and their details.</span>
        </div>
        <div>
          <button onClick={exportCsv}>Export</button>
          {canEdit && <button className="add" onClick={() => setForm({})}>+ Add Customer</button>}
        </div>
      </div>

      {form && (
        <Modal title={editing ? `Edit ${cid(editing)}` : "Add Customer"} onClose={() => setForm(null)}>
          <form className="m-form" onSubmit={save}>
            {field("Name", "full_name", { required: true }, true)}
            {field("Email", "email", { type: "email" }, true)}
            {field("Phone", "phone")}
            {field("ZIP", "zip", { type: "number", required: true })}
            {editing && field("Signed up", "signup_date", { disabled: true })}
            {field("Channel", "acquisition_channel", {}, !editing)}
            {canEdit && <button type="submit" className="save full">{editing ? "Save changes" : "Add Customer"}</button>}
          </form>
        </Modal>
      )}

      {history && (
        <Modal title={`Orders of ${history.full_name || cid(history.customer_id)}`} onClose={() => setHistory(null)}>
          <Table rows={history.orders} empty="No orders" onRow={(o) => navigate(`/orders?view=${o.order_id}`)} cols={[{ k: "order_id", h: "Order" }, { k: "order_date", h: "Date" },
            { k: "order_status", h: "Status", r: (r) => <Tag v={r.order_status} /> }, { k: "total", h: "Total", r: (r) => money(r.total) }]} />
        </Modal>
      )}

      {del && (
        <Modal title={`Delete ${cid(del.customer_id)}`} onClose={() => setDel(null)}>
          <div className="del">
            <div className="mark">!</div>
            <p>Are you sure you want to delete {del.full_name || cid(del.customer_id)}?</p>
            <small>The customer will be hidden. Order history is kept.</small>
            <div className="btns">
              <button className="yes" onClick={remove}>Yes, I'm sure</button>
              <button onClick={() => setDel(null)}>No, cancel</button>
            </div>
          </div>
        </Modal>
      )}

      {menu && <div className="menu-back" onClick={() => setMenu(null)} />}

      <div className="p-panel">
        <input
          placeholder="Search anything..."
          onChange={(e) => setF(e.target.value ? { q: e.target.value } : {})}
          style={{ width: "100%", maxWidth: 420, padding: "12px 14px", borderRadius: 10, marginBottom: 8 }}
        />
        <table className="p-table">
          <thead>
            <tr><th></th><th>ID</th><th>Name</th><th>Phone</th><th>ZIP</th><th>Signed up</th><th>Channel</th><th></th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.customer_id}>
                <td><div className="p-icon" style={{ background: ink(r.full_name || "?"), color: "#fff" }}>{(r.full_name || "?")[0]}</div></td>
                <td>{cid(r.customer_id)}</td>
                <td>{r.full_name}<div className="muted">{r.email}</div></td>
                <td>{r.phone}</td>
                <td>{r.zip}</td>
                <td>{r.signup_date}</td>
                <td>{r.acquisition_channel}</td>
                <td style={{ position: "relative" }}>
                  <button onClick={() => setMenu(r.customer_id)}>⋯</button>
                  {menu === r.customer_id && (
                    <div className="menu">
                      <button onClick={() => viewOrders(r)}>View orders</button>
                      <button onClick={() => { setForm(r); setMenu(null); }}>{canEdit ? "Edit customer" : "View details"}</button>
                      {canEdit && <button className="red" onClick={() => { setDel(r); setMenu(null); }}>Delete customer</button>}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Pager {...list} />
      </div>
    </>
  );
}