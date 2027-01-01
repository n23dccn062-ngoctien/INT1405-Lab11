# BÀI TẬP 11 (GIỮA KỲ) – RESTFUL ORDER MANAGEMENT & OPENAPI 3.0 SIMULATOR

## 1. Thông tin chung

| Mục | Thông tin |
|---|---|
| Trường | Học viện Công nghệ Bưu chính Viễn thông – Phân viện Thành phố Hồ Chí Minh |
| Khoa | Công nghệ Thông tin 2 |
| Học phần | INT1405 – Hệ thống Phân tán (Nhóm 2) |
| Giảng viên hướng dẫn | Lê Hà Thanh |
| Họ và tên | Trần Ngọc Tiến |
| Mã sinh viên | N23DCCN062 |
| Lớp | D23CQCNPM01-N |
| Email trường | n23dccn062@student.ptithcm.edu.vn |

- **[Báo cáo Thiết kế Kiến trúc 2 trang (PDF)](Design_Report_Lab11.pdf)**
- **[Hợp đồng OpenAPI 3.0.3 (YAML)](openapi.yaml)**
- **[Bài làm câu hỏi cuối Lecture 11 (PDF)](Cau_hoi_lecture11.pdf)**

## 2. Mô tả bài tập

### Đề bài gốc

> Lecture 11, slide 38–39, *Practical Programming Lab: RESTful Web Service & OpenAPI Simulator* (*Group 2 – Midterm Exam Labs*)
>
> Architecture & Core Technical Task:
> Richardson Level 2+ REST service (`/api/v1/orders`) with HTTP status codes, HATEOAS `_links`, JWT auth, and OpenAPI 3.0 YAML.
>
> Required Technical Features:
> 1. Implement resource URIs (`/api/v1/orders`) mapping standard HTTP verbs (`GET`, `POST`, `PUT`, `DELETE`).
> 2. Enforce HTTP status codes (`200 OK`, `201 Created`, `400 Bad Request`, `401 Unauthorized`, `404 Not Found`, `409 Conflict`).
> 3. Implement JWT-based Bearer Token authentication filter.
> 4. Include HATEOAS `_links` in response payloads for order state transitions (`Pay`, `Cancel`, `Ship`).
> 5. Export valid OpenAPI 3.0 YAML specification file.

### Diễn giải và mục tiêu

Bài tập giữa kỳ này xây dựng dịch vụ quản lý đơn hàng theo chuẩn **RESTful Richardson Level 2+/3** bằng Python và Flask. Server xử lý các yêu cầu HTTP song song trên localhost.

- **Tài nguyên & động từ HTTP:** Hỗ trợ đầy đủ `GET`, `POST`, `PUT` (lũy đẳng) và `DELETE` trên `/api/v1/orders` kèm mã trạng thái chuẩn (`200`, `201`, `304`, `400`, `401`, `404`, `409`).
- **HATEOAS `_links`:** Sinh động các liên kết điều hướng hợp lệ (`update`, `pay`, `cancel`, `ship`, `delete`) dựa theo trạng thái hiện tại của đơn hàng (`PENDING`, `PAID`, `SHIPPED`, `CANCELLED`).
- **JWT Authentication & Caching:** Bộ lọc xác thực `Authorization: Bearer <JWT>` (HS256 theo RFC 7519, chặn `alg: "none"`, sai chữ ký và hết hạn) cùng hỗ trợ `ETag`/`Cache-Control`/`304 Not Modified`.
- **OpenAPI 3.0.3:** Xuất hợp đồng máy đọc được [openapi.yaml](openapi.yaml) và phục vụ trực tiếp tại `/openapi.yaml` và `/openapi.json`.

## 3. Cơ sở lý thuyết

