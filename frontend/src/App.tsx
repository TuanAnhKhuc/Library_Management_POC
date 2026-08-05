import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import AdminAuthors from "./pages/AdminAuthors";
import AdminCategories from "./pages/AdminCategories";
import AccountSettings from "./pages/AccountSettings";
import AdminUserForm from "./pages/AdminUserForm";
import AdminUsers from "./pages/AdminUsers";
import AuditLog from "./pages/AuditLog";
import BulkImportItems from "./pages/BulkImportItems";
import CatalogSearch from "./pages/CatalogSearch";
import Home from "./pages/Home";
import ItemDetail from "./pages/ItemDetail";
import ItemForm from "./pages/ItemForm";
import Login from "./pages/Login";
import LoanQueue from "./pages/LoanQueue";
import MyLoans from "./pages/MyLoans";
import MyReservations from "./pages/MyReservations";
import OidcCallback from "./pages/OidcCallback";
import Register from "./pages/Register";
import ReservationQueue from "./pages/ReservationQueue";
import WalkinLoanForm from "./pages/WalkinLoanForm";
import RequireAuth from "./routes/RequireAuth";
import RequireRole from "./routes/RequireRole";

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/auth/oidc/callback" element={<OidcCallback />} />

          <Route element={<RequireAuth />}>
            <Route path="/" element={<Home />} />
            <Route path="/account" element={<AccountSettings />} />
            <Route path="/catalog" element={<CatalogSearch />} />
            <Route path="/catalog/items/:id" element={<ItemDetail />} />

            <Route element={<RequireRole roles={["student", "staff"]} />}>
              <Route path="/loans/me" element={<MyLoans />} />
              <Route path="/reservations/me" element={<MyReservations />} />
            </Route>

            <Route element={<RequireRole roles={["admin", "librarian"]} />}>
              <Route path="/admin/items/new" element={<ItemForm />} />
              <Route path="/admin/items/bulk-import" element={<BulkImportItems />} />
              <Route path="/admin/items/:id/edit" element={<ItemForm />} />
              <Route path="/admin/authors" element={<AdminAuthors />} />
              <Route path="/admin/categories" element={<AdminCategories />} />
              <Route path="/admin/loans" element={<LoanQueue />} />
              <Route path="/admin/loans/new" element={<WalkinLoanForm />} />
              <Route path="/admin/reservations" element={<ReservationQueue />} />
            </Route>

            <Route element={<RequireRole roles={["admin"]} />}>
              <Route path="/admin/users" element={<AdminUsers />} />
              <Route path="/admin/users/new" element={<AdminUserForm />} />
              <Route path="/admin/audit-log" element={<AuditLog />} />
            </Route>
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
