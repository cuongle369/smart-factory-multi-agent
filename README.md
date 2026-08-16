# 🏭 SEAL Hackathon 2026 - Track C: Smart Factory
## Multi-Agent Industrial Operations & Maintenance Coordination

Hệ thống điều phối bảo trì và vận hành nhà máy thông minh sử dụng **5 Multi-Agent chuyên trách** kết hợp **2 Foundation Model AI (MOMENT-1-small & Amazon Chronos-T5)** và luồng **Live MQTT Telemetry** từ Ban tổ chức.

---

## 🌟 Kiến trúc Tổng thể

```
┌────────────────────────────────────────────────────────────────────────┐
│                        BTC LIVE MQTT STREAM (WSS:443)                  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│           STREAM BUFFER & BACKGROUND FOUNDATION AI ENGINES             │
│  ├── Stream Buffer: Sliding Window (100) + Watermark Data Freshness   │
│  ├── MOMENT Engine (CUDA): Dynamic IQR Anomaly Store (Sàn 2.5σ)       │
│  └── Chronos Engine (CUDA): Multi-step Probabilistic Forecast Store    │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                  5 MULTI-AGENT COLLABORATION ENGINE                    │
│                                                                        │
│  [User Request] ──► 👑 Supervisor (LLM Call 1: Intent Extraction)      │
│                            │                                           │
│                            ▼                                           │
│                     📡 IoT Observer (Pure Python: Query Stores)        │
│                            │                                           │
│                            ▼                                           │
│                     🛠️ Maintenance (LLM Call 2: Contextual Plan)       │
│                            │                                           │
│                            ▼                                           │
│                     🛡️ Safety & Production (LLM Call 3: Risk & Options)│
│                            │                                           │
│                  [Cần Duyệt?] ──► 👤 Human Approval Hub (Manager)      │
│                            │                                           │
│                            ▼                                           │
│                     ⚡ Action & Audit (Pure Python: Tool Call + Verify) │
│                            │                                           │
│                            ▼                                           │
│                     👑 Supervisor (LLM Call 4: Final Report)          │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│             CONTROL ROOM DASHBOARD (Streamlit 4-Zone UI: 8503)         │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 🚀 Cài đặt & Khởi chạy

### 1. Cài đặt thư viện:
```bash
pip install -r requirements.txt
```

### 2. Cấu hình môi trường:
Tạo file `.env` từ `.env.example` và điền credentials:
```bash
cp .env.example .env
```

### 3. Chạy Kiểm thử E2E 3 Kịch bản Chuẩn BTC:
```bash
python tests/test_scenarios_cli.py
```

### 4. Khởi chạy Control Room Dashboard:
```bash
streamlit run src/dashboard/app.py --server.port 8503
```
Mở trình duyệt: `http://localhost:8503`

---

## 👥 Danh sách 5 Agent
- **Agent 1 (`👑 Operations Supervisor`)**: Tiếp nhận câu lệnh tự nhiên, phân công nhiệm vụ và tổng hợp báo cáo điều hành.
- **Agent 2 (`📡 IoT Observer`)**: Đọc Buffer, Anomaly Store và Forecast Store trong $<5\text{ms}$.
- **Agent 3 (`🛠️ Maintenance Agent`)**: Tự động sinh danh sách kiểm tra dựa trên dữ liệu IoT thực tế và lịch sử CMMS.
- **Agent 4 (`🛡️ Safety & Production Agent`)**: Đánh giá xung đột an toàn vs tiến độ giao hàng, sinh 3 phương án lựa chọn và kích hoạt hàng đợi phê duyệt.
- **Agent 5 (`⚡ Factory Action Agent`)**: Thực thi gọi Tool, cơ chế **Idempotency** chống tạo trùng lặp khi mạng lag/timeout và **Verification** bắt buộc.