| Khái niệm | Vai trò trong bài |
|---|---|
| Richardson Maturity Level 2+/3 | Dùng đúng URI tài nguyên danh từ (`/api/v1/orders`), động từ HTTP, mã lỗi chuẩn và liên kết siêu phương tiện HATEOAS `_links`. |
| Idempotency (`PUT`, `DELETE`) | Cho phép client retry an toàn khi timeout; gọi lặp `PUT` cùng body không làm tăng version hay sai lệch trạng thái. |
| Bearer JWT (HS256 – RFC 7519) | Xác thực stateless qua chữ ký HMAC-SHA256, kiểm tra `alg == "HS256"` và hạn `exp`. |
| HTTP Caching (`ETag` / `304`) | Tránh gửi lại payload không đổi khi proxy/client gửi `If-None-Match` khớp. |
| Hợp đồng OpenAPI 3.0.3 | Mô tả tường minh schema, bảo mật `bearerAuth`, đường dẫn và mã lỗi bằng YAML chuẩn. |

## 4. Thiết kế kiến trúc hệ thống

### Máy trạng thái đơn hàng điều khiển liên kết `_links`

```mermaid
flowchart LR
    P["PENDING"] -->|"POST /pay"| PA["PAID"]
    PA -->|"POST /ship"| S["SHIPPED"]
    P -->|"POST /cancel"| C["CANCELLED"]
    PA -->|"POST /cancel"| C
    P -.->|"DELETE"| D["Deleted (404)"]
    C -->|"DELETE"| D
```

### Luồng xác thực JWT và xử lý HTTP

```mermaid
flowchart TD
    CL["HTTP Client"] --> PUB{"/health, /openapi.yaml, /openapi.json,<br/>/api/v1/auth/token?"}
    PUB -->|"Có"| PR["Public Handler (200 / 401)"]
    PUB -->|"Không"| JWT{"Bearer JWT HS256<br/>hợp lệ & còn hạn?"}
    JWT -->|"Không"| E401["401 Unauthorized"]
    JWT -->|"Có"| RT["OrderRepository<br/>(GET / POST / PUT / DELETE / Action)"]
    RT --> OUT["JSON + _links + ETag<br/>(200 / 201 / 304 / 400 / 404 / 409)"]
```

| Thành phần | Mã nguồn | Trách nhiệm |
|---|---|---|
| Xác thực JWT HS256 | `jwt_auth.py` (`create_jwt`, `verify_jwt`) | Ký/kiểm tra JWT RFC 7519, chặn `alg: "none"`, kiểm tra `compare_digest` và hạn `exp`. |
| Nghiệp vụ & HATEOAS | `order_service.py` (`OrderRepository`, `build_hateoas_links`) | Quản lý máy trạng thái đơn hàng, tự tính `total`, lũy đẳng `PUT` và sinh `_links` động. |
| Hợp đồng OpenAPI 3.0.3 | `openapi_spec.py` (`build_openapi_spec`, `export_openapi_yaml`) | Xây dựng và xuất `openapi.yaml` (cùng bản JSON tại `/openapi.json`). |
| HTTP Server | `server.py` (`OrderAPIServer`) | Flask định tuyến theo method, xác thực JWT trước khi truy cập đơn hàng và xử lý GET có điều kiện. |
| Demo & Kiểm thử | `demo.py`, `test_lab11.py` | Chạy 7 kịch bản REST + thống kê Lecture 11 và 14 kiểm thử tích hợp. |

## 5. Bảng Endpoint API và quy tắc trạng thái

