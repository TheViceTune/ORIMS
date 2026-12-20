import { useState } from "react";
import { post, put } from "../api.js";
import { Table, Pager, Filters, Form, Msg, useMsg, useList, useGet, Tag } from "../ui.jsx";

export default function Promotions() {
  const [f, setF] = useState({});
  const list = useList("/promotions", f);
  const [cats] = useGet("/categories");
  const [edit, setEdit] = useState(null);
  const [m, ok, fail] = useMsg();
  const save = async (v) => {
    try { edit.promo_id ? await put(`/promotions/${edit.promo_id}`, v) : await post("/promotions", v); ok("Promotion saved"); setEdit(null); list.reload(); }
    catch (e) { fail(e); }
  };
  return (
    <>
      <h1>Promotions</h1>
      <Filters onApply={setF} fields={[{ name: "q", label: "Name" }, { name: "active", label: "Active today", type: "select", options: [{ v: 1, l: "Active today only" }] }]} />
      <div className="row"><button className="primary" onClick={() => setEdit({})}>+ New promotion</button></div>
      <Msg m={m} />
      {edit && <div className="panel"><h3>{edit.promo_id ? `Edit promotion #${edit.promo_id}` : "New promotion"}</h3>
        <Form key={edit.promo_id || "new"} initial={edit} onSubmit={save} onCancel={() => setEdit(null)} fields={[
          { name: "promo_name", label: "Name", required: true },
          { name: "promo_type", label: "Type", type: "select", required: true, options: [{ v: "percentage", l: "Percentage (e.g. 10 = 10%)" }, { v: "fixed", l: "Fixed amount per unit" }] },
          { name: "discount_value", label: "Value", type: "number", step: "0.01", required: true },
          { name: "start_date", label: "Start", type: "date", required: true }, { name: "end_date", label: "End", type: "date", required: true },
          { name: "applicable_category", label: "Category (blank = all)", type: "select", options: (cats || []).map((c) => ({ v: c.name, l: c.name })) }]} /></div>}
      <Table rows={list.rows} cols={[{ k: "promo_id", h: "ID" }, { k: "promo_name", h: "Name" }, { k: "promo_type", h: "Type" }, { k: "discount_value", h: "Value" },
        { k: "start_date", h: "Start" }, { k: "end_date", h: "End" }, { k: "applicable_category", h: "Category", r: (r) => r.applicable_category || "All" },
        { k: "is_active_now", h: "Today", r: (r) => <Tag v={r.is_active_now ? "active" : "inactive"} /> }, { k: "x", h: "", r: (r) => <button onClick={() => setEdit(r)}>Edit</button> }]} />
      <Pager {...list} />
      <p className="muted small">Promotions are validated and applied on the server when an order is created (date window and category). Discounts are stored on each order line and never change afterwards.</p>
    </>
  );
}
