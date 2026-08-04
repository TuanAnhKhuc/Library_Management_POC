import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { useAuth } from "../context/AuthContext";
import { setToken } from "../lib/api";

export default function OidcCallback() {
  const navigate = useNavigate();
  const { refresh } = useAuth();
  const [searchParams] = useSearchParams();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const token = searchParams.get("token");
    if (!token) {
      setError("Thiếu token đăng nhập từ Keycloak.");
      return;
    }
    setToken(token);
    refresh().then(() => navigate("/catalog"));
    // Chỉ chạy 1 lần lúc mount — token trong URL không đổi trong vòng đời trang này.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <AuthLayout title="Đang đăng nhập qua Keycloak...">
      {error ? (
        <p className="text-sm text-red-600">{error}</p>
      ) : (
        <p className="text-sm text-slate-500">Vui lòng đợi trong giây lát...</p>
      )}
    </AuthLayout>
  );
}
