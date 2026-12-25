import { useState } from "react";
import { Msg, useGet, money } from "../ui.jsx";
import "../theme.css";

const COLORS = ["#4f46e5", "#f97316", "#059669", "#0891b2", "#e11d48", "#a855f7", "#eab308", "#64748b"];

function Bar({ data, max }) {
  return data.map((d) => (
    <div key={d.i} style={{ display: "grid", gridTemplateColumns: "180px 1fr 130px", gap: 10, alignItems: "center", margin: "8px 0" }}>
      <span>{d.label}</span>
      <div style={{ height: 16, width: `${(d.value / max) * 100}%`, background: "#6366f1", borderRadius: 6 }} />
      <b>{money(d.value)}</b>
    </div>
  ));
}

function Line({ data, max }) {
  const x = (i) => 30 + (i * 940) / Math.max(data.length - 1, 1);
  const y = (v) => 250 - (v / max) * 220;
  const step = Math.ceil(data.length / 12);
  return (
    <svg viewBox="0 0 1000 280" style={{ width: "100%" }}>
      <polyline fill="none" stroke="#4f46e5" strokeWidth="3" points={data.map((d, i) => `${x(i)},${y(d.value)}`).join(" ")} />
      {data.map((d, i) => (
        <g key={i}>
          <circle cx={x(i)} cy={y(d.value)} r="5" fill="#4f46e5"><title>{`${d.label}: ${money(d.value)}`}</title></circle>
          {i % step === 0 && <text x={x(i)} y="272" textAnchor="middle" fontSize="12" fill="#64748b">{d.label}</text>}
        </g>
      ))}
    </svg>
  );
}

function Pie({ data }) {
  const total = data.reduce((a, d) => a + d.value, 0) || 1;
  let acc = 0;
  const stops = data.map((d, i) => `${COLORS[i % 8]} ${(acc / total) * 100}% ${((acc += d.value) / total) * 100}%`);
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 32, alignItems: "center" }}>
      <div style={{ width: 240, height: 240, borderRadius: "50%", background: `conic-gradient(${stops.join(",")})` }} />
      <div>
        {data.map((d, i) => (
          <p key={i}><span style={{ color: COLORS[i % 8] }}>● </span>{d.label}: <b>{money(d.value)}</b> ({((d.value / total) * 100).toFixed(1)}%)</p>
        ))}
      </div>
    </div>
  );
}

function Periods() {
  const [period, setPeriod] = useState("month");
  const url = `/reports/periods?period=${period}`;
  const [rows, , err] = useGet(url, [url]);
  return (
    <div className="p-panel" style={{ marginBottom: 16 }}>
      <div className="row wrap">
        <b>Sales statistics</b>
        <select value={period} onChange={(e) => setPeriod(e.target.value)}>
          <option value="day">Daily</option><option value="month">Monthly</option><option value="year">Annual</option>
        </select>
      </div>
      {err ? <Msg m={{ text: err.message, error: true }} /> : (
        <table className="p-table">
          <thead><tr><th>Period</th><th>Orders</th><th>Units</th><th>Revenue</th><th>Running total</th><th>Change %</th><th>Moving average</th></tr></thead>
          <tbody>
            {(rows || []).map((d) => (
              <tr key={d.period}>
                <td>{d.period}</td><td>{money(d.orders)}</td><td>{money(d.units)}</td><td>{money(d.revenue)}</td>
                <td>{money(d.running_revenue)}</td><td>{money(d.change_pct)}</td><td>{money(d.moving_avg)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default function Reports() {
  const [type, setType] = useState("bar");
  const [f, setF] = useState({ group_by: "month", measure: "revenue" });
  const [edits, setEdits] = useState({});
  const url = `/reports/custom?${new URLSearchParams(Object.entries(f).filter(([, v]) => v))}`;
  const [rows, , err] = useGet(url, [url]);
  const data = (rows || []).map((r, i) => ({ i, label: String(r.label), value: Number(edits[i] ?? r.value) || 0 }));
  const max = Math.max(1, ...data.map((d) => d.value));
  const xName = f.group_by;
  const yName = f.measure;

  const set = (k, v) => { setF({ ...f, [k]: v }); setEdits({}); };
  const exportCsv = () => {
    const csv = [[xName, yName], ...data.map((d) => [d.label, d.value])]
      .map((l) => l.map((v) => `"${String(v).replaceAll('"', '""')}"`).join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "report.csv";
    a.click();
  };
  const options = (list) => list.map((v) => <option key={v}>{v}</option>);

  return (
    <>
      <div className="hero blue">
        <div><h1>Reports</h1><span>Choose your data and turn it into a chart.</span></div>
        <div><button className="add" onClick={exportCsv}>Export</button></div>
      </div>
      <Periods />
      <div className="p-panel">
        <div className="row wrap" style={{ marginBottom: 20 }}>
          <label className="muted">Show <select value={f.measure} onChange={(e) => set("measure", e.target.value)}>{options(["revenue", "units", "orders"])}</select></label>
          <label className="muted">by <select value={f.group_by} onChange={(e) => set("group_by", e.target.value)}>{options(["month", "year", "category", "product", "status", "payment", "source"])}</select></label>
          <label className="muted">From <input type="date" onChange={(e) => set("date_from", e.target.value)} /></label>
          <label className="muted">To <input type="date" onChange={(e) => set("date_to", e.target.value)} /></label>
          <input type="number" min="1" placeholder="Product ID (optional)" onChange={(e) => set("product_id", e.target.value)} />
          <select style={{ marginLeft: "auto" }} value={type} onChange={(e) => setType(e.target.value)}>
            <option value="bar">Bar chart</option><option value="line">Line chart</option><option value="pie">Pie chart</option>
          </select>
        </div>
        {err ? <Msg m={{ text: err.message, error: true }} /> : !rows ? <p className="muted">Loading…</p>
          : !data.length ? <p className="muted">No data</p>
          : type === "line" ? <Line data={data} max={max} /> : type === "pie" ? <Pie data={data} /> : <Bar data={data} max={max} />}
      </div>
      <div className="p-panel" style={{ marginTop: 16 }}>
        <p className="muted">Edit a value to see the chart change. Nothing is saved to the database.
          {Object.keys(edits).length > 0 && <button onClick={() => setEdits({})} style={{ marginLeft: 12 }}>Reset values</button>}</p>
        <table className="p-table">
          <thead><tr><th>{xName}</th><th>{yName}</th></tr></thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.i}>
                <td>{d.label}</td>
                <td><input type="number" min="0" value={edits[d.i] ?? d.value} onChange={(e) => setEdits({ ...edits, [d.i]: e.target.value })} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}