import { useOutletContext, Link } from "react-router-dom";
import { Table, useGet, money, Msg } from "../ui.jsx";

export default function Dashboard() {
  const { user } = useOutletContext();
  const [d, , err] = useGet("/reports/dashboard");
  if (err) return <Msg m={{ text: err.message, error: true }} />;
  if (!d) return <p className="muted">Loading…</p>;
  return (
    <>
      <h1>Dashboard</h1>
      <p className="muted">Sales figures cover the 30 days up to the last order in the data ({d.as_of}).</p>
      <div className="cards">
        <div className="card"><div className="muted">Revenue (30 days)</div><div className="big">{money(d.revenue_30d)}</div></div>
        <div className="card"><div className="muted">Orders (30 days)</div><div className="big">{money(d.orders_30d)}</div></div>
        <div className="card"><div className="muted">Open orders</div><div className="big">{d.open_orders}</div><Link to="/orders">View</Link></div>
        <div className="card"><div className="muted">Low-stock SKUs</div><div className="big warn">{d.low_stock_count}</div><Link to="/inventory">View</Link></div>
        <div className="card"><div className="muted">Returns awaiting inspection</div><div className="big">{d.pending_returns}</div><Link to="/returns">View</Link></div>
      </div>
      <h2>Lowest available stock</h2>
      <Table cols={[{ k: "product_id", h: "ID" }, { k: "product_name", h: "Product" }, { k: "on_hand", h: "On hand" },
        { k: "reserved", h: "Reserved" }, { k: "available", h: "Available" }, { k: "reorder_point", h: "Reorder at" }]} rows={d.low_stock} empty="Nothing is low on stock" />
      {["admin", "manager", "warehouse"].includes(user.role) && (<>
        <h2>Supplier contracts expiring within 60 days</h2>
        <Table cols={[{ k: "contract_id", h: "Contract" }, { k: "supplier_name", h: "Supplier" }, { k: "end_date", h: "Ends" }, { k: "days_left", h: "Days left" }]}
               rows={d.expiring_contracts} empty="No contracts expiring soon" /></>)}
    </>
  );
}