| Endpoint | Method | Auth | Mã phản hồi | Ghi chú |
|---|---|---|---|---|
| `/health` | `GET` | Không | `200` | Kiểm tra dịch vụ hoạt động |
| `/openapi.json` | `GET` | Không | `200` | Cùng hợp đồng ở dạng JSON |
| `/openapi.yaml` | `GET` | Không | `200` | Xuất hợp đồng OpenAPI 3.0.3 YAML |
| `/api/v1/auth/token` | `POST` | Không | `200, 400, 401` | Tài khoản demo: `alice` / `secret123` |
| `/api/v1/orders` | `GET` | JWT | `200, 400, 401` | Liệt kê đơn hàng, lọc bằng `?status=`; trạng thái ngoài enum trả `400` |
| `/api/v1/orders` | `POST` | JWT | `201, 400, 401` | Tạo đơn `PENDING` + `Location` |
| `/api/v1/orders/{id}` | `GET` | JWT | `200, 304, 401, 404` | Trả `ETag` & `Cache-Control: max-age=30` |
| `/api/v1/orders/{id}` | `PUT` | JWT | `200, 400, 401, 404, 409` | Lũy đẳng, chỉ cho phép khi `PENDING` |
| `/api/v1/orders/{id}` | `DELETE` | JWT | `200, 401, 404, 409` | Chặn `PAID` / `SHIPPED` (`409 Conflict`) |
| `/api/v1/orders/{id}/pay` | `POST` | JWT | `200, 401, 404, 409` | `PENDING -> PAID` |
| `/api/v1/orders/{id}/cancel` | `POST` | JWT | `200, 401, 404, 409` | `PENDING/PAID -> CANCELLED` |
| `/api/v1/orders/{id}/ship` | `POST` | JWT | `200, 401, 404, 409` | `PAID -> SHIPPED` |

Với endpoint có JSON body, đặt `Content-Type: application/json`. Body sai định dạng trả `400`, sai kiểu nội dung trả `415`, vượt 1 MiB trả `413`. Method không được hỗ trợ trên tài nguyên đã biết trả `405` và header `Allow`. Mọi phản hồi `401` có header `WWW-Authenticate: Bearer`.

Chi tiết phân tích **Idempotency**, **HATEOAS**, **so sánh Payload SOAP/REST/gRPC** và **HTTP Caching** nằm trong **[Design_Report_Lab11.pdf](Design_Report_Lab11.pdf)**.

## 6. Công nghệ sử dụng

- **Python 3.11, Flask và PyYAML.** Client demo dùng `urllib.request`. Bộ kiểm thử dùng `unittest` và `openapi-spec-validator` để đọc, kiểm tra file YAML đã commit.
- **Chuẩn đặc tả:** RFC 7519 (JWT HS256), OpenAPI `3.0.3` YAML/JSON.
- **GitHub Actions:** Kiểm thử tự động bằng Python 3.11 trên Ubuntu qua `.github/workflows/macos.yml`.

## 7. Cấu trúc thư mục

```text
INT1405-Lab11/
├── jwt_auth.py                   # Tạo và xác minh Bearer JWT HS256 (RFC 7519)
├── order_service.py              # OrderRepository, FSM và HATEOAS _links động
├── openapi_spec.py               # Định nghĩa và xuất hợp đồng OpenAPI 3.0.3 YAML
├── server.py                     # HTTP REST Server (JWT filter, ETag/304, 409)
├── openapi.yaml                  # Hợp đồng OpenAPI 3.0.3
├── demo.py                       # 7 kịch bản trình diễn REST + phân tích Lecture 11
├── test_lab11.py                 # 14 kiểm thử tích hợp HTTP
├── results/
│   ├── demo_trace.txt            # Log thực thi đầy đủ của demo.py
│   ├── unit_tests.txt            # Log chạy 14 kiểm thử tự động
│   └── analysis_metrics.json     # Số liệu Payload SOAP/REST/gRPC & Cache 85%
├── screenshots/                  # 6 ảnh chụp màn hình terminal nền đen chữ trắng
├── Design_Report_Lab11.pdf       # Báo cáo thiết kế kiến trúc 2 trang (A4, trắng đen)
├── Cau_hoi_lecture11.pdf         # Bài làm câu hỏi cuối Lecture 11
├── .github/workflows/macos.yml
└── README.md
```

## 8. Hướng dẫn cài đặt

Cài Python 3.11 trở lên, sau đó mở terminal và tải mã nguồn.

```sh
git clone https://github.com/n23dccn062-ngoctien/INT1405-Lab11.git
cd INT1405-Lab11
```

| Bước | Windows (PowerShell) | macOS / Linux |
|---|---|---|
| Tạo môi trường | `py -m venv .venv` | `python3 -m venv .venv` |
| Cài thư viện cho cả demo và kiểm thử | `.venv/Scripts/python -m pip install -r requirements-test.txt` | `.venv/bin/python -m pip install -r requirements-test.txt` |

