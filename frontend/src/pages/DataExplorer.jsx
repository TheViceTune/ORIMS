import { useEffect, useState } from "react";
import { get, download } from "../api.js";
import { Table, Pager, Msg, useMsg, useGet, cell } from "../ui.jsx";

export default function DataExplorer() {
  const [tables] = useGet("/data/tables");
  const [name, setName] = useState("");
  const [q, setQ] = useState(""), [applied, setApplied] = useState("");
  const [sort, setSort] = useState({ col: "", desc: 0 });
  const [page, setPage] = useState(0);
  const [data, setData] = useState({ columns: [], rows: [], total: 0 });
  const [m, , fail] = useMsg();
  const limit = 25;

  useEffect(() => { setPage(0); setSort({ col: "", desc: 0 }); setQ(""); setApplied(""); }, [name]);
  useEffect(() => {
    if (!name) return;
    const qs = new URLSearchParams({ limit, offset: page * limit, desc: sort.desc });
    if (applied) qs.set("q", applied); if (sort.col) qs.set("order_by", sort.col);
    get(`/data/${name}?${qs}`).then(setData).catch(fail);
  }, [name, page, applied, sort]);

  const csv = () => {
    const qs = new URLSearchParams({ desc: sort.desc }); if (applied) qs.set("q", applied); if (sort.col) qs.set("order_by", sort.col);
    download(`/data/${name}/csv?${qs}`, `${name}.csv`).catch(fail);
  };
  const head = (c) => <span className="sortable" onClick={() => setSort({ col: c, desc: sort.col === c ? 1 - sort.desc : 0 })}>{c}{sort.col === c ? (sort.desc ? " ▼" : " ▲") : ""}</span>;
  const grp = (kind) => (tables || []).filter((t) => t.kind === kind);

  return (
    <>
      <h1>Data explorer</h1>
      <p className="muted">Browse every table and view in the database. Use it to confirm your CSV files were loaded (row counts) and to inspect the data.</p>
      <div className="split">
        <div className="tablelist">
          {["table", "view"].map((k) => (<div key={k}><div className="muted small">{k.toUpperCase()}S</div>
            {grp(k).map((t) => <button key={t.name} className={name === t.name ? "active" : ""} onClick={() => setName(t.name)}>{t.name} <span className="muted">{t.rows.toLocaleString()}</span></button>)}</div>))}
        </div>
        <div className="grow">
          {!name ? <p className="muted">Select a table. A table showing 0 rows means its CSV was not loaded.</p> : (<>
            <h3>{name} <span className="muted">({data.total.toLocaleString()} rows)</span></h3>
            <form className="row" onSubmit={(e) => { e.preventDefault(); setApplied(q); setPage(0); }}>
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search all columns…" /><button className="primary">Search</button>
              <button type="button" onClick={csv}>Download CSV</button></form>
            <Msg m={m} />
            <Table rows={data.rows} cols={data.columns.map((c) => ({ k: c, h: head(c), r: (r) => cell(r[c]) }))} />
            <Pager page={page} setPage={setPage} total={data.total} limit={limit} />
          </>)}
        </div>
      </div>
    </>
  );
}
