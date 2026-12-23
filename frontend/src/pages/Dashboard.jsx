import { useNavigate, useOutletContext, Link } from "react-router-dom";
import { Table, Bars, Tag, Msg, useGet, money } from "../ui.jsx";

const change = (pct) => (pct == null ? "no earlier data" : `${pct > 0 ? "+" : ""}${pct}% vs previous 30 days`);

// billions are shortened so they fit in a card; hovering shows the exact figure
const short = (n) => (Number(n) >= 1e9 ? <span title={money(n)}>{(Number(n) / 1e9).toFixed(2)}B</span> : money(n));

export default function Dashboard() {
  const { user } = useOutletContext();
  const navigate = useNavigate();
  const [d, , err] = useGet("/reports/dashboard");
  if (err) return <Msg m={{ text: err.message, error: true }} />;
  if (!d) return <p className="muted">Loading…</p>;
  const card = (label, value, note, to) => (
    <div className="card">
      <div className="muted">{label}</div><div className="big">{value}</div>
      {note && <div className="muted small">{note}</div>}
      {to && <Link to={to}>View</Link>}
    </div>
  );
  return (
    <div className="p-panel">
      <h1>Dashboard</h1>
      <p className="muted">30-day figures count back from the latest order ({d.as_of}).</p>
      <div className="cards">
        {card("Total revenue", short(d.total_revenue))}
        {card("Revenue (30 days)", money(d.revenue_30d), change(d.revenue_change_pct))}
        {card("Orders", money(d.total_orders), null, "/orders")}
        {card("Orders (30 days)", money(d.orders_30d), change(d.orders_change_pct))}
        {card("Products", money(d.total_products), `${d.low_stock_count} low on stock`, "/products")}
        {card("Customers", money(d.total_customers), null, user.role === "warehouse" ? null : "/customers")}
        {card("Returns to inspect", d.pending_returns, null, "/returns")}
      </div>
      <h2>Monthly revenue</h2>
      <p className="muted">Latest 12 months with sales.</p>
      <Bars items={d.monthly_revenue.map((r) => ({ ...r, label: `${r.month} ${r.year}` }))} label="label" value="revenue" />
      <h2>Recent orders</h2>
      <Table rows={d.recent_orders} onRow={(o) => navigate(`/orders?view=${o.order_id}`)} empty="No orders" cols={[
        { k: "order_id", h: "Order" }, { k: "order_date", h: "Date" },
        { k: "full_name", h: "Customer", r: (r) => r.full_name || `Customer #${r.customer_id}` },
        { k: "order_status", h: "Status", r: (r) => <Tag v={r.order_status} /> }, { k: "total", h: "Total", r: (r) => money(r.total) }]} />
      <h2>Lowest available stock</h2>
      <Table rows={d.low_stock} empty="Nothing is low on stock" cols={[{ k: "product_id", h: "ID" }, { k: "product_name", h: "Product" },
        { k: "on_hand", h: "On hand" }, { k: "reserved", h: "Reserved" }, { k: "available", h: "Available" }, { k: "reorder_point", h: "Reorder at" }]} />
      {["admin", "manager", "warehouse"].includes(user.role) && (<>
        <h2>Supplier contracts expiring within 60 days</h2>
        <Table rows={d.expiring_contracts} empty="No contracts expiring soon" cols={[{ k: "contract_id", h: "Contract" },
          { k: "supplier_name", h: "Supplier" }, { k: "end_date", h: "Ends" }, { k: "days_left", h: "Days left" }]} />
      </>)}
    </div>
  );
}
