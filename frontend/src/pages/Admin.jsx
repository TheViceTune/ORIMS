import { useState } from "react";
import { post, patch } from "../api.js";
import { Table, Pager, Filters, Form, Msg, useMsg, useList, useGet, Tabs, Tag } from "../ui.jsx";

const ROLES = ["admin", "manager", "warehouse", "sales"].map((r) => ({ v: r, l: r }));

export default function Admin() {
  const [tab, setTab] = useState("users");
  return (<><h1>Users & Audit</h1><Tabs value={tab} onChange={setTab} tabs={[["users", "Employees / users"], ["audit", "Audit log"]]} />{tab === "users" ? <Users /> : <Audit />}</>);
}

function Users() {
  const [rows, reload] = useGet("/users");
  const [m, ok, fail] = useMsg();
  const run = async (fn, msg) => { try { await fn(); ok(msg); reload(); } catch (e) { fail(e); } };
  const reset = (u) => { const pw = window.prompt(`New password for ${u.username} (min 6 characters)`); if (pw) run(() => patch(`/users/${u.user_id}`, { password: pw }), "Password changed"); };
  return (
    <>
      <Msg m={m} />
      <div className="panel"><h3>New user</h3>
        <Form inline submit="Create" onSubmit={(v) => run(() => post("/auth/users", v), `User ${v.username} created`)} fields={[{ name: "username", label: "Username", required: true },
          { name: "password", label: "Password", type: "password", required: true }, { name: "role", label: "Role", type: "select", options: ROLES, required: true }]} /></div>
      <Table rows={rows || []} cols={[{ k: "user_id", h: "ID" }, { k: "username", h: "Username" },
        { k: "role", h: "Role", r: (u) => <select value={u.role} onChange={(e) => run(() => patch(`/users/${u.user_id}`, { role: e.target.value }), "Role changed")}>
          {[...ROLES, { v: "staff", l: "staff" }].map((o) => <option key={o.v} value={o.v}>{o.l}</option>)}</select> },
        { k: "is_active", h: "Status", r: (u) => <Tag v={u.is_active ? "active" : "inactive"} /> }, { k: "created_at", h: "Created" },
        { k: "x", h: "", r: (u) => <span className="actions"><button onClick={() => run(() => patch(`/users/${u.user_id}`, { is_active: u.is_active ? 0 : 1 }), "Updated")}>{u.is_active ? "Disable" : "Enable"}</button>
          <button onClick={() => reset(u)}>Reset password</button></span> }]} />
    </>
  );
}

function Audit() {
  const [f, setF] = useState({});
  const list = useList("/audit", f);
  const [open, setOpen] = useState(null);
  return (
    <>
      <Filters onApply={setF} fields={[{ name: "table_name", label: "Table" }, { name: "action", label: "Action contains" }, { name: "user_id", label: "User ID", type: "number" }, { name: "record_id", label: "Record ID" }]} />
      <Table rows={list.rows} selected={open} onRow={setOpen} cols={[{ k: "audit_id", h: "#" }, { k: "created_at", h: "When" }, { k: "username", h: "User" }, { k: "action", h: "Action" }, { k: "table_name", h: "Table" }, { k: "record_id", h: "Record" }]} />
      <Pager {...list} />
      {open && <div className="panel"><h3>Audit event #{open.audit_id}</h3><div className="cols"><div><h4>Old</h4><pre>{open.old_value ? JSON.stringify(typeof open.old_value === "string" ? JSON.parse(open.old_value) : open.old_value, null, 2) : "–"}</pre></div>
        <div><h4>New</h4><pre>{open.new_value ? JSON.stringify(typeof open.new_value === "string" ? JSON.parse(open.new_value) : open.new_value, null, 2) : "–"}</pre></div></div></div>}
    </>
  );
}
