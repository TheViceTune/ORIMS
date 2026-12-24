import { useEffect, useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { get, post, patch } from "../api.js";
import { Table, Pager, Form, Msg, useMsg, useList, Tag, money } from "../ui.jsx";
import { hasRole } from "../perms.js";

const STATUSES = ["created", "paid", "shipped", "delivered", "cancelled", "returned"];
const oid = (id) => "ORD-" + String(id).padStart(4, "0");
const emptyLine = { product_id: "", quantity: 1, promo_id: "" };

import "../theme.css";

const CSS = `
.m-back { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: grid; place-items: center; z-index: 100; }
.m-box { background: #fff; border-radius: 12px; width: min(760px, 94vw); max-height: 90vh; overflow: auto; }
.m-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 24px; border-bottom: 1px solid #e5e7eb; }
.m-head h2 { margin: 0; }
.m-head button { border: none; background: none; font-size: 24px; color: #64748b; }
.m-body { padding: 20px 24px 24px; }
.p-table { overflow: visible; }
.p-table td button.link, button.link { border: none; background: none; padding: 0; color: #1d4ed8; font-size: 14px; font-weight: 600; cursor: pointer; text-align: left; }
.menu-back { position: fixed; inset: 0; z-index: 20; }
.p-table td .menu { position: absolute; right: 0; top: 100%; z-index: 30; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.12); padding: 4px; width: 160px; }
.p-table td .menu button { display: block; width: 100%; text-align: left; font-size: 14px; padding: 8px 12px; }
.p-table td .menu button.red { color: #dc2626; }
.o-box { border: 1px solid #e5e7eb; border-radius: 10px; padding: 12px 16px; margin-bottom: 12px; }
.del { text-align: center; }
.del .btns { display: flex; justify-content: center; gap: 24px; margin-top: 20px; }
.del .btns button { padding: 12px 22px; font-weight: 600; }
.del .btns button.yes { background: #dc2626; border-color: #dc2626; color: #fff; }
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

export default function Orders() {
  const { user } = useOutletContext();
  const canSell = hasRole(user, "sales", "manager"), canShip = hasRole(user, "sales", "warehouse", "manager");
  const [f, setF] = useState({});
  const list = useList("/orders", f);
  const rows = list.rows ?? [];
  const [open, setOpen] = useState(false);
  const [lines, setLines] = useState([emptyLine]);
  const [cust, setCust] = useState({ customer_id: "", payment_method: "card", order_source: "staff", device_type: "" });
  const [sel, setSel] = useState(null);
  const [info, setInfo] = useState(null);
  const [del, setDel] = useState(null);
  const [menu, setMenu] = useState(null);
  const [panel, setPanel] = useState(null); // "pay" | "ship" | "return"
  const [m, ok, fail] = useMsg();
  const canDelete = del && ["created", "paid"].includes(del.order_status);

  const [query, setQuery] = useSearchParams();
  useEffect(() => {
    const id = query.get("view");
    if (id) { load(id); setQuery({}, { replace: true }); }
  }, []);

  const filter = (k, v) => {
    const n = { ...f, [k]: v };
    if (!v) delete n[k];
    setF(n);
  };
  const setLine = (i, k, v) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  const load = async (id) => { setMenu(null); try { setSel(await get(`/orders/${id}`)); setPanel(null); } catch (e) { alert(e.message); } };

  const remove = async () => {
    try {
      await patch(`/orders/${del.order_id}/status`, { status: "cancelled" });
      setDel(null);
      list.reload();
    } catch (e) { alert(e.message); }
  };
  const showCustomer = async (id) => {
    setMenu(null);
    try {
      const c = await get(`/customers/${id}`);
      setInfo({ title: c.full_name || `Customer #${id}`, data: [["ID", c.customer_id], ["Email", c.email], ["Phone", c.phone], ["ZIP", c.zip], ["Total orders", c.total_orders]] });
    } catch (e) { alert(e.message); }
  };
  const showProduct = async (id) => {
    try {
      const p = await get(`/products/${id}`);
      setInfo({ title: p.product_name, data: [["ID", p.product_id], ["SKU", p.sku], ["Category", p.category], ["Size / Color", [p.size, p.color].filter(Boolean).join(" / ")], ["Price", money(p.price)], ["On hand", p.on_hand], ["Reserved", p.reserved]] });
    } catch (e) { alert(e.message); }
  };

  const create = async (e) => {
    e.preventDefault();
    try {
      const r = await post("/orders", { customer_id: Number(cust.customer_id), payment_method: cust.payment_method, order_source: cust.order_source || null, device_type: cust.device_type || null,
        items: lines.filter((l) => l.product_id).map((l) => ({ product_id: Number(l.product_id), quantity: Number(l.quantity), promo_id: l.promo_id.trim() || null })) });
      ok(`Order #${r.order_id} created, total ${money(r.total)}`);
      setOpen(false); setLines([emptyLine]); list.reload(); load(r.order_id);
    } catch (x) { fail(x); }
  };
  const act = async (fn, msg) => { try { await fn(); ok(msg); list.reload(); load(sel.order_id); } catch (x) { fail(x); } };
  const setStatus = (status) => act(() => patch(`/orders/${sel.order_id}/status`, { status }), `Order #${sel.order_id} → ${status}`);
  const next = sel?.allowed_next || [];

  const exportCsv = () => {
    const keys = ["order_id", "order_date", "customer_id", "full_name", "order_status", "payment_method", "total"];
    const csv = [keys, ...rows.map((r) => keys.map((k) => r[k]))]
      .map((line) => line.map((v) => `"${String(v ?? "").replaceAll('"', '""')}"`).join(","))
      .join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "orders.csv";
    a.click();
  };

  return (
    <>
      <style>{CSS}</style>
      <div className="hero blue">
        <div>
          <h1>Orders</h1>
          <span>Manage your orders and their details.</span>
        </div>
        <div>
          <button onClick={exportCsv}>Export</button>
          {canSell && <button className="add" onClick={() => setOpen(true)}>+ Add Order</button>}
        </div>
      </div>

      {menu && <div className="menu-back" onClick={() => setMenu(null)} />}

      <div className="p-panel">
        <div className="row wrap">
          <input placeholder="Search order ID..." style={{ width: 260 }} onChange={(e) => filter("q", e.target.value)} />
          <select onChange={(e) => filter("status", e.target.value)}>
            <option value="">All status</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <label className="muted">From <input type="date" onChange={(e) => filter("date_from", e.target.value)} /></label>
          <label className="muted">To <input type="date" onChange={(e) => filter("date_to", e.target.value)} /></label>
        </div>
        <table className="p-table">
          <thead>
            <tr><th>Order</th><th>Date</th><th>Customer</th><th>Status</th><th>Payment</th><th>Total</th><th></th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.order_id}>
                <td>{oid(r.order_id)}</td>
                <td>{r.order_date}</td>
                <td><button className="link" onClick={() => showCustomer(r.customer_id)}>{r.full_name || `Customer #${r.customer_id}`}</button></td>
                <td><Tag v={r.order_status} /></td>
                <td>{r.payment_method}</td>
                <td>{money(r.total)}</td>
                <td style={{ position: "relative" }}>
                  <button onClick={() => setMenu(r.order_id)}>⋯</button>
                  {menu === r.order_id && (
                    <div className="menu">
                      <button onClick={() => load(r.order_id)}>View order</button>
                      <button onClick={() => showCustomer(r.customer_id)}>View customer</button>
                      {canShip && <button className="red" onClick={() => { setDel(r); setMenu(null); }}>Delete order</button>}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Pager {...list} />
      </div>

      {del && (
        <Modal title={`Delete ${oid(del.order_id)}`} onClose={() => setDel(null)}>
          <div className="del">
            <p>{canDelete ? "Are you sure? The order will be cancelled and reserved stock released." : `An order that is "${del.order_status}" cannot be deleted.`}</p>
            <div className="btns">
              {canDelete && <button className="yes" onClick={remove}>Yes, I'm sure</button>}
              <button onClick={() => setDel(null)}>{canDelete ? "No, cancel" : "Close"}</button>
            </div>
          </div>
        </Modal>
      )}

      {open && (
        <Modal title="New order" onClose={() => setOpen(false)}>
          <Msg m={m} />
          <form onSubmit={create}>
            <div className="row wrap">
              <label className="field">Customer ID *<input type="number" required value={cust.customer_id} onChange={(e) => setCust({ ...cust, customer_id: e.target.value })} /></label>
              <label className="field">Payment method<input value={cust.payment_method} onChange={(e) => setCust({ ...cust, payment_method: e.target.value })} /></label>
              <label className="field">Order source<input value={cust.order_source} onChange={(e) => setCust({ ...cust, order_source: e.target.value })} /></label>
              <label className="field">Device<input value={cust.device_type} onChange={(e) => setCust({ ...cust, device_type: e.target.value })} /></label>
            </div>
            {lines.map((l, i) => (
              <div className="row" key={i}>
                <input type="number" placeholder="Product ID" value={l.product_id} onChange={(e) => setLine(i, "product_id", e.target.value)} />
                <input type="number" min="1" style={{ width: 80 }} value={l.quantity} onChange={(e) => setLine(i, "quantity", e.target.value)} />
                <input type="text" placeholder="Promo ID, e.g. PROMO-0001 (optional)" value={l.promo_id} onChange={(e) => setLine(i, "promo_id", e.target.value)} />
                {lines.length > 1 && <button type="button" onClick={() => setLines(lines.filter((_, j) => j !== i))}>Remove</button>}
              </div>
            ))}
            <div className="row">
              <button type="button" onClick={() => setLines([...lines, emptyLine])}>+ Add line</button>
              <button className="primary">Create order</button>
            </div>
          </form>
        </Modal>
      )}

      {sel && (
        <Modal title={`${oid(sel.order_id)} · ${sel.order_status}`} onClose={() => setSel(null)}>
          <Msg m={m} />
          <div className="o-box">
            <button className="link" onClick={() => showCustomer(sel.customer_id)}>{sel.full_name || `Customer #${sel.customer_id}`}</button>
            <div className="muted">{sel.order_date} · ZIP {sel.zip} · source {sel.order_source || "–"} · total <b>{money(sel.total)}</b></div>
          </div>
          <div className="row wrap">
            {canSell && ["created", "paid"].includes(sel.order_status) && <button onClick={() => setPanel("pay")}>Record payment</button>}
            {canShip && next.includes("shipped") && <button onClick={() => setPanel("ship")}>Create shipment</button>}
            {canShip && next.includes("delivered") && <button onClick={() => setStatus("delivered")}>Mark delivered</button>}
            {canShip && sel.order_status === "delivered" && <button onClick={() => setPanel("return")}>Register return</button>}
          </div>
          {panel === "pay" && <Form submit="Save payment" onCancel={() => setPanel(null)} initial={{ payment_method: sel.payment_method || "card", payment_value: sel.total, installments: 1 }}
            fields={[{ name: "payment_method", label: "Method", required: true }, { name: "payment_value", label: "Amount", type: "number", step: "0.01", required: true }, { name: "installments", label: "Installments", type: "number" }]}
            onSubmit={(v) => act(() => post(`/orders/${sel.order_id}/payments`, v), "Payment recorded")} />}
          {panel === "ship" && <Form submit="Ship order" onCancel={() => setPanel(null)}
            fields={[{ name: "carrier", label: "Carrier" }, { name: "tracking_number", label: "Tracking number" }, { name: "shipping_fee", label: "Shipping fee", type: "number", step: "0.01" }]}
            onSubmit={(v) => act(() => post(`/orders/${sel.order_id}/shipments`, v), "Shipment created")} />}
          {panel === "return" && <Form submit="Register return" onCancel={() => setPanel(null)}
            fields={[{ name: "product_id", label: "Product", type: "select", required: true, options: sel.items.map((i) => ({ v: i.product_id, l: `${i.product_id} – ${i.product_name} (x${i.quantity})` })) },
              { name: "quantity", label: "Quantity", type: "number", required: true }, { name: "reason", label: "Reason", required: true }, { name: "refund_amount", label: "Refund (blank = line price)", type: "number", step: "0.01" }]}
            onSubmit={(v) => act(() => post(`/orders/${sel.order_id}/returns`, { ...v, product_id: Number(v.product_id) }), "Return registered")} />}

          <h4>Products</h4>
          <Table rows={sel.items} cols={[{ k: "product_name", h: "Product", r: (r) => <button className="link" onClick={() => showProduct(r.product_id)}>{r.product_name}</button> },
            { k: "sku", h: "SKU" }, { k: "quantity", h: "Qty" }, { k: "unit_price", h: "Unit price", r: (r) => money(r.unit_price) },
            { k: "discount_amount", h: "Discount", r: (r) => money(r.discount_amount) }, { k: "promo_id", h: "Promo" }]} />
          <h4>Payment</h4>
          <p>{sel.payment ? `${sel.payment.payment_method} · ${money(sel.payment.payment_value)} · ${sel.payment.payment_status}` : "None"}</p>
          <h4>Shipment</h4>
          <p>{sel.shipment ? `${sel.shipment.carrier || "–"} · ${sel.shipment.tracking_number || "–"} · shipped ${sel.shipment.ship_date} · delivered ${sel.shipment.delivery_date || "–"}` : "None"}</p>
          <h4>Returns</h4>
          <Table rows={sel.returns} empty="No returns" cols={[{ k: "return_id", h: "ID" }, { k: "product_id", h: "Product" }, { k: "return_quantity", h: "Qty" },
            { k: "return_reason", h: "Reason" }, { k: "refund_amount", h: "Refund" }, { k: "return_status", h: "Status" }]} />
          <h4>Timeline</h4>
          <Table rows={sel.history} empty="No history recorded" cols={[{ k: "status", h: "Status", r: (r) => <Tag v={r.status} /> }, { k: "changed_at", h: "When" }, { k: "changed_by", h: "By user" }]} />
        </Modal>
      )}

      {info && (
        <Modal title={info.title} onClose={() => setInfo(null)}>
          {info.data.map(([k, v]) => <p key={k}><b>{k}:</b> {v ?? "–"}</p>)}
        </Modal>
      )}
    </>
  );
}