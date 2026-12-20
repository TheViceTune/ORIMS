import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { get, post, patch } from "../api.js";
import { Table, Pager, Filters, Form, Msg, useMsg, useList, Tag, money } from "../ui.jsx";
import { hasRole } from "../perms.js";

export default function Customers() {
  const { user } = useOutletContext();
  const canEdit = hasRole(user, "sales", "manager");
  const [f, setF] = useState({});
  const list = useList("/customers", f);
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(null);
  const [m, ok, fail] = useMsg();
  const create = async (v) => { try { const r = await post("/customers", v); ok(`Customer #${r.customer_id} created`); setOpen(false); list.reload(); } catch (e) { fail(e); } };
  const view = async (c) => { try { setSel(await get(`/customers/${c.customer_id}`)); } catch (e) { fail(e); } };
  const toggle = async () => { try { await patch(`/customers/${sel.customer_id}/active?active=${sel.is_active ? 0 : 1}`); ok("Updated"); list.reload(); setSel(await get(`/customers/${sel.customer_id}`)); } catch (e) { fail(e); } };
  return (
    <>
      <h1>Customers</h1>
      <Filters onApply={setF} fields={[{ name: "q", label: "Search ID / name / email / phone" }]} />
      {canEdit && <div className="row"><button className="primary" onClick={() => setOpen(!open)}>+ New customer</button></div>}
      <Msg m={m} />
      {open && <div className="panel"><Form onSubmit={create} onCancel={() => setOpen(false)} fields={[
        { name: "full_name", label: "Full name", required: true }, { name: "phone", label: "Phone" }, { name: "email", label: "Email" },
        { name: "zip", label: "ZIP (must exist in geography)", type: "number", required: true }, { name: "gender", label: "Gender" },
        { name: "age_group", label: "Age group" }, { name: "acquisition_channel", label: "Acquisition channel" }]} /></div>}
      <Table rows={list.rows} selected={sel} onRow={view} cols={[{ k: "customer_id", h: "ID" }, { k: "full_name", h: "Name" }, { k: "phone", h: "Phone" }, { k: "email", h: "Email" },
        { k: "zip", h: "ZIP" }, { k: "signup_date", h: "Signed up" }, { k: "acquisition_channel", h: "Channel" }, { k: "is_active", h: "Status", r: (r) => <Tag v={r.is_active ? "active" : "inactive"} /> }]} />
      <Pager {...list} />
      {sel && <div className="panel"><h3>Customer #{sel.customer_id} {sel.full_name && `– ${sel.full_name}`}</h3>
        {canEdit && <button onClick={toggle}>{sel.is_active ? "Deactivate" : "Activate"}</button>}
        <h4>Purchase history</h4>
        <Table rows={sel.orders} cols={[{ k: "order_id", h: "Order" }, { k: "order_date", h: "Date" }, { k: "order_status", h: "Status", r: (r) => <Tag v={r.order_status} /> }, { k: "total", h: "Total", r: (r) => money(r.total) }]} empty="No orders" /></div>}
    </>
  );
}
