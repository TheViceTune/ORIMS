import { useState } from "react";
import { get, post } from "../api.js";
import { Table, Pager, Filters, Msg, useMsg, useList, useGet, Tag, money } from "../ui.jsx";

export default function Purchasing() {
  const [f, setF] = useState({});
  const list = useList("/purchase-orders", f);
  const [sups] = useGet("/suppliers?active=1");
  const [open, setOpen] = useState(false);
  const [sup, setSup] = useState("");
  const [lines, setLines] = useState([{ product_id: "", qty_ordered: 1, unit_cost: "" }]);
  const [sel, setSel] = useState(null);
  const [recv, setRecv] = useState({});
  const [m, ok, fail] = useMsg();

  const setLine = (i, k, v) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  // when a product id is typed, suggest the supplier's agreed unit cost
  const suggest = async (i, pid) => {
    setLine(i, "product_id", pid);
    if (!sup || !pid) return;
    try { const maps = await get(`/suppliers/${sup}/products`); const hit = maps.find((x) => String(x.product_id) === String(pid)); if (hit) setLines((ls) => ls.map((l, j) => (j === i ? { ...l, product_id: pid, unit_cost: hit.unit_cost, qty_ordered: Math.max(l.qty_ordered, hit.minimum_order_qty) } : l))); } catch { /* ignore */ }
  };
  const create = async (e) => {
    e.preventDefault();
    try {
      const r = await post("/purchase-orders", { supplier_id: Number(sup), items: lines.filter((l) => l.product_id).map((l) => ({ product_id: Number(l.product_id), qty_ordered: Number(l.qty_ordered), unit_cost: Number(l.unit_cost) })) });
      ok(`PO #${r.po_id} created (draft)`); setOpen(false); setLines([{ product_id: "", qty_ordered: 1, unit_cost: "" }]); list.reload(); load(r.po_id);
    } catch (x) { fail(x); }
  };
  const load = async (id) => { try { setSel(await get(`/purchase-orders/${id}`)); setRecv({}); } catch (x) { fail(x); } };
  const act = async (fn, msg) => { try { await fn(); ok(msg); list.reload(); load(sel.po_id); } catch (x) { fail(x); } };
  const receiveLines = () => {
    const ls = Object.entries(recv).filter(([, q]) => Number(q) > 0).map(([product_id, q]) => ({ product_id: Number(product_id), quantity: Number(q) }));
    if (!ls.length) return fail(new Error("Enter a received quantity for at least one line"));
    act(() => post(`/purchase-orders/${sel.po_id}/receive`, { lines: ls }), "Goods receipt recorded; stock updated");
  };

  return (
    <>
      <h1>Purchasing</h1>
      <Filters onApply={setF} fields={[{ name: "status", label: "Status", type: "select", options: ["draft", "ordered", "partially_received", "received", "cancelled"].map((s) => ({ v: s, l: s })) },
        { name: "supplier_id", label: "Supplier ID", type: "number" }]} />
      <div className="row"><button className="primary" onClick={() => setOpen(!open)}>+ New purchase order</button></div>
      <Msg m={m} />
      {open && (
        <form onSubmit={create} className="panel">
          <h3>New purchase order</h3>
          <label className="field"><span>Supplier (needs an active contract) *</span>
            <select required value={sup} onChange={(e) => setSup(e.target.value)}><option value="">Select…</option>
              {(sups || []).map((s) => <option key={s.supplier_id} value={s.supplier_id}>{s.supplier_id} – {s.supplier_name}</option>)}</select></label>
          {lines.map((l, i) => (
            <div className="row" key={i}>
              <input type="number" placeholder="Product ID" value={l.product_id} onChange={(e) => suggest(i, e.target.value)} />
              <input type="number" min="1" style={{ width: 90 }} placeholder="Qty" value={l.qty_ordered} onChange={(e) => setLine(i, "qty_ordered", e.target.value)} />
              <input type="number" step="0.01" placeholder="Unit cost" value={l.unit_cost} onChange={(e) => setLine(i, "unit_cost", e.target.value)} />
              {lines.length > 1 && <button type="button" onClick={() => setLines(lines.filter((_, j) => j !== i))}>Remove</button>}
            </div>))}
          <div className="row"><button type="button" onClick={() => setLines([...lines, { product_id: "", qty_ordered: 1, unit_cost: "" }])}>+ Add line</button><button className="primary">Create draft PO</button></div>
        </form>)}
      <Table rows={list.rows} onRow={(r) => load(r.po_id)} cols={[{ k: "po_id", h: "PO" }, { k: "supplier_name", h: "Supplier" }, { k: "status", h: "Status", r: (r) => <Tag v={r.status} /> },
        { k: "units_ordered", h: "Ordered" }, { k: "units_received", h: "Received" }, { k: "total_amount", h: "Amount", r: (r) => money(r.total_amount) }, { k: "created_at", h: "Created" }, { k: "received_at", h: "Received at" }]} />
      <Pager {...list} />
      {sel && (
        <div className="panel">
          <h3>PO #{sel.po_id} – {sel.supplier_name} <Tag v={sel.status} /></h3>
          <div className="row wrap">
            {sel.status === "draft" && <button onClick={() => act(() => post(`/purchase-orders/${sel.po_id}/place`), "PO placed")}>Place order</button>}
            {["draft", "ordered"].includes(sel.status) && <button onClick={() => window.confirm("Cancel this PO?") && act(() => post(`/purchase-orders/${sel.po_id}/cancel`), "PO cancelled")}>Cancel PO</button>}
            {sel.status === "ordered" && <button onClick={() => act(() => post(`/purchase-orders/${sel.po_id}/receive-all`), "Everything received (stored procedure)")}>Receive everything</button>}
            {["ordered", "partially_received"].includes(sel.status) && <button className="primary" onClick={receiveLines}>Record received quantities</button>}
          </div>
          <Table rows={sel.items} cols={[{ k: "product_id", h: "Product" }, { k: "product_name", h: "Name" }, { k: "qty_ordered", h: "Ordered" }, { k: "qty_received", h: "Received" },
            { k: "remaining", h: "Remaining" }, { k: "unit_cost", h: "Unit cost", r: (r) => money(r.unit_cost) },
            { k: "x", h: "Receive now", r: (r) => ["ordered", "partially_received"].includes(sel.status) && r.remaining > 0 && (
              <input type="number" min="0" max={r.remaining} style={{ width: 80 }} value={recv[r.product_id] || ""} onChange={(e) => setRecv({ ...recv, [r.product_id]: e.target.value })} />) }]} />
        </div>)}
    </>
  );
}
