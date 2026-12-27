import { useState } from "react";
import { post, patch, del } from "../api.js";
import { Table, Form, Msg, useMsg, useGet } from "../ui.jsx";

export default function Categories() {
  const [rows, reload] = useGet("/categories");
  const [m, ok, fail] = useMsg();
  const [edit, setEdit] = useState(null);
  const save = async (v) => {
    try { edit?.category_id ? await patch(`/categories/${edit.category_id}`, v) : await post("/categories", v); ok("Saved"); setEdit(null); reload(); }
    catch (e) { fail(e); }
  };
  const remove = async (c) => { if (!window.confirm(`Delete category "${c.name}"?`)) return; try { await del(`/categories/${c.category_id}`); ok("Deleted"); reload(); } catch (e) { fail(e); } };
  return (
    <>
      <h1>Categories</h1>
      <Msg m={m} />
      <div className="panel"><h3>{edit ? `Edit "${edit.name}" (renaming updates its products)` : "New category"}</h3>
        <Form key={edit?.category_id || "new"} inline initial={edit || {}} onSubmit={save} onCancel={edit && (() => setEdit(null))}
          fields={[{ name: "name", label: "Name", required: true }, { name: "description", label: "Description" }]} /></div>
      <Table rows={rows || []} cols={[{ k: "category_id", h: "ID" }, { k: "name", h: "Name" }, { k: "description", h: "Description" }, { k: "product_count", h: "Products" },
        { k: "x", h: "", r: (c) => <span className="actions"><button onClick={() => setEdit(c)}>Edit</button><button onClick={() => remove(c)}>Delete</button></span> }]} />
    </>
  );
}