## 9. Hướng dẫn chạy chương trình

| Mục đích | Windows | macOS / Linux |
|---|---|---|
| Chạy 7 kịch bản demo | `.venv/Scripts/python demo.py` | `.venv/bin/python demo.py` |
| Chạy 14 kiểm thử HTTP và OpenAPI | `.venv/Scripts/python -m unittest -v` | `.venv/bin/python -m unittest -v` |
| Mở server để gọi API thủ công | `.venv/Scripts/python server.py --port 8080` | `.venv/bin/python server.py --port 8080` |

Server thủ công có hai đơn mẫu 101 và 102. Gửi `POST /api/v1/auth/token` với JSON `{"username":"alice","password":"secret123"}`, rồi dùng giá trị `access_token` trong header `Authorization: Bearer <access_token>` khi gọi các đường dẫn đơn hàng. Tài khoản và dữ liệu này dành cho localhost. Demo tự mở server ở một cổng trống, chạy các yêu cầu qua HTTP rồi đóng server.

Ví dụ body khi tạo hoặc thay toàn bộ nội dung một đơn đang chờ thanh toán:

```json
{"customer":"Nguyễn An","items":[{"sku":"VỞ-01","qty":3,"price":12.50}]}
```

Server tính tổng là `37.5`. Số lượng phải là số nguyên dương, giá không âm và có tối đa hai chữ số thập phân. Các dòng được cộng theo đơn vị một phần trăm trước khi trả kết quả JSON.

## 10. Kết quả thực nghiệm

### Kịch bản 1 & 2. Xác thực JWT (`401`) và REST CRUD + `PUT` lũy đẳng

Thiếu token hoặc gửi token hạ cấp `alg=none` đều bị chặn với `401 Unauthorized`. Sau khi cấp JWT HS256 cho `alice`, các thao tác `GET 200`, `POST 201` (kèm header `Location`), `400 Bad Request` (`items` rỗng), `404 Not Found` và gọi lặp `PUT` cùng body (giữ nguyên `v=2, total=160.0`) đều hoạt động đúng ngữ nghĩa HTTP.

![Xác thực JWT và REST CRUD](screenshots/01_jwt_and_crud.png)

### Kịch bản 3, 4 & 5. HATEOAS `_links`, `ETag/304`, `409 Conflict` và phân tích Lecture 11

- `GET /api/v1/orders/102` trả `200 OK` kèm `ETag` và `_links` của trạng thái `PENDING`; gửi lại `If-None-Match` nhận `304 Not Modified`.
- `POST /102/pay` chuyển sang `PAID`, `_links` đổi sang `[self, collection, ship, cancel]`; ngay sau đó `DELETE /102` và `pay` lặp đều trả **`409 Conflict`**.
- `POST /102/ship` chuyển sang `SHIPPED` (`_links` chỉ còn `[self, collection]`); `cancel` trả **`409 Conflict`**.
- Hủy và xóa `103` thành công; `/openapi.yaml` trả `200 OK` với nội dung khớp bản xuất. Số liệu bài tính Lecture 11 khớp [Cau_hoi_lecture11.pdf](Cau_hoi_lecture11.pdf) (`SOAP 1400B`, `REST 350B`, `gRPC 230B` giảm `83.57%`; cache `85%` tiết kiệm `8.5 GB/ngày`).

![HATEOAS, 409 Conflict và phân tích Lecture 11](screenshots/02_hateoas_conflict_openapi.png)

### Hợp đồng OpenAPI 3.0.3 YAML (`openapi.yaml`)

![Trích đoạn openapi.yaml](screenshots/03_openapi_yaml.png)

### Kịch bản 6. Client đi theo liên kết để hủy đơn đã thanh toán

Sau `201 Created`, client lấy cả `method` và `href` của `pay` từ phản hồi. Từ đơn `PAID`, nó đi theo `cancel` để nhận `CANCELLED`, rồi theo `delete`. Đọc lại URL trong `Location` ban đầu nhận `404`.

![Đi theo liên kết thanh toán, hủy và xóa](screenshots/05_follow_links.png)

