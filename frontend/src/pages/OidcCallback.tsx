import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { useAuth } from "../context/AuthContext";
import { setToken } from "../lib/api";

export default function OidcCallback() {
  const navigate = useNavigate();
  const { refresh } = useAuth();
  const [searchParams] = useSearchParams();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const errorParam = searchParams.get("error");
    if (errorParam) {
      // Lỗi xảy ra TRƯỚC khi setToken() được gọi — phiên đăng nhập cũ (nếu
      // có) trong localStorage không hề bị đụng tới.
      setError(errorParam);
      return;
    }

    const token = searchParams.get("token");
    if (!token) {
      setError("Thiếu token đăng nhập từ Keycloak.");
      return;
    }
    const linked = searchParams.get("linked") === "1";
    setToken(token);
    refresh().then(() => navigate(linked ? "/account" : "/catalog"));
    // Chỉ chạy 1 lần lúc mount — token trong URL không đổi trong vòng đời trang này.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <AuthLayout title="Đang đăng nhập qua Keycloak...">
      {error ? (
        <div>
          <p className="text-sm text-red-600">{error}</p>
          <Link to="/" className="mt-4 inline-block text-sm font-medium text-slate-900 hover:underline">
            Về trang chủ
          </Link>
        </div>
      ) : (
        <p className="text-sm text-slate-500">Vui lòng đợi trong giây lát...</p>
      )}
    </AuthLayout>
  );
}
