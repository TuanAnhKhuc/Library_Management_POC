import { FormEvent, useEffect, useState } from "react";
import { FolderTree, Plus, Trash2 } from "lucide-react";
import AppShell from "../components/AppShell";
import ConfirmButton from "../components/ConfirmButton";
import Table from "../components/Table";
import { Category, createCategory, deleteCategory, listCategories } from "../lib/api";

export default function AdminCategories() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [name, setName] = useState("");
  const [parentId, setParentId] = useState<number | "">("");
  const [error, setError] = useState<string | null>(null);

  function reload() {
    listCategories()
      .then(setCategories)
      .catch(() => {});
  }

  useEffect(reload, []);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await createCategory({ name, parent_id: parentId === "" ? null : parentId });
      setName("");
      setParentId("");
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Thêm danh mục thất bại");
    }
  }

  async function handleDelete(id: number) {
    try {
      await deleteCategory(id);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Xoá thất bại (còn danh mục con hoặc sách)");
    }
  }

  const nameById = new Map(categories.map((c) => [c.id, c.name]));

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <FolderTree size={20} />
        Quản lý danh mục
      </h1>

      <form onSubmit={handleCreate} className="mb-4 flex flex-wrap gap-2">
        <input
          required
          placeholder="Tên danh mục"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={parentId}
          onChange={(e) => setParentId(e.target.value ? Number(e.target.value) : "")}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Không có danh mục cha</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          <Plus size={16} />
          Thêm
        </button>
      </form>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      <Table<Category>
        rows={categories}
        emptyMessage="Chưa có danh mục nào"
        columns={[
          { key: "name", header: "Tên", render: (c) => c.name },
          {
            key: "parent",
            header: "Danh mục cha",
            render: (c) => (c.parent_id ? nameById.get(c.parent_id) ?? "—" : "—"),
          },
          {
            key: "actions",
            header: "",
            render: (c) => <ConfirmButton label="Xoá" icon={Trash2} onConfirm={() => handleDelete(c.id)} />,
          },
        ]}
      />
    </AppShell>
  );
}
