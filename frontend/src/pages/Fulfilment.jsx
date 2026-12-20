import { useState } from "react";
import { post } from "../api.js";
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

export function Returns() {
  const [f, setF] = useState({});
  const list = useList("/returns", f);
  const [m, ok, fail] = useMsg();
  const [reg, setReg] = useState(false);
  const inspect = async (r, disposition) => {
    const label = { restock: "RESTOCK (adds stock back)", damaged: "mark DAMAGED (no stock added)", discard: "DISCARD (no stock added)" }[disposition];
    if (!window.confirm(`Return #${r.return_id}: ${label} and refund ${money(r.refund_amount)}?`)) return;
    try { await post(`/returns/${r.return_id}/inspect`, { disposition }); ok(`Return #${r.return_id} inspected: ${disposition}`); list.reload(); } catch (e) { fail(e); }
  };
  const reject = async (r) => { try { await post(`/returns/${r.return_id}/reject`); ok(`Return #${r.return_id} rejected`); list.reload(); } catch (e) { fail(e); } };
  const register = async (v) => { try { await post(`/orders/${v.order_id}/returns`, { product_id: v.product_id, quantity: v.quantity, reason: v.reason, refund_amount: v.refund_amount }); ok("Return registered"); setReg(false); list.reload(); } catch (e) { fail(e); } };
  return (
    <>
      <h1>Returns</h1>
      <Filters onApply={setF} fields={[{ name: "order_id", label: "Order ID", type: "number" },
        { name: "status", label: "Status", type: "select", options: ["requested", "refunded", "rejected"].map((s) => ({ v: s, l: s })) }]} />
      <div className="row"><button className="primary" onClick={() => setReg(!reg)}>+ Register return</button></div>
      {reg && <div className="panel"><h3>Register return (order must be delivered)</h3>
        <Form inline submit="Register" onSubmit={register} onCancel={() => setReg(false)} fields={[{ name: "order_id", label: "Order ID", type: "number", required: true },
          { name: "product_id", label: "Product ID", type: "number", required: true }, { name: "quantity", label: "Quantity", type: "number", required: true },
          { name: "reason", label: "Reason", required: true }, { name: "refund_amount", label: "Refund (optional)", type: "number", step: "0.01" }]} /></div>}
      <Msg m={m} />
      <Table rows={list.rows} cols={[{ k: "return_id", h: "ID" }, { k: "order_id", h: "Order" }, { k: "product_id", h: "Product" }, { k: "product_name", h: "Name" },
        { k: "return_quantity", h: "Qty" }, { k: "return_reason", h: "Reason" }, { k: "refund_amount", h: "Refund", r: (r) => money(r.refund_amount) }, { k: "return_date", h: "Date" },
        { k: "return_status", h: "Status", r: (r) => <Tag v={r.return_status} /> }, { k: "disposition", h: "Disposition" },
        { k: "x", h: "Inspect", r: (r) => r.return_status === "requested" && (
          <span className="actions"><button onClick={() => inspect(r, "restock")}>Restock</button><button onClick={() => inspect(r, "damaged")}>Damaged</button>
            <button onClick={() => inspect(r, "discard")}>Discard</button><button onClick={() => reject(r)}>Reject</button></span>) }]} />
      <Pager {...list} />
    </>
  );
}
