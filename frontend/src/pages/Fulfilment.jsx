import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { hasRole } from "../perms.js";
import { get, post } from "../api.js";
import { Table, Pager, Filters, Form, Msg, useMsg, useList, Tag, money } from "../ui.jsx";

export function Payments() {
  const [f, setF] = useState({});
  const list = useList("/payments", f);
  const [m, ok, fail] = useMsg();
  const pay = async (v) => {
    try { await post(`/orders/${v.order_id}/payments`, { payment_method: v.payment_method, payment_value: v.payment_value, installments: v.installments || 1 }); ok(`Payment recorded for order #${v.order_id}`); list.reload(); }
    catch (e) { fail(e); }
  };
  return (
    <>
      <h1>Payments</h1>
      <Filters onApply={setF} fields={[{ name: "order_id", label: "Order ID", type: "number" }, { name: "method", label: "Method" },
        { name: "status", label: "Status", type: "select", options: ["pending", "paid", "refunded", "partially_refunded", "cancelled"].map((s) => ({ v: s, l: s })) }]} />
      <div className="panel"><h3>Record payment</h3>
        <Form inline submit="Record" onSubmit={pay} fields={[{ name: "order_id", label: "Order ID", type: "number", required: true }, { name: "payment_method", label: "Method", required: true },
          { name: "payment_value", label: "Amount", type: "number", step: "0.01", required: true }, { name: "installments", label: "Installments", type: "number" }]} /></div>
      <Msg m={m} />
      <Table rows={list.rows} cols={[{ k: "order_id", h: "Order" }, { k: "payment_method", h: "Method" }, { k: "payment_value", h: "Amount", r: (r) => money(r.payment_value) },
        { k: "installments", h: "Installments" }, { k: "payment_status", h: "Status", r: (r) => <Tag v={r.payment_status} /> }, { k: "paid_at", h: "Paid at" }, { k: "order_status", h: "Order status" }]} />
      <Pager {...list} />
    </>
  );
}

export function Shipments() {
  const [f, setF] = useState({});
  const list = useList("/shipments", f);
  const [m, ok, fail] = useMsg();
  const ship = async (v) => { try { await post(`/orders/${v.order_id}/shipments`, v); ok(`Order #${v.order_id} shipped`); list.reload(); } catch (e) { fail(e); } };
  const deliver = async (id) => { try { await post(`/shipments/${id}/deliver`); ok(`Order #${id} delivered`); list.reload(); } catch (e) { fail(e); } };
  return (
    <>
      <h1>Shipments</h1>
      <Filters onApply={setF} fields={[{ name: "order_id", label: "Order ID", type: "number" }, { name: "status", label: "Status", type: "select", options: [{ v: "shipped", l: "shipped" }, { v: "delivered", l: "delivered" }] }]} />
      <div className="panel"><h3>Create shipment (order must be paid)</h3>
        <Form inline submit="Ship" onSubmit={ship} fields={[{ name: "order_id", label: "Order ID", type: "number", required: true }, { name: "carrier", label: "Carrier" },
          { name: "tracking_number", label: "Tracking number" }, { name: "shipping_fee", label: "Fee", type: "number", step: "0.01" }]} /></div>
      <Msg m={m} />
      <Table rows={list.rows} cols={[{ k: "order_id", h: "Order" }, { k: "carrier", h: "Carrier" }, { k: "tracking_number", h: "Tracking" }, { k: "ship_date", h: "Shipped" },
        { k: "delivery_date", h: "Delivered" }, { k: "shipping_fee", h: "Fee" }, { k: "shipment_status", h: "Status", r: (r) => <Tag v={r.shipment_status || r.order_status} /> },
        { k: "x", h: "", r: (r) => r.order_status === "shipped" && <button onClick={() => deliver(r.order_id)}>Mark delivered</button> }]} />
      <Pager {...list} />
    </>
  );
}

import "../theme.css";

const CSS = `
.m-back { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: grid; place-items: center; z-index: 100; }
.m-box { background: #fff; border-radius: 12px; width: min(640px, 92vw); max-height: 90vh; overflow: auto; }
.m-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 24px; border-bottom: 1px solid #e5e7eb; }
.m-head h2 { margin: 0; }
.m-head button { border: none; background: none; font-size: 24px; color: #64748b; }
.m-body { padding: 20px 24px 24px; }
.p-table { overflow: visible; }
.p-table td button.link { border: none; background: none; padding: 0; color: #1d4ed8; font-size: 14px; font-weight: 600; text-align: left; }
.menu-back { position: fixed; inset: 0; z-index: 20; }
.p-table td .menu { position: absolute; right: 0; top: 100%; z-index: 30; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.12); padding: 4px; width: 160px; }
.p-table td .menu button { display: block; width: 100%; text-align: left; font-size: 14px; padding: 8px 12px; }
.p-table td .menu button:hover { background: #f1f5f9; }
`;

