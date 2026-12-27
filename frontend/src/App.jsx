import { useEffect, useState } from "react";
import { Routes, Route, Navigate, NavLink, Outlet } from "react-router-dom";
import { get, getToken, logout } from "./api.js";
import { SCREENS, canSee } from "./perms.js";
import Login from "./pages/Login.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Products from "./pages/Products.jsx";
import Customers from "./pages/Customers.jsx";
import Orders from "./pages/Orders.jsx";
import { Returns, Payments, Shipments } from "./pages/Fulfilment.jsx";
import Categories from "./pages/Categories.jsx";
import Purchasing from "./pages/Purchasing.jsx";
import Inventory from "./pages/Inventory.jsx";
import DataExplorer from "./pages/DataExplorer.jsx";
import Admin from "./pages/Admin.jsx";
import Promotions from "./pages/Promotions.jsx";
import Suppliers from "./pages/Suppliers.jsx";
import Reports from "./pages/Reports.jsx";

const PAGES = { "/": Dashboard, "/products": Products, "/customers": Customers, "/orders": Orders,
  "/returns": Returns, "/suppliers": Suppliers, "/promotions": Promotions, "/reports": Reports,
  "/categories": Categories, "/payments": Payments, "/shipments": Shipments, "/purchasing": Purchasing,
  "/inventory": Inventory, "/data": DataExplorer, "/admin": Admin };

const SHOWN = SCREENS.filter((s) => PAGES[s.path]);

function Layout() {
  const [user, setUser] = useState(null);
  useEffect(() => { if (getToken()) get("/auth/me").then(setUser).catch(() => {}); }, []);
  if (!getToken()) return <Navigate to="/login" replace />;
  if (!user) return <div className="main muted">Loading…</div>;
  return (
    <div className="shell">
      <aside className="side">
        <b className="brand">ORIMS</b>
        {SHOWN.filter((s) => canSee(user, s.roles)).map((s) => <NavLink key={s.path} to={s.path} end={s.path === "/"}>{s.label}</NavLink>)}
        <div className="spacer" />
        <div className="muted small">{user.username} ({user.role})</div>
        <button onClick={logout}>Logout</button>
      </aside>
      <main className="main"><Outlet context={{ user }} /></main>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Layout />}>
        {SHOWN.map((s) => { const P = PAGES[s.path]; return <Route key={s.path} path={s.path === "/" ? undefined : s.path} index={s.path === "/"} element={<P />} />; })}
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}