import { useNavigate, useOutletContext, Link } from "react-router-dom";
import { Table, Tag, Msg, useGet, money } from "../ui.jsx";

const compact = (n) => Number(n).toLocaleString("en", { notation: "compact", maximumFractionDigits: 2 });
const change = (pct) => (pct == null ? "" : ` · ${pct >= 0 ? "▲" : "▼"} ${Math.abs(pct)}%`);

const css = `
.kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:16px; margin:16px 0; }
.kpi { border-radius:16px; padding:18px; color:#fff; text-decoration:none; box-shadow:0 6px 16px rgba(30,41,59,.12); }
.kpi b { display:block; font-size:32px; margin:6px 0; }
.kpi span { font-size:13px; opacity:.92; }
.box { background:#fff; border-radius:16px; padding:18px 20px; box-shadow:0 2px 10px rgba(30,41,59,.07); min-width:0; overflow-x:auto; }
.box h2 { margin:0 0 4px; font-size:18px; }
.chart { display:flex; align-items:flex-end; gap:10px; height:260px; margin-top:12px; }
.col { flex:1; min-width:36px; display:flex; flex-direction:column; align-items:center; justify-content:flex-end; gap:6px; font-size:12px; color:#64748b; }
.col i { width:100%; max-width:46px; border-radius:8px 8px 2px 2px; background:linear-gradient(#818cf8,#4f46e5); }
.col.best i { background:linear-gradient(#fbbf24,#f97316); }
.col:hover i { filter:brightness(1.12); }
.grid2 { display:grid; grid-template-columns:repeat(auto-fit,minmax(440px,1fr)); gap:16px; margin-top:16px; }
@media (max-width:800px) { .grid2 { grid-template-columns:1fr; } }
`;

export default function Dashboard() {
  const { user } = useOutletContext();
  const navigate = useNavigate();
  const [d, , err] = useGet("/reports/dashboard");
  if (err) return <Msg m={{ text: err.message, error: true }} />;
  if (!d) return <p className="muted">Loading…</p>;

  const max = Math.max(1, ...d.monthly_revenue.map((r) => Number(r.revenue)));
  const kpis = [
    ["Total revenue", compact(d.total_revenue), `${compact(d.revenue_30d)} last 30 days${change(d.revenue_change_pct)}`, "#4f46e5,#7c3aed"],
    ["Orders", money(d.total_orders), `${money(d.orders_30d)} last 30 days${change(d.orders_change_pct)}`, "#0284c7,#0891b2", "/orders"],
    ["Products", money(d.total_products), `${money(d.low_stock_count)} low on stock`, "#ea580c,#d97706", "/products"],
    ["Customers", money(d.total_customers), `${money(d.pending_returns)} returns to inspect`, "#059669,#0d9488",
      user.role === "warehouse" ? null : "/customers"],
  ];

  return (
    <>
      <style>{css}</style>
      <h1>Dashboard</h1>
      <p className="muted">30-day figures count back from the latest order ({d.as_of}).</p>

      <div className="kpis">
        {kpis.map(([label, value, note, colors, to]) => {
          const Card = to ? Link : "div";
          return (
            <Card key={label} to={to} className="kpi" style={{ background: `linear-gradient(135deg,${colors})` }}>
              <span>{label}</span><b>{value}</b><span>{note}</span>
            </Card>
          );
        })}
      </div>

      <div className="box">
        <h2>Monthly revenue</h2>
        <span className="muted">Latest 12 months with sales. Orange is the best month.</span>
        <div className="chart">
          {d.monthly_revenue.map((r) => (
            <div key={`${r.month}${r.year}`} className={`col ${Number(r.revenue) === max ? "best" : ""}`} title={money(r.revenue)}>
              <span>{compact(r.revenue)}</span>
              <i style={{ height: (Number(r.revenue) / max) * 200 }} />
              <span>{r.month}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="grid2">
        <div className="box">
          <h2>Recent orders</h2>
          <Table rows={d.recent_orders} onRow={(o) => navigate(`/orders?view=${o.order_id}`)} empty="No orders" cols={[
            { k: "order_id", h: "Order" }, { k: "order_date", h: "Date" },
            { k: "full_name", h: "Customer", r: (r) => r.full_name || `Customer #${r.customer_id}` },
            { k: "order_status", h: "Status", r: (r) => <Tag v={r.order_status} /> },
            { k: "total", h: "Total", r: (r) => money(r.total) }]} />
        </div>
        <div className="box">
          <h2>Lowest available stock</h2>
          <Table rows={d.low_stock} empty="Nothing is low on stock" cols={[
            { k: "product_name", h: "Product" },
            { k: "available", h: "Available", r: (r) => <b className="warn">{r.available}</b> },
            { k: "reorder_point", h: "Reorder at" }]} />
        </div>
      </div>

      {["admin", "manager", "warehouse"].includes(user.role) && (
        <div className="box" style={{ marginTop: 16 }}>
          <h2>Supplier contracts expiring within 60 days</h2>
          <Table rows={d.expiring_contracts} empty="No contracts expiring soon" cols={[{ k: "contract_id", h: "Contract" },
            { k: "supplier_name", h: "Supplier" }, { k: "end_date", h: "Ends" }, { k: "days_left", h: "Days left" }]} />
        </div>
      )}
    </>
  );
}