export function Returns() {
  const { user } = useOutletContext();
  const canInspect = hasRole(user, "warehouse", "manager");
  const [f, setF] = useState({});
  const list = useList("/returns", f);
  const [m, ok, fail] = useMsg();
  const [reg, setReg] = useState(false);
  const [menu, setMenu] = useState(null);
  const [info, setInfo] = useState(null);
  const rows = list.rows ?? [];
  const rid = (id) => String(id).startsWith("RET") ? id : "RET-" + String(id).padStart(6, "0");

  const filter = (k, v) => {
    const n = { ...f, [k]: v };
    if (!v) delete n[k];
    setF(n);
  };
  const inspect = async (r, disposition) => {
    setMenu(null);
    const label = { restock: "RESTOCK (adds stock back)", damaged: "mark DAMAGED (no stock added)", discard: "DISCARD (no stock added)" }[disposition];
    if (!window.confirm(`Return ${r.return_id}: ${label} and refund ${money(r.refund_amount)}?`)) return;
    try { await post(`/returns/${r.return_id}/inspect`, { disposition }); ok(`Return ${r.return_id} inspected: ${disposition}`); list.reload(); } catch (e) { fail(e); }
  };
  const reject = async (r) => {
    setMenu(null);
    if (!window.confirm(`Reject return ${r.return_id}?`)) return;
    try { await post(`/returns/${r.return_id}/reject`); ok(`Return ${r.return_id} rejected`); list.reload(); } catch (e) { fail(e); }
  };
  const register = async (v) => {
    try { await post(`/orders/${v.order_id}/returns`, { product_id: v.product_id, quantity: v.quantity, reason: v.reason, refund_amount: v.refund_amount }); ok("Return registered"); setReg(false); list.reload(); }
    catch (e) { fail(e); }
  };
  const showOrder = async (id) => {
    setMenu(null);
    try {
      const o = await get(`/orders/${id}`);
      setInfo({ title: `Order #${id}`, data: [["Customer", o.full_name || `#${o.customer_id}`], ["Date", o.order_date], ["Status", o.order_status], ["Total", money(o.total)]] });
    } catch (e) { fail(e); }
  };
  const showProduct = async (id) => {
    try {
      const p = await get(`/products/${id}`);
      setInfo({ title: p.product_name, data: [["SKU", p.sku], ["Category", p.category], ["Price", money(p.price)], ["On hand", p.on_hand]] });
    } catch (e) { fail(e); }
  };
  const exportCsv = () => {
    const keys = ["return_id", "order_id", "product_id", "product_name", "return_quantity", "return_reason", "refund_amount", "return_date", "return_status", "disposition"];
    const csv = [keys, ...rows.map((r) => keys.map((k) => r[k]))]
      .map((line) => line.map((v) => `"${String(v ?? "").replaceAll('"', '""')}"`).join(","))
      .join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "returns.csv";
    a.click();
  };

  return (
    <>
      <style>{CSS}</style>
      <div className="hero blue">
        <div>
          <h1>Returns</h1>
          <span>Manage returns and inspections.</span>
        </div>
        <div>
          <button onClick={exportCsv}>Export</button>
          <button className="add" onClick={() => setReg(true)}>+ Register Return</button>
        </div>
      </div>

      {menu && <div className="menu-back" onClick={() => setMenu(null)} />}

      <div className="p-panel">
        <div className="row wrap">
          <input type="number" placeholder="Search order ID..." style={{ width: 280 }} onChange={(e) => filter("order_id", e.target.value)} />
          <select onChange={(e) => filter("status", e.target.value)}>
            <option value="">All status</option>
            {["requested", "refunded", "rejected"].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
        {!reg && <Msg m={m} />}
        <table className="p-table">
          <thead>
            <tr><th>ID</th><th>Order</th><th>Product</th><th>Qty</th><th>Reason</th><th>Refund</th><th>Date</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.return_id}>
                <td>{rid(r.return_id)}</td>
                <td><button className="link" onClick={() => showOrder(r.order_id)}>#{r.order_id}</button></td>
                <td><button className="link" onClick={() => showProduct(r.product_id)}>{r.product_name}</button></td>
                <td>{r.return_quantity}</td>
                <td>{r.return_reason}</td>
                <td>{money(r.refund_amount)}</td>
                <td>{r.return_date}</td>
                <td><Tag v={r.return_status} /><div className="muted">{r.disposition}</div></td>
                <td style={{ position: "relative" }}>
                  <button onClick={() => setMenu(r.return_id)}>⋯</button>
                  {menu === r.return_id && (
                    <div className="menu">
                      <button onClick={() => showOrder(r.order_id)}>View order</button>
                      {canInspect && r.return_status === "requested" && (<>
                        <button onClick={() => inspect(r, "restock")}>Restock</button>
                        <button onClick={() => inspect(r, "damaged")}>Damaged</button>
                        <button onClick={() => inspect(r, "discard")}>Discard</button>
                        <button onClick={() => reject(r)}>Reject</button>
                      </>)}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Pager {...list} />
      </div>

      {reg && (
        <div className="m-back" onClick={() => setReg(false)}>
          <div className="m-box" onClick={(e) => e.stopPropagation()}>
            <div className="m-head"><h2>Register return</h2><button type="button" onClick={() => setReg(false)}>×</button></div>
            <div className="m-body">
              <p className="muted">The order must be delivered.</p>
              <Msg m={m} />
              <Form submit="Register" onSubmit={register} onCancel={() => setReg(false)} fields={[{ name: "order_id", label: "Order ID", type: "number", required: true },
                { name: "product_id", label: "Product ID", type: "number", required: true }, { name: "quantity", label: "Quantity", type: "number", required: true },
                { name: "reason", label: "Reason", required: true }, { name: "refund_amount", label: "Refund (optional)", type: "number", step: "0.01" }]} />
            </div>
          </div>
        </div>
      )}

      {info && (
        <div className="m-back" onClick={() => setInfo(null)}>
          <div className="m-box" onClick={(e) => e.stopPropagation()}>
            <div className="m-head"><h2>{info.title}</h2><button type="button" onClick={() => setInfo(null)}>×</button></div>
            <div className="m-body">{info.data.map(([k, v]) => <p key={k}><b>{k}:</b> {v ?? "–"}</p>)}</div>
          </div>
        </div>
      )}
    </>
  );
}