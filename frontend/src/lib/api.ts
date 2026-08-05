const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "library_poc_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers);
  const isFormData = options.body instanceof FormData;
  if (!isFormData) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed with status ${res.status}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export type UserRole = "admin" | "librarian" | "student" | "staff";
// Tự đăng ký chỉ tạo được student/staff — admin/librarian tạo qua script backend riêng.
export type RegisterRole = "student" | "staff";

export interface UserOut {
  id: number;
  email: string;
  display_name: string;
  // role hiệu lực (đã tính temp_role nếu đang elevated) — dùng để gate UI.
  role: UserRole;
  is_active: boolean;
  base_role: UserRole | null;
  temp_role_expires_at: string | null;
}

export function register(input: {
  email: string;
  password: string;
  display_name: string;
  role: RegisterRole;
}): Promise<UserOut> {
  return request<UserOut>("/auth/register", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function login(input: { email: string; password: string }): Promise<void> {
  const { access_token } = await request<{ access_token: string; token_type: string }>(
    "/auth/login",
    { method: "POST", body: JSON.stringify(input) }
  );
  setToken(access_token);
}

export function me(): Promise<UserOut> {
  return request<UserOut>("/auth/me");
}

// --- Catalog ---

export type ItemType = "book" | "thesis" | "paper";
export type CopyStatus = "available" | "borrowed" | "lost" | "damaged" | "reserved" | "on_hold";

export interface Author {
  id: number;
  full_name: string;
  name_normalized: string;
}

export interface Category {
  id: number;
  name: string;
  parent_id: number | null;
}

export interface CopyCurrentLoan {
  member_code: string;
  due_at: string | null;
  status: LoanStatus;
}

export interface Copy {
  id: number;
  item_id: number;
  barcode: string;
  shelf_location: string | null;
  status: CopyStatus;
  acquired_at: string | null;
  current_loan: CopyCurrentLoan | null;
}

export interface DigitalResource {
  id: number;
  item_id: number;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  checksum_sha256: string;
  uploaded_at: string;
}

export interface ItemOut {
  id: number;
  type: ItemType;
  title: string;
  subtitle: string | null;
  isbn: string | null;
  doi: string | null;
  publisher: string | null;
  published_year: number | null;
  language: string | null;
  abstract: string | null;
  authors: Author[];
  categories: Category[];
  created_at: string;
  updated_at: string;
}

export interface ItemAvailability {
  total_copies: number;
  available_copies: number;
  has_digital_resource: boolean;
}

export interface ItemDetail extends ItemOut {
  copies: Copy[];
  digital_resources: DigitalResource[];
  availability: ItemAvailability;
}

export interface ItemSearchResult {
  id: number;
  type: ItemType;
  title: string;
  subtitle: string | null;
  authors: Author[];
  categories: Category[];
  total_copies: number;
  available_copies: number;
  has_digital_resource: boolean;
}

export interface ItemSearchResponse {
  items: ItemSearchResult[];
  total: number;
  page: number;
  page_size: number;
}

export interface ItemInput {
  type: ItemType;
  title: string;
  subtitle?: string | null;
  isbn?: string | null;
  doi?: string | null;
  publisher?: string | null;
  published_year?: number | null;
  language?: string | null;
  abstract?: string | null;
  author_ids: number[];
  category_ids: number[];
}

export function listAuthors(q?: string): Promise<Author[]> {
  return request<Author[]>(`/authors${buildQuery({ q })}`);
}

export function createAuthor(full_name: string): Promise<Author> {
  return request<Author>("/authors", { method: "POST", body: JSON.stringify({ full_name }) });
}

export function updateAuthor(id: number, full_name: string): Promise<Author> {
  return request<Author>(`/authors/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ full_name }),
  });
}

export function deleteAuthor(id: number): Promise<void> {
  return request<void>(`/authors/${id}`, { method: "DELETE" });
}

export function listCategories(): Promise<Category[]> {
  return request<Category[]>("/categories");
}

export function createCategory(input: { name: string; parent_id?: number | null }): Promise<Category> {
  return request<Category>("/categories", { method: "POST", body: JSON.stringify(input) });
}

export function updateCategory(
  id: number,
  input: { name?: string; parent_id?: number | null }
): Promise<Category> {
  return request<Category>(`/categories/${id}`, { method: "PATCH", body: JSON.stringify(input) });
}

export function deleteCategory(id: number): Promise<void> {
  return request<void>(`/categories/${id}`, { method: "DELETE" });
}

export type ItemSort = "title" | "newest" | "popular";

export function searchItems(params: {
  q?: string;
  type?: ItemType;
  category_id?: number;
  author_id?: number;
  available_only?: boolean;
  sort?: ItemSort;
  page?: number;
  page_size?: number;
}): Promise<ItemSearchResponse> {
  return request<ItemSearchResponse>(`/items${buildQuery(params)}`);
}

export interface CatalogStats {
  total_items: number;
  total_copies: number;
  available_copies: number;
  total_digital_resources: number;
}

export function getCatalogStats(): Promise<CatalogStats> {
  return request<CatalogStats>("/catalog/stats");
}

export function getItem(id: number): Promise<ItemDetail> {
  return request<ItemDetail>(`/items/${id}`);
}

export function createItem(input: ItemInput): Promise<ItemOut> {
  return request<ItemOut>("/items", { method: "POST", body: JSON.stringify(input) });
}

export function updateItem(id: number, input: Partial<ItemInput>): Promise<ItemOut> {
  return request<ItemOut>(`/items/${id}`, { method: "PATCH", body: JSON.stringify(input) });
}

export function deleteItem(id: number): Promise<void> {
  return request<void>(`/items/${id}`, { method: "DELETE" });
}

// --- Nhập liệu hàng loạt qua Excel ---

export interface BulkImportRowError {
  row: number;
  message: string;
}

export interface BulkImportResult {
  created: number;
  failed: number;
  errors: BulkImportRowError[];
  created_item_ids: number[];
}

export async function downloadBulkImportTemplate(): Promise<void> {
  const token = getToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${API_URL}/items/bulk-import/template`, { headers });
  if (!res.ok) throw new Error("Không tải được file mẫu");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "mau-nhap-lieu.xlsx";
  a.click();
  URL.revokeObjectURL(url);
}

export function bulkImportItems(file: File): Promise<BulkImportResult> {
  const formData = new FormData();
  formData.append("file", file);
  return request<BulkImportResult>("/items/bulk-import", { method: "POST", body: formData });
}

export function listCopies(itemId: number): Promise<Copy[]> {
  return request<Copy[]>(`/items/${itemId}/copies`);
}

export function createCopy(
  itemId: number,
  input: { barcode: string; shelf_location?: string | null; status?: CopyStatus }
): Promise<Copy> {
  return request<Copy>(`/items/${itemId}/copies`, { method: "POST", body: JSON.stringify(input) });
}

export function updateCopy(
  copyId: number,
  input: { shelf_location?: string | null; status?: CopyStatus }
): Promise<Copy> {
  return request<Copy>(`/copies/${copyId}`, { method: "PATCH", body: JSON.stringify(input) });
}

export function deleteCopy(copyId: number): Promise<void> {
  return request<void>(`/copies/${copyId}`, { method: "DELETE" });
}

export function listDigitalResources(itemId: number): Promise<DigitalResource[]> {
  return request<DigitalResource[]>(`/items/${itemId}/digital-resources`);
}

export function uploadDigitalResource(itemId: number, file: File): Promise<DigitalResource> {
  const formData = new FormData();
  formData.append("file", file);
  return request<DigitalResource>(`/items/${itemId}/digital-resources`, {
    method: "POST",
    body: formData,
  });
}

export interface ExtractedMetadata {
  title: string | null;
  isbn: string | null;
  doi: string | null;
  publisher: string | null;
  published_year: number | null;
  abstract: string | null;
  matched_author_ids: number[];
  suggested_author_names: string[];
  created_author_names: string[];
  source: "doi_lookup" | "isbn_lookup" | "pdf_metadata" | "ocr_fallback";
}

export function extractMetadata(file: File): Promise<ExtractedMetadata> {
  const formData = new FormData();
  formData.append("file", file);
  return request<ExtractedMetadata>("/items/extract-metadata", {
    method: "POST",
    body: formData,
  });
}

export async function downloadDigitalResource(resourceId: number): Promise<Blob> {
  // Không dùng request<T>() vì endpoint này trả file rỗng thân + header
  // X-Accel-Redirect (edge tự lấy bytes từ MinIO), không phải JSON.
  const token = getToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(`${API_URL}/digital-resources/${resourceId}/download`, { headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed with status ${res.status}`);
  }
  return res.blob();
}

export function deleteDigitalResource(resourceId: number): Promise<void> {
  return request<void>(`/digital-resources/${resourceId}`, { method: "DELETE" });
}

// --- Loans (mượn/trả sách) ---

export type LoanStatus = "requested" | "borrowed" | "returned" | "rejected" | "cancelled";

export interface LoanItemSummary {
  id: number;
  title: string;
  type: ItemType;
}

export interface LoanCopySummary {
  id: number;
  barcode: string;
}

export interface LoanMemberSummary {
  // null khi tài khoản người mượn/đặt trước đã bị xoá — display_name/
  // member_code khi đó là giá trị snapshot (vẫn luôn có, không rỗng).
  user_id: number | null;
  display_name: string;
  member_code: string;
}

export interface LoanProcessedBySummary {
  user_id: number;
  display_name: string;
  role: UserRole;
}

export interface Loan {
  id: number;
  status: LoanStatus;
  item: LoanItemSummary;
  book_copy: LoanCopySummary;
  member: LoanMemberSummary;
  requested_at: string;
  borrowed_at: string | null;
  due_at: string | null;
  returned_at: string | null;
  is_overdue: boolean;
  member_note: string | null;
  staff_note: string | null;
  auto_approve_at: string | null;
  auto_approved: boolean;
  processed_by: LoanProcessedBySummary | null;
}

export interface LoanListResponse {
  items: Loan[];
  total: number;
  page: number;
  page_size: number;
}

export interface LoanPendingSummary {
  pending_count: number;
  needs_attention_count: number;
}

export interface Member {
  user_id: number;
  member_code: string;
  display_name: string;
  email: string;
  member_type: string;
  status: string;
  borrow_limit: number;
}

export function requestLoan(itemId: number, note?: string): Promise<Loan> {
  return request<Loan>("/loans/request", {
    method: "POST",
    body: JSON.stringify({ item_id: itemId, note: note || undefined }),
  });
}

export function createWalkinLoan(input: {
  member_user_id: number;
  copy_id: number;
  due_at?: string | null;
  note?: string | null;
}): Promise<Loan> {
  return request<Loan>("/loans/walkin", { method: "POST", body: JSON.stringify(input) });
}

export function listMyLoans(status?: LoanStatus): Promise<Loan[]> {
  return request<Loan[]>(`/loans/me${buildQuery({ status })}`);
}

export function listLoans(params: {
  status?: LoanStatus;
  overdue_only?: boolean;
  member_q?: string;
  item_q?: string;
  barcode?: string;
  page?: number;
  page_size?: number;
}): Promise<LoanListResponse> {
  return request<LoanListResponse>(`/loans${buildQuery(params)}`);
}

export function getLoan(id: number): Promise<Loan> {
  return request<Loan>(`/loans/${id}`);
}

export function approveLoan(id: number): Promise<Loan> {
  return request<Loan>(`/loans/${id}/approve`, { method: "POST" });
}

export function rejectLoan(id: number, reason?: string): Promise<Loan> {
  return request<Loan>(`/loans/${id}/reject`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || undefined }),
  });
}

export function returnLoan(id: number, note?: string): Promise<Loan> {
  return request<Loan>(`/loans/${id}/return`, {
    method: "POST",
    body: JSON.stringify({ note: note || undefined }),
  });
}

export function cancelLoan(id: number): Promise<Loan> {
  return request<Loan>(`/loans/${id}/cancel`, { method: "POST" });
}

export function getLoanPendingSummary(): Promise<LoanPendingSummary> {
  return request<LoanPendingSummary>("/loans/pending-summary");
}

export function searchMembers(q?: string): Promise<Member[]> {
  return request<Member[]>(`/members${buildQuery({ q })}`);
}

// --- Reservations (đặt trước / hàng đợi giữ chỗ) ---

export type ReservationStatus = "waiting" | "ready" | "fulfilled" | "cancelled" | "expired";

export interface Reservation {
  id: number;
  status: ReservationStatus;
  item: LoanItemSummary;
  member: LoanMemberSummary;
  requested_at: string;
  // null khi status khác "waiting" — không còn ý nghĩa xếp hàng.
  queue_position: number | null;
  held_copy: LoanCopySummary | null;
  ready_at: string | null;
  pickup_expires_at: string | null;
  fulfilled_loan_id: number | null;
}

export interface ReservationListResponse {
  items: Reservation[];
  total: number;
  page: number;
  page_size: number;
}

export function createReservation(itemId: number): Promise<Reservation> {
  return request<Reservation>("/reservations", {
    method: "POST",
    body: JSON.stringify({ item_id: itemId }),
  });
}

export function listMyReservations(status?: ReservationStatus): Promise<Reservation[]> {
  return request<Reservation[]>(`/reservations/me${buildQuery({ status })}`);
}

export function listReservations(params: {
  status?: ReservationStatus;
  item_q?: string;
  member_q?: string;
  page?: number;
  page_size?: number;
}): Promise<ReservationListResponse> {
  return request<ReservationListResponse>(`/reservations${buildQuery(params)}`);
}

export function cancelReservation(id: number): Promise<Reservation> {
  return request<Reservation>(`/reservations/${id}/cancel`, { method: "POST" });
}

export function fulfillReservation(id: number): Promise<Reservation> {
  return request<Reservation>(`/reservations/${id}/fulfill`, { method: "POST" });
}

// --- Admin: quản lý user (chỉ Admin, không phải Librarian) ---

export type MemberStatus = "active" | "suspended";

export interface AdminMemberProfile {
  member_code: string;
  member_type: string;
  status: MemberStatus;
  borrow_limit: number;
}

export interface AdminUser {
  id: number;
  email: string;
  display_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  member_profile: AdminMemberProfile | null;
  temp_role: UserRole | null;
  temp_role_expires_at: string | null;
}

export interface AdminUserListResponse {
  items: AdminUser[];
  total: number;
  page: number;
  page_size: number;
}

export function listAdminUsers(params: {
  q?: string;
  role?: UserRole;
  page?: number;
  page_size?: number;
}): Promise<AdminUserListResponse> {
  return request<AdminUserListResponse>(`/admin/users${buildQuery(params)}`);
}

export function getAdminUser(id: number): Promise<AdminUser> {
  return request<AdminUser>(`/admin/users/${id}`);
}

export function createAdminUser(input: {
  email: string;
  password: string;
  display_name: string;
  role: UserRole;
  member_type?: string | null;
}): Promise<AdminUser> {
  return request<AdminUser>("/admin/users", { method: "POST", body: JSON.stringify(input) });
}

export function updateAdminUser(
  id: number,
  input: { is_active?: boolean; member_status?: MemberStatus; borrow_limit?: number }
): Promise<AdminUser> {
  return request<AdminUser>(`/admin/users/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deleteAdminUser(id: number): Promise<void> {
  return request<void>(`/admin/users/${id}`, { method: "DELETE" });
}

export function grantTempRole(
  id: number,
  role: UserRole,
  durationMinutes: number
): Promise<AdminUser> {
  return request<AdminUser>(`/admin/users/${id}/temp-role`, {
    method: "POST",
    body: JSON.stringify({ role, duration_minutes: durationMinutes }),
  });
}

export function revokeTempRole(id: number): Promise<AdminUser> {
  return request<AdminUser>(`/admin/users/${id}/temp-role`, { method: "DELETE" });
}

// Điều hướng cả trang (window.location), không phải fetch() — đây là bước
// mở đầu 1 redirect flow OIDC, backend sẽ tự redirect tiếp sang Keycloak.
export function getOidcLoginUrl(): string {
  return `${API_URL}/auth/oidc/login`;
}

// Khác getOidcLoginUrl(): endpoint này cần xác thực (Bearer) nên phải fetch()
// trước để lấy URL thật, KHÔNG thể window.location.href thẳng tới backend
// (redirect thuần không gắn được header Authorization).
export function getOidcLinkUrl(): Promise<string> {
  return request<{ authorize_url: string }>("/auth/oidc/link").then((r) => r.authorize_url);
}

export function getOidcStatus(): Promise<{ linked: boolean }> {
  return request<{ linked: boolean }>("/auth/oidc/status");
}

export interface AuditLogEntry {
  id: number;
  actor_display_name: string;
  actor_email: string;
  action: string;
  target_type: string | null;
  target_id: number | null;
  detail: string | null;
  created_at: string;
}

export interface AuditLogListResponse {
  items: AuditLogEntry[];
  total: number;
  page: number;
  page_size: number;
}

export function listAuditLog(params: {
  q?: string;
  action?: string;
  page?: number;
  page_size?: number;
}): Promise<AuditLogListResponse> {
  return request<AuditLogListResponse>(`/admin/audit-log${buildQuery(params)}`);
}
