import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { login } from "../api.js";

export default function Login() {
  const [u, setU] = useState("admin"), [p, setP] = useState(""), [err, setErr] = useState("");
  const nav = useNavigate();
  const submit = async (e) => { e.preventDefault(); setErr(""); try { await login(u, p); window.location.href = "/"; } catch (x) { setErr(x.message); } };
  return (
    <div className="login">
      <form onSubmit={submit} className="card">
        <h2>ORIMS sign in</h2>
        <input value={u} onChange={(e) => setU(e.target.value)} placeholder="Username" autoFocus />
        <input type="password" value={p} onChange={(e) => setP(e.target.value)} placeholder="Password" />
        {err && <div className="error">{err}</div>}
        <button className="primary">Sign in</button>
      </form>
    </div>
  );
}
