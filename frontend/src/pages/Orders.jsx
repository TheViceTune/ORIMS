import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { get, post, patch } from "../api.js";
import { Table, Pager, Filters, Form, Msg, useMsg, useList, Tag, money } from "../ui.jsx";
import { hasRole } from "../perms.js";

const STATUSES = ["created", "paid", "shipped", "delivered", "cancelled", "returned"].map((s) => ({ v: s, l: s }));

export default function Orders() {
  const { user } = useOutletContext();
  const canSell = hasRole(user, "sales", "manager"), canShip = hasRole(user, "sales", "warehouse", "manager");
  const [f, setF] = useState({});
  const list = useList("/orders", f);
  const [open, setOpen] = useState(false);
  const [lines, setLines] = useState([{ product_id: "", quantity: 1, promo_id: "" }]);
  const [cust, setCust] = useState({ customer_id: "", payment_method: "card", order_source: "staff", device_type: "" });
  const [sel, setSel] = useState(null);
  const [m, ok, fail] = useMsg();
  const [panel, setPanel] = useState(null);   // "pay" | "ship" | "return"

  const setLine = (i, k, v) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  const load = async (id) => { try { setSel(await get(`/orders/${id}`)); setPanel(null); } catch (e) { fail(e); } };
  const create = async (e) => {
    e.preventDefault();
    try {
      const r = await post("/orders", { customer_id: Number(cust.customer_id), payment_method: cust.payment_method, order_source: cust.order_source || null, device_type: cust.device_type || null,
        items: lines.filter((l) => l.product_id).map((l) => ({ product_id: Number(l.product_id), quantity: Number(l.quantity), promo_id: l.promo_id.trim() || null })) });
      ok(`Order #${r.order_id} created, total ${money(r.total)} (prices and discounts calculated by the server). Stock reserved.`);
      setOpen(false); setLines([{ product_id: "", quantity: 1, promo_id: "" }]); list.reload(); load(r.order_id);
    } catch (x) { fail(x); }
  };
  const act = async (fn, msg) => { try { await fn(); ok(msg); list.reload(); load(sel.order_id); } catch (x) { fail(x); } };
  const setStatus = (status, extra = {}) => act(() => patch(`/orders/${sel.order_id}/status`, { status, ...extra }), `Order #${sel.order_id} → ${status}`);
  const next = sel?.allowed_next || [];

  return (
    <>
      <h1>Orders</h1>
      <Filters onApply={setF} fields={[{ name: "q", label: "Order ID" }, { name: "customer_id", label: "Customer ID", type: "number" },
        { name: "status", label: "Status", type: "select", options: STATUSES }, { name: "date_from", label: "From", type: "date" }, { name: "date_to", label: "To", type: "date" }]} />
      {canSell && <div className="row"><button className="primary" onClick={() => setOpen(!open)}>+ New order</button></div>}
      <Msg m={m} />
      {open && (
        <form onSubmit={create} className="panel">
          <h3>New order</h3>
          <div className="row wrap">
            <label className="field"><span>Customer ID *</span><input type="number" required value={cust.customer_id} onChange={(e) => setCust({ ...cust, customer_id: e.target.value })} /></label>
            <label className="field"><span>Payment method</span><input value={cust.payment_method} onChange={(e) => setCust({ ...cust, payment_method: e.target.value })} /></label>
            <label className="field"><span>Order source</span><input value={cust.order_source} onChange={(e) => setCust({ ...cust, order_source: e.target.value })} /></label>
            <label className="field"><span>Device</span><input value={cust.device_type} onChange={(e) => setCust({ ...cust, device_type: e.target.value })} /></label>
          </div>
          {lines.map((l, i) => (
            <div className="row" key={i}>
              <input type="number" placeholder="Product ID" value={l.product_id} onChange={(e) => setLine(i, "product_id", e.target.value)} />
              <input type="number" min="1" style={{ width: 80 }} value={l.quantity} onChange={(e) => setLine(i, "quantity", e.target.value)} />
              <input type="text" placeholder="Promo ID, e.g. PROMO-0001 (optional)" value={l.promo_id} onChange={(e) => setLine(i, "promo_id", e.target.value)} />
              {lines.length > 1 && <button type="button" onClick={() => setLines(lines.filter((_, j) => j !== i))}>Remove</button>}
            </div>))}
          <div className="row"><button type="button" onClick={() => setLines([...lines, { product_id: "", quantity: 1, promo_id: "" }])}>+ Add line</button>
            <button className="primary">Create order</button></div>
          <p className="muted small">Find product IDs on the Products page and active promo IDs on the Promotions page.</p>
        </form>)}
      <Table rows={list.rows} selected={sel && list.rows.find((r) => r.order_id === sel.order_id)} onRow={(r) => load(r.order_id)}
        cols={[{ k: "order_id", h: "Order" }, { k: "order_date", h: "Date" }, { k: "customer_id", h: "Customer" }, { k: "full_name", h: "Name" },
          { k: "order_status", h: "Status", r: (r) => <Tag v={r.order_status} /> }, { k: "payment_method", h: "Payment" }, { k: "total", h: "Total", r: (r) => money(r.total) }]} />
      <Pager {...list} />

      {sel && (
        <div className="panel">
          <h3>Order #{sel.order_id} <Tag v={sel.order_status} /></h3>
          <p className="muted">Customer #{sel.customer_id} {sel.full_name || ""} · {sel.order_date} · ZIP {sel.zip} · source {sel.order_source || "–"} · total <b>{money(sel.total)}</b></p>
          <div className="row wrap">
            {canSell && ["created", "paid"].includes(sel.order_status) && <button onClick={() => setPanel(panel === "pay" ? null : "pay")}>Record payment</button>}
            {canShip && next.includes("shipped") && <button onClick={() => setPanel(panel === "ship" ? null : "ship")}>Create shipment</button>}
            {canShip && next.includes("delivered") && <button onClick={() => setStatus("delivered")}>Mark delivered</button>}
            {canShip && next.includes("cancelled") && <button onClick={() => window.confirm("Cancel this order and release the reserved stock?") && setStatus("cancelled")}>Cancel order</button>}
            {hasRole(user, "warehouse", "sales", "manager") && sel.order_status === "delivered" && <button onClick={() => setPanel(panel === "return" ? null : "return")}>Register return</button>}
          </div>
          {panel === "pay" && <Form submit="Save payment" onCancel={() => setPanel(null)} initial={{ payment_method: sel.payment_method || "card", payment_value: sel.total, installments: 1 }}
            fields={[{ name: "payment_method", label: "Method", required: true }, { name: "payment_value", label: "Amount", type: "number", step: "0.01", required: true }, { name: "installments", label: "Installments", type: "number" }]}
            onSubmit={(v) => act(() => post(`/orders/${sel.order_id}/payments`, v), "Payment recorded; order is now paid")} />}
          {panel === "ship" && <Form submit="Ship order" onCancel={() => setPanel(null)} fields={[{ name: "carrier", label: "Carrier" }, { name: "tracking_number", label: "Tracking number" }, { name: "shipping_fee", label: "Shipping fee", type: "number", step: "0.01" }]}
            onSubmit={(v) => act(() => post(`/orders/${sel.order_id}/shipments`, v), "Shipment created; stock committed")} />}
          {panel === "return" && <Form submit="Register return" onCancel={() => setPanel(null)}
            fields={[{ name: "product_id", label: "Product", type: "select", required: true, options: sel.items.map((i) => ({ v: i.product_id, l: `${i.product_id} – ${i.product_name} (x${i.quantity})` })) },
              { name: "quantity", label: "Quantity", type: "number", required: true }, { name: "reason", label: "Reason", required: true }, { name: "refund_amount", label: "Refund (blank = line price)", type: "number", step: "0.01" }]}
            onSubmit={(v) => act(() => post(`/orders/${sel.order_id}/returns`, { ...v, product_id: Number(v.product_id) }), "Return registered; inspect it on the Returns page")} />}
          <h4>Items</h4>
          <Table rows={sel.items} cols={[{ k: "product_id", h: "Product" }, { k: "sku", h: "SKU" }, { k: "product_name", h: "Name" }, { k: "quantity", h: "Qty" },
            { k: "unit_price", h: "Unit price", r: (r) => money(r.unit_price) }, { k: "discount_amount", h: "Discount", r: (r) => money(r.discount_amount) }, { k: "promo_id", h: "Promo" }]} />
          <div className="cols">
            <div><h4>Payment</h4>{sel.payment ? <p>{sel.payment.payment_method} · {money(sel.payment.payment_value)} · <Tag v={sel.payment.payment_status} /> {sel.payment.paid_at || ""}</p> : <p className="muted">None</p>}</div>
            <div><h4>Shipment</h4>{sel.shipment ? <p>{sel.shipment.carrier || "–"} · {sel.shipment.tracking_number || "–"} · shipped {sel.shipment.ship_date} · delivered {sel.shipment.delivery_date || "–"} · fee {money(sel.shipment.shipping_fee)}</p> : <p className="muted">None</p>}</div>
          </div>
          <h4>Returns</h4>
          <Table rows={sel.returns} cols={[{ k: "return_id", h: "ID" }, { k: "product_id", h: "Product" }, { k: "return_quantity", h: "Qty" }, { k: "return_reason", h: "Reason" }, { k: "refund_amount", h: "Refund" }, { k: "return_status", h: "Status" }, { k: "disposition", h: "Disposition" }]} empty="No returns" />
          <h4>Timeline</h4>
          <Table rows={sel.history} cols={[{ k: "status", h: "Status", r: (r) => <Tag v={r.status} /> }, { k: "changed_at", h: "When" }, { k: "changed_by", h: "By user" }]} empty="No history recorded (historical order)" />
        </div>)}
    </>
  );
}
