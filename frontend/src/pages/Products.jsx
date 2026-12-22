import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { get, post, patch } from "../api.js";
import { Table, Pager, Filters, Form, Msg, useMsg, useList, useGet, Tag, money } from "../ui.jsx";
import { hasRole } from "../perms.js";

export default function Products() {
  const { user } = useOutletContext();
  const mgr = hasRole(user, "manager");
  const [f, setF] = useState({});
  const list = useList("/products", f);
  const [cats] = useGet("/categories");
  const [edit, setEdit] = useState(null);           // null | {} (new) | product row
  const [m, ok, fail] = useMsg();
  const catOpts = (cats || []).map((c) => ({ v: c.name, l: c.name }));

  const save = async (v) => {
    try {
      if (edit.product_id) { await patch(`/products/${edit.product_id}`, { ...v, version: edit.version }); ok("Product updated"); }
      else { const r = await post("/products", v); ok(`Product #${r.product_id} created`); }
      setEdit(null); list.reload();
    } catch (e) { fail(e); }
  };
  const toggle = async (p) => { try { await patch(`/products/${p.product_id}`, { is_active: p.is_active ? 0 : 1, version: p.version }); list.reload(); } catch (e) { fail(e); } };
  const sizes = ["S", "M", "L", "XL"].map((s) => ({ v: s, l: s }));
  const fields = [
    { name: "product_name", label: "Name", required: true }, { name: "sku", label: "SKU", placeholder: "auto" },
    { name: "category", label: "Category", type: "select", options: catOpts }, { name: "segment", label: "Segment" },
    { name: "size", label: "Size", type: "select", options: sizes }, { name: "color", label: "Color" },
    { name: "price", label: "Price", type: "number", step: "0.01", required: true }, { name: "cogs", label: "Cost (COGS)", type: "number", step: "0.01", required: true },
    ...(edit && !edit.product_id ? [{ name: "initial_stock", label: "Initial stock", type: "number" }] : []),
  ];
  return (
    <>
      <h1>Products</h1>
      <Filters onApply={setF} fields={[{ name: "q", label: "Search name / SKU / ID" },
        { name: "category", label: "Category", type: "select", options: catOpts },
        { name: "active", label: "Status", type: "select", options: [{ v: 1, l: "Active" }, { v: 0, l: "Inactive" }] }]} />
      {mgr && <div className="row"><button className="primary" onClick={() => setEdit({})}>+ New product</button></div>}
      <Msg m={m} />
      {edit && <div className="panel"><h3>{edit.product_id ? `Edit product #${edit.product_id}` : "New product"}</h3>
        <Form key={edit.product_id || "new"} fields={fields} initial={edit} onSubmit={save} onCancel={() => setEdit(null)} /></div>}
      <Table rows={list.rows} cols={[
        { k: "product_id", h: "ID" }, { k: "sku", h: "SKU" }, { k: "product_name", h: "Name" }, { k: "category", h: "Category" },
        { k: "size", h: "Size" }, { k: "color", h: "Color" }, { k: "price", h: "Price", r: (r) => money(r.price) }, { k: "cogs", h: "Cost", r: (r) => money(r.cogs) },
        { k: "on_hand", h: "On hand" }, { k: "reserved", h: "Reserved" }, { k: "is_active", h: "Status", r: (r) => <Tag v={r.is_active ? "active" : "inactive"} /> },
        ...(mgr ? [{ k: "x", h: "", r: (r) => <span className="actions"><button onClick={() => setEdit(r)}>Edit</button>
          <button onClick={() => toggle(r)}>{r.is_active ? "Deactivate" : "Activate"}</button></span> }] : []),
      ]} />
      <Pager {...list} />
    </>
  );
}
