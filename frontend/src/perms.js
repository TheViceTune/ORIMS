// Who sees which screen (from the design document, section 4.1). Admin sees everything.
export const SCREENS = [
  { path: "/", label: "Dashboard", roles: "*" },
  { path: "/products", label: "Products", roles: "*" },
  { path: "/categories", label: "Categories", roles: ["manager"] },
  { path: "/customers", label: "Customers", roles: ["sales", "manager"] },
  { path: "/orders", label: "Orders", roles: ["sales", "warehouse", "manager"] },
  { path: "/payments", label: "Payments", roles: ["sales", "manager"] },
  { path: "/shipments", label: "Shipments", roles: ["warehouse", "sales", "manager"] },
  { path: "/returns", label: "Returns", roles: ["warehouse", "sales", "manager"] },
  { path: "/promotions", label: "Promotions", roles: ["manager"] },
  { path: "/suppliers", label: "Suppliers", roles: ["manager", "warehouse"] },
  { path: "/purchasing", label: "Purchasing", roles: ["warehouse", "manager"] },
  { path: "/inventory", label: "Inventory", roles: ["warehouse", "manager"] },
  { path: "/reports", label: "Reports", roles: ["manager"] },
  { path: "/data", label: "Data explorer", roles: ["manager"] },
  { path: "/admin", label: "Users & Audit", roles: [] },
];
export const canSee = (user, roles) => !!user && (user.role === "admin" || roles === "*" || roles.includes(user.role));
export const hasRole = (user, ...roles) => !!user && (user.role === "admin" || roles.includes(user.role));