### Kịch bản 7. Hai client thanh toán cùng một đơn

Hai luồng đợi nhau trước khi gửi HTTP POST tới cùng liên kết `pay`. Trong cùng khóa của kho đơn hàng, server kiểm tra trạng thái rồi mới cập nhật. Một client nhận `200`, client còn lại nhận `409`. GET cuối cùng trả `PAID`, phiên bản tăng đúng một lần từ 1 lên 2.

![Hai yêu cầu thanh toán đồng thời qua HTTP](screenshots/06_concurrent_pay.png)

### Kết quả unittest

![Kết quả 14 kiểm thử tích hợp](screenshots/04_unit_tests.png)

## 11. Kiểm thử và xử lý ngoại lệ

Bộ [14 kiểm thử](test_lab11.py) gọi server thật qua HTTP. Riêng TC09 đọc file YAML đang có trong repo, kiểm tra cấu trúc OpenAPI và so sánh với cả hai bản server phục vụ. [Nhật ký unittest](results/unit_tests.txt) · [Workflow Ubuntu](.github/workflows/macos.yml)

| Mã | Nội dung kiểm thử | Mong đợi | Trạng thái |
|---|---|---|---|
| TC01 | Endpoint công khai & thiếu JWT | `/health`, `/openapi.yaml` trả `200`; `/orders` thiếu Bearer trả `401` | Đạt |
| TC02 | Bảo mật JWT HS256 | Chặn sai chữ ký, `alg: "none"` và token hết hạn (`401`) | Đạt |
| TC03 | CRUD & tự tính `total` | `POST` trả `201 + Location`, server tính `100.0` bỏ qua `0.01` từ client | Đạt |
| TC04 | Tính lũy đẳng của `PUT` | Gọi lặp `PUT` cùng body giữ nguyên `version` và `total` | Đạt |
| TC05 | Xác thực `400` & `404` | `items` rỗng / `qty` âm → `400`; ID `999` → `404` | Đạt |
| TC06 | HATEOAS `_links` động | Tập khóa `_links` biến đổi đúng theo `PENDING/PAID/SHIPPED/CANCELLED` | Đạt |
| TC07 | Xung đột `409 Conflict` | Chặn ship chưa trả tiền, delete/update/pay lặp khi `PAID`, cancel/delete khi `SHIPPED` | Đạt |
| TC08 | Conditional GET (`ETag/304`) | `If-None-Match` khớp trả `304 Not Modified` | Đạt |
| TC09 | Đối chiếu OpenAPI 3.0.3 | `openapi.yaml` khớp đường dẫn, schema, `bearerAuth` với `/openapi.json` | Đạt |
| TC10 | Đăng nhập sai & route lạ | Sai mật khẩu → `401`; đường dẫn lạ → `404` | Đạt |
| TC11 | Duyệt liên kết động | Thanh toán, hủy từ PAID rồi xóa theo method và href nhận được | Đạt |
| TC12 | Hai client thanh toán cùng đơn | Một HTTP 200, một 409, version chỉ tăng một lần | Đạt |
| TC13 | Kiểu dữ liệu và tổng tiền | Từ chối dòng sai kiểu mà không thêm đơn, `3 × 0.10 = 0.30` | Đạt |
| TC14 | Lọc danh sách và HTTP method | Self link giữ bộ lọc, `400` với trạng thái sai và `405 + Allow` với method sai | Đạt |

## 12. Kết luận

Bản chạy trên localhost cho thấy client có thể hoàn thành luồng đơn hàng qua các liên kết được trả về. Bộ lọc JWT kiểm tra quyền truy cập API trước khi xử lý đơn. Kho đơn hàng và khóa ký mặc định nằm trong RAM nên khi khởi động lại, dữ liệu trở về mẫu và cần đăng nhập lại. Các con số SOAP/REST/gRPC và cache trong kịch bản 5 là phép tính theo giả thiết của bài giảng. [Nhật ký HTTP](results/demo_trace.txt) · [Số liệu bài tính](results/analysis_metrics.json) · [Báo cáo thiết kế](Design_Report_Lab11.pdf)
