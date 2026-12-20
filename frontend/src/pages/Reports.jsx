import { useState } from "react";
import { Table, Bars, Tabs, useGet, money } from "../ui.jsx";

export default function Reports() {
  const [tab, setTab] = useState("sales");
  return (
    <>
      <h1>Reports</h1>
      <Tabs value={tab} onChange={setTab} tabs={[["sales", "Sales trend"], ["top", "Top products"], ["stock", "Stock-out & sell-through"], ["dos", "Days of supply"], ["val", "Inventory value"], ["ret", "Returns"]]} />
      {tab === "sales" && <Sales />}{tab === "top" && <Top />}{tab === "stock" && <StockOut />}{tab === "dos" && <Dos />}{tab === "val" && <Val />}{tab === "ret" && <Ret />}
    </>
  );
}
function Sales() {
  const [rows] = useGet("/reports/sales-trend?months=24");
  const r = rows || [];
  return (<><p className="muted">Revenue per month (last 24 months of data, cancelled orders excluded).</p>
    <Bars items={r.map((x) => ({ ...x, revenue: Number(x.revenue) }))} label="month" value="revenue" />
    <Table rows={r} cols={[{ k: "month", h: "Month" }, { k: "orders", h: "Orders" }, { k: "units", h: "Units" }, { k: "revenue", h: "Revenue", r: (x) => money(x.revenue) }]} /></>);
}
function Top() {
  const [days, setDays] = useState(365);
  const [rows] = useGet(`/reports/top-products?limit=15&days=${days}`, [days]);
  return (<><label className="field"><span>Period (days before the last order)</span><select value={days} onChange={(e) => setDays(e.target.value)}>{[30, 90, 365, 3650].map((d) => <option key={d}>{d}</option>)}</select></label>
    <Table rows={rows || []} cols={[{ k: "product_id", h: "ID" }, { k: "product_name", h: "Product" }, { k: "category", h: "Category" }, { k: "units", h: "Units" }, { k: "revenue", h: "Revenue", r: (x) => money(x.revenue) }]} /></>);
}
function StockOut() {
  const [rows] = useGet("/reports/monthly-inventory?months=24");
  return (<><p className="muted">From monthly inventory snapshots.</p>
    <Bars items={(rows || []).map((x) => ({ ...x, stockout_skus: Number(x.stockout_skus) }))} label="snapshot_date" value="stockout_skus" />
    <Table rows={rows || []} empty="No snapshot data loaded (inventory.csv)" cols={[{ k: "snapshot_date", h: "Month end" }, { k: "stockout_skus", h: "Stock-out SKUs" }, { k: "overstock_skus", h: "Overstock SKUs" }, { k: "avg_fill_rate", h: "Fill rate" },
      { k: "avg_sell_through", h: "Sell-through" }, { k: "avg_days_of_supply", h: "Days of supply" }]} /></>);
}
function Dos() {
  const [rows] = useGet("/reports/days-of-supply?limit=30");
  return (<><p className="muted">Days of supply = on hand ÷ (units sold in the last 90 days of data ÷ 90). Lowest first. Sell-through = sold ÷ (sold + on hand).</p>
    <Table rows={rows || []} cols={[{ k: "product_id", h: "ID" }, { k: "product_name", h: "Product" }, { k: "on_hand", h: "On hand" }, { k: "units_90d", h: "Units (90d)" }, { k: "days_of_supply", h: "Days of supply" }, { k: "sell_through", h: "Sell-through" }]} /></>);
}
function Val() {
  const [rows] = useGet("/reports/inventory-value");
  const r = (rows || []).map((x) => ({ ...x, value_at_cost: Number(x.value_at_cost) }));
  return (<><Bars items={r} label="category" value="value_at_cost" />
    <Table rows={r} cols={[{ k: "category", h: "Category" }, { k: "units", h: "Units" }, { k: "value_at_cost", h: "Value at cost", r: (x) => money(x.value_at_cost) }]} /></>);
}
function Ret() {
  const [rows] = useGet("/reports/returns-summary");
  return <Table rows={rows || []} cols={[{ k: "reason", h: "Reason" }, { k: "returns", h: "Returns" }, { k: "units", h: "Units" }, { k: "refunded", h: "Refunded", r: (x) => money(x.refunded) }]} />;
}
