import { useState } from "react";
import { post, patch, get } from "../api.js";
import { Table, Pager, Filters, Form, Msg, useMsg, useList, useGet, Tabs, Tag, money } from "../ui.jsx";

export default function Inventory() {
  const [tab, setTab] = useState("stock");
  const [m, ok, fail] = useMsg();
  return (
    <>
      <h1>Inventory</h1>
      <Tabs value={tab} onChange={setTab} tabs={[["stock", "Stock by SKU"], ["mov", "Movement history"], ["snap", "Monthly snapshots"]]} />
      <Msg m={m} />
      {tab === "stock" && <Stock ok={ok} fail={fail} />}
      {tab === "mov" && <Movements />}
      {tab === "snap" && <Snapshots />}
    </>
  );
}

function Stock({ ok, fail }) {
  const [f, setF] = useState({});
  const list = useList("/inventory", f);
  const [cats] = useGet("/categories");
  const [panel, setPanel] = useState(null);       // { type: 'adjust' | 'reorder', row }
  const [moves, setMoves] = useState(null);
  const done = (msg) => { ok(msg); setPanel(null); list.reload(); };
  return (
    <>
      <Filters onApply={setF} fields={[{ name: "q", label: "Search name / SKU / ID" }, { name: "category", label: "Category", type: "select", options: (cats || []).map((c) => ({ v: c.name, l: c.name })) },
        { name: "status", label: "Stock status", type: "select", options: [{ v: "out", l: "Out of stock" }, { v: "reorder", l: "At/below reorder point" }, { v: "ok", l: "OK" }] }]} />
      {panel && (
        <div className="panel"><h3>{panel.type === "adjust" ? "Adjust stock" : "Reorder settings"}: #{panel.row.product_id} {panel.row.product_name}</h3>
          {panel.type === "adjust" ? (
            <Form inline submit="Apply adjustment" onCancel={() => setPanel(null)} fields={[{ name: "qty_change", label: "Quantity change (+/−)", type: "number", required: true }, { name: "reason", label: "Reason", required: true }]}
              onSubmit={(v) => post("/inventory/adjustments", { product_id: panel.row.product_id, ...v }).then(() => done("Stock adjusted")).catch(fail)} />
          ) : (
            <Form inline submit="Save" onCancel={() => setPanel(null)} initial={panel.row} fields={[{ name: "reorder_point", label: "Reorder point", type: "number", required: true }, { name: "reorder_qty", label: "Reorder quantity", type: "number", required: true }]}
              onSubmit={(v) => patch(`/inventory/${panel.row.product_id}/reorder`, v).then(() => done("Reorder settings saved")).catch(fail)} />)}
        </div>)}
      <Table rows={list.rows} cols={[{ k: "product_id", h: "ID" }, { k: "sku", h: "SKU" }, { k: "product_name", h: "Product" }, { k: "category", h: "Category" }, { k: "size", h: "Size" },
        { k: "on_hand", h: "On hand" }, { k: "reserved", h: "Reserved" }, { k: "available", h: "Available" }, { k: "reorder_point", h: "Reorder at" }, { k: "reorder_qty", h: "Reorder qty" },
        { k: "stock_status", h: "Status", r: (r) => <Tag v={r.stock_status} /> },
        { k: "x", h: "", r: (r) => <span className="actions"><button onClick={() => setPanel({ type: "adjust", row: r })}>Adjust</button><button onClick={() => setPanel({ type: "reorder", row: r })}>Reorder</button>
          <button onClick={async () => setMoves(await get(`/inventory/movements?product_id=${r.product_id}&limit=15`).catch((e) => { fail(e); return null; }))}>History</button></span> }]} />
      <Pager {...list} />
      {moves && <div className="panel"><h3>Latest movements</h3><MovTable rows={moves.rows} /><button onClick={() => setMoves(null)}>Close</button></div>}
    </>
  );
}
const MovTable = ({ rows }) => <Table rows={rows} cols={[{ k: "movement_id", h: "#" }, { k: "created_at", h: "When" }, { k: "product_id", h: "Product" }, { k: "product_name", h: "Name" },
  { k: "movement_type", h: "Type", r: (r) => <Tag v={r.movement_type} /> }, { k: "qty_change", h: "Change" }, { k: "ref_type", h: "Ref" }, { k: "ref_id", h: "Ref ID" }, { k: "created_by", h: "User" }]} />;

function Movements() {
  const [f, setF] = useState({});
  const list = useList("/inventory/movements", f);
  return (<>
    <Filters onApply={setF} fields={[{ name: "product_id", label: "Product ID", type: "number" },
      { name: "movement_type", label: "Type", type: "select", options: ["receipt", "reserve", "release", "sale", "return", "adjustment"].map((s) => ({ v: s, l: s })) }]} />
    <MovTable rows={list.rows} /><Pager {...list} />
  </>);
}

function Snapshots() {
  const [rows] = useGet("/reports/monthly-inventory?months=24");
  return (<>
    <p className="muted">Month-end analytical position from the InventorySnapshot dataset (inventory.csv).</p>
    <Table rows={rows || []} empty="No snapshot data loaded (inventory.csv)" cols={[{ k: "snapshot_date", h: "Month end" }, { k: "skus", h: "SKUs" }, { k: "stock_on_hand", h: "Stock on hand", r: (r) => money(r.stock_on_hand) },
      { k: "units_received", h: "Received", r: (r) => money(r.units_received) }, { k: "units_sold", h: "Sold", r: (r) => money(r.units_sold) }, { k: "stockout_skus", h: "Stock-outs" },
      { k: "overstock_skus", h: "Overstock" }, { k: "reorder_skus", h: "Reorder flags" }, { k: "avg_days_of_supply", h: "Avg days of supply" }, { k: "avg_fill_rate", h: "Fill rate" }, { k: "avg_sell_through", h: "Sell-through" }]} />
  </>);
}
