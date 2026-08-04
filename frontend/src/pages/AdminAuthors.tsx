import { FormEvent, useEffect, useState } from "react";
import { Pencil, Plus, Trash2, Users } from "lucide-react";
import AppShell from "../components/AppShell";
import ConfirmButton from "../components/ConfirmButton";
import Table from "../components/Table";
import { Author, createAuthor, deleteAuthor, listAuthors, updateAuthor } from "../lib/api";

export default function AdminAuthors() {
  const [authors, setAuthors] = useState<Author[]>([]);
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);

  function reload() {
    listAuthors()
      .then(setAuthors)
      .catch(() => {});
  }

  useEffect(reload, []);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await createAuthor(fullName);
      setFullName("");
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Thêm tác giả thất bại");
    }
  }

  async function handleRename(author: Author) {
    const name = window.prompt("Tên tác giả mới:", author.full_name);
    if (!name || name === author.full_name) return;
    await updateAuthor(author.id, name);
    reload();
  }

  async function handleDelete(id: number) {
    try {
      await deleteAuthor(id);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Xoá thất bại (có thể đang được dùng)");
    }
  }

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <Users size={20} />
        Quản lý tác giả
      </h1>

      <form onSubmit={handleCreate} className="mb-4 flex gap-2">
        <input
          required
          placeholder="Tên tác giả"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          <Plus size={16} />
          Thêm
        </button>
      </form>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      <Table<Author>
        rows={authors}
        emptyMessage="Chưa có tác giả nào"
        columns={[
          { key: "full_name", header: "Tên", render: (a) => a.full_name },
          {
            key: "actions",
            header: "",
            render: (a) => (
              <div className="flex gap-3">
                <button
                  onClick={() => handleRename(a)}
                  className="inline-flex items-center gap-1 text-sm text-slate-700 hover:underline"
                >
                  <Pencil size={14} />
                  Sửa
                </button>
                <ConfirmButton label="Xoá" icon={Trash2} onConfirm={() => handleDelete(a.id)} />
              </div>
            ),
          },
        ]}
      />
    </AppShell>
  );
}
