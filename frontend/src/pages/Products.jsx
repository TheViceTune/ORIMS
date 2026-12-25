import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { hasRole } from "../perms.js";
import { useGet, money, Msg } from "../ui.jsx";
import { post, patch } from "../api.js";

const LIMIT = 25;
const COLORS = ["#fef3c7", "#ffedd5", "#dcfce7", "#ffe4e6", "#dbeafe", "#f3e8ff"];
const INKS = ["#a16207", "#c2410c", "#15803d", "#be123c", "#1d4ed8", "#7e22ce"];
const pick = (list, s = "") => list[[...s].reduce((a, c) => a + c.charCodeAt(0), 0) % list.length];
const color = (s) => pick(COLORS, s);
const ink = (s) => pick(INKS, s);
const pid = (id) => "P" + String(id).padStart(4, "0");

const CSS = `
.m-back { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: grid; place-items: center; z-index: 100; }
.m-box { background: #fff; border-radius: 12px; width: min(490px, 92vw); max-height: 90vh; overflow: auto; }
.m-head { display: flex; justify-content: space-between; align-items: center; padding: 20px 24px; border-bottom: 1px solid #e5e7eb; }
.m-head h2 { margin: 0; }
.m-head button { width: auto; border: none; background: none; font-size: 24px; cursor: pointer; color: #64748b; }
.m-form { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; padding: 24px; }
.m-form label { display: flex; flex-direction: column; gap: 6px; font-weight: 600; }
.m-form input { width: 100%; box-sizing: border-box; }
.m-form .full { grid-column: 1 / -1; }
.m-form .save { justify-self: start; width: auto; background: #1e3a8a; color: #fff; border: none; border-radius: 8px; padding: 10px 20px; cursor: pointer; }
.p-table { overflow: visible; }
.menu-back { position: fixed; inset: 0; z-index: 20; }
.p-table td .menu { position: absolute; right: 0; top: 100%; z-index: 30; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.12); padding: 4px; width: 150px; }
.p-table td .menu button { display: block; width: 100%; text-align: left; font-size: 14px; font-weight: 600; padding: 8px 12px; }
.p-table td .menu button:hover { background: #f1f5f9; }
.p-table td .menu button.red { color: #dc2626; }
.del { text-align: center; padding: 24px; color: #475569; }
.del .mark { width: 56px; height: 56px; margin: 0 auto 12px; border: 4px solid #9ca3af; border-radius: 50%; display: grid; place-items: center; font-size: 30px; font-weight: 700; color: #9ca3af; }
.del .btns { display: flex; justify-content: center; gap: 24px; margin-top: 20px; }
.del .btns button { padding: 12px 22px; font-weight: 600; border-radius: 8px; }
.del .btns button.yes { background: #dc2626; border-color: #dc2626; color: #fff; }
.hero { display: flex; flex-wrap: wrap; gap: 16px; align-items: center; justify-content: space-between; padding: 22px 24px; margin-bottom: 16px; border-radius: 16px; color: #fff; background: linear-gradient(135deg,#4f46e5,#7c3aed); box-shadow: 0 6px 16px rgba(30,41,59,.12); }
.hero h1 { margin: 0 0 4px; }
.hero div:last-child { display: flex; gap: 10px; }
.hero button { width: auto; border: 0; border-radius: 10px; padding: 10px 18px; font-weight: 600; cursor: pointer; background: rgba(255,255,255,.18); color: #fff; }
.hero button.add { background: #fff; color: #4f46e5; }
.p-panel { background: #fff; border-radius: 16px; padding: 18px 20px; box-shadow: 0 2px 10px rgba(30,41,59,.07); }
.p-table { width: 100%; }
.p-table th { background: #eef2ff; color: #3730a3; }
.p-table tbody tr:hover { background: #f5f3ff; }
.stock { padding: 4px 12px; border-radius: 99px; font-weight: 700; }
`;

function ProductModal({ product, onClose, canEdit }) {
  const p = product.product_id ? product : null;

  const save = async (e) => {
    e.preventDefault();
    // when editing, an emptied optional box must be sent as null, otherwise the old value silently stays
    const optional = ["category", "size", "color"];
    const body = Object.fromEntries([...new FormData(e.target)]
      .filter(([k, v]) => v !== "" || (p && optional.includes(k))).map(([k, v]) => [k, v === "" ? null : v]));
    try {
      if (p) {
        if (body.on_hand !== undefined && Number(body.on_hand) === p.on_hand) delete body.on_hand;
        await patch(`/products/${p.product_id}`, { ...body, version: p.version });
      } else {
        await post("/products", body);
      }
      window.location.reload();
    } catch (x) {
      alert(x.message);
    }
  };

  const field = (label, name, props = {}, full = false) => (
    <label className={full ? "full" : ""}>
      {label}
      <input name={name} defaultValue={p?.[name] ?? ""} readOnly={!canEdit} {...props} />
    </label>
  );
  const num = { type: "number", step: "0.01", min: "0.01", required: true };

  return (
    <div className="m-back" onClick={onClose}>
      <div className="m-box" onClick={(e) => e.stopPropagation()}>
        <div className="m-head">
          <h2>{p ? `Details for ${p.product_name}` : "Add Product"}</h2>
          <button type="button" onClick={onClose}>×</button>
        </div>
        <form className="m-form" onSubmit={save}>
          {field("Name", "product_name", { required: true }, true)}
          {field("Price", "price", num)}
          {field("Cost", "cogs", num)}
          {field("Category", "category")}
          {field("Quantity", p ? "on_hand" : "initial_stock", { type: "number", min: "0" })}
          {field("Size", "size")}
          {field("Color", "color")}
          {canEdit && <button type="submit" className="save full">{p ? "Save changes" : "Add Product"}</button>}
        </form>
      </div>
    </div>
  );
}

function DeleteModal({ product, onClose }) {
  const remove = async () => {
    try {
      await patch(`/products/${product.product_id}`, { is_active: 0, version: product.version });
      window.location.reload();
    } catch (x) {
      alert(x.message);
    }
  };

  return (
    <div className="m-back" onClick={onClose}>
      <div className="m-box" onClick={(e) => e.stopPropagation()}>
        <div className="m-head">
          <h2>Delete Product {pid(product.product_id)}</h2>
          <button type="button" onClick={onClose}>×</button>
        </div>
        <div className="del">
          <div className="mark">!</div>
          <p>Are you sure you want to delete {product.product_name}?</p>
          <small>It will be removed from the product list.</small>
          <div className="btns">
            <button className="yes" onClick={remove}>Yes, I'm sure</button>
            <button onClick={onClose}>No, cancel</button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Products() {
  const { user } = useOutletContext();
  const canEdit = hasRole(user, "manager");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [menu, setMenu] = useState(null);
  const params = new URLSearchParams({ limit: LIMIT, offset, active: 1 });
  if (q) params.set("q", q);
  const [d, , err] = useGet(`/products?${params}`);

  if (err) return <Msg m={{ text: err.message, error: true }} />;
  if (!d) return <p className="muted">Loading…</p>;
  const rows = d.items ?? d.rows ?? d.data ?? [];
  const total = d.total ?? rows.length;

  const exportCsv = () => {
    const keys = ["product_id", "sku", "product_name", "category", "price", "on_hand", "reserved"];
    const csv = [keys, ...rows.map((r) => keys.map((k) => r[k]))]
      .map((line) => line.map((v) => `"${String(v ?? "").replaceAll('"', '""')}"`).join(","))
      .join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "products.csv";
    a.click();
  };

  return (
    <>
      <style>{CSS}</style>
      <div className="hero">
        <div>
          <h1>Products</h1>
          <span>{money(total)} {q ? "matching" : "active"} products</span>
        </div>
        <div>
          <button onClick={exportCsv}>Export</button>
          {canEdit && <button className="add" onClick={() => setEditing({})}>+ Add Product</button>}
        </div>
      </div>

      {editing && <ProductModal canEdit={canEdit} product={editing} onClose={() => setEditing(null)} />}
      {deleting && <DeleteModal product={deleting} onClose={() => setDeleting(null)} />}
      {menu && <div className="menu-back" onClick={() => setMenu(null)} />}

      <div className="p-panel">
        <div style={{ position: "relative", marginBottom: 16, maxWidth: 420 }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#64748b" strokeWidth="2"
               style={{ position: "absolute", left: 14, top: "50%", transform: "translateY(-50%)" }}>
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            placeholder="Search anything..."
            value={q}
            onChange={(e) => { setQ(e.target.value); setOffset(0); }}
            style={{ width: "100%", maxWidth: "none", boxSizing: "border-box", padding: "12px 14px 12px 42px", borderRadius: 10, border: "1px solid #e5e7eb" }}
          />
        </div>
        <table className="p-table">
          <thead>
            <tr><th></th><th>ID</th><th>Name</th><th>Size / Color</th><th>Price</th><th>Quantity</th><th>Category</th><th></th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.product_id}>
                <td><div className="p-icon" style={{ background: ink(r.product_name), color: "#fff" }}>{r.product_name?.[0]}</div></td>
                <td>{pid(r.product_id)}</td>
                <td>{r.product_name}<div className="muted">{r.sku}</div></td>
                <td>{[r.size, r.color].filter(Boolean).join(" / ")}</td>
                <td><b>{money(r.price)}</b></td>
                <td><span className="stock" style={r.on_hand <= 10 ? { background: "#ffe4e6", color: "#be123c" }
                  : r.on_hand <= 30 ? { background: "#fef3c7", color: "#a16207" } : { background: "#dcfce7", color: "#15803d" }}>{r.on_hand}</span></td>
                <td>{r.category && <span className="p-badge" style={{ background: color(r.category), color: ink(r.category) }}>{r.category}</span>}</td>
                <td style={{ position: "relative" }}>
                  <button onClick={() => setMenu(r.product_id)}>⋯</button>
                  {menu === r.product_id && (
                    <div className="menu">
                      <button onClick={() => { setEditing(r); setMenu(null); }}>View Details</button>
                      {canEdit && <button className="red" onClick={() => { setDeleting(r); setMenu(null); }}>Delete</button>}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 16 }}>
          <span className="muted">Showing {rows.length ? offset + 1 : 0}-{offset + rows.length} of {total} products</span>
          <button style={{ marginLeft: "auto" }} disabled={!offset} onClick={() => setOffset(offset - LIMIT)}>‹</button>
          <button disabled={offset + LIMIT >= total} onClick={() => setOffset(offset + LIMIT)}>›</button>
        </div>
      </div>
    </>
  );
}