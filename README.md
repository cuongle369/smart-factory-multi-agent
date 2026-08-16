# 🏭 SEAL Hackathon 2026 - Track C: Smart Factory
## Multi-Agent Industrial Operations & Maintenance Coordination System

> **Hệ thống điều phối bảo trì và vận hành nhà máy thông minh** ứng dụng **5 Multi-Agent chuyên trách**, kết hợp **2 Foundation AI Model (MOMENT-1-small & Amazon Chronos-T5)** chạy trên GPU CUDA thời gian thực và luồng **Live MQTT Telemetry** từ Ban tổ chức.

---

## 🌟 Kiến trúc Tổng thể Hệ thống

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        BTC LIVE MQTT STREAM (WSS:443 TLS WebSocket)                    │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │ (Mỗi 500ms - Mảng 6 Thiết bị)
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                     STREAM BUFFER & DUAL FOUNDATION AI ENGINES                         │
│  ├── Stream Buffer: Sliding Window (N=100) + Bounded Watermark (Freshness < 30s)       │
│  ├── MOMENT-1-small (CUDA): Masked Waveform Reconstruction + Smart Golden Baseline     │
│  │                          Freeze (Chống trôi ngưỡng khi sự cố kéo dài)               │
│  └── Amazon Chronos (CUDA): Monte-Carlo Probabilistic Forecaster (P10/P50/P90 Fan)     │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          5 MULTI-AGENT COLLABORATION ENGINE                            │
│                                                                                        │
│  [Chỉ đạo / Sự cố] ──► 👑 Operations Supervisor (Agent 1: Intent Extraction)          │
│                                   │                                                    │
│                                   ▼                                                    │
│                            📡 IoT Observer Agent (Agent 2: Query In-Memory RAM < 5ms)  │
│                                   │                                                    │
│                                   ▼                                                    │
│                            🛠️ Maintenance Agent (Agent 3: Dynamic Technical Plan)       │
│                                   │                                                    │
│                                   ▼                                                    │
│                            🛡️ Safety & Production (Agent 4: Risk & 3 Trade-off Options)│
│                                   │                                                    │
│                          [Cần Duyệt?] ──► 👤 Human Approval Hub (Quản lý ca)           │
│                                   │                                                    │
│                                   ▼                                                    │
│                            ⚡ Action & Audit Agent (Agent 5: Tool Call + Verification)  │
│                                   │                                                    │
│                                   ▼                                                    │
│                            👑 Operations Supervisor (Agent 1: Final Audit Summary)     │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│            CONTROL ROOM DASHBOARD (Streamlit 4-Zone UI + Plotly Interactive: 8503)     │
│  ├── Zone 1: Real-time 6-Device Grid (Auto-refresh 2s Fragment)                        │
│  ├── Zone 1B: Chronos Fan Chart & MOMENT Waveform Reconstruction + Incident History    │
│  ├── Zone 2: Multi-Agent Workspace (1-Click Demo Scenarios + Live Handoff Trace)      │
│  ├── Zone 3: Pending Approvals Hub (Human-in-the-loop: Phê duyệt Option A / B / C)    │
│  └── Zone 4: Active Work Orders (CMMS), Incident Reports & Verification Badges         │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 👥 Danh sách 5 Agent Chuyên trách

| Agent | Vai trò & Trách nhiệm | Phương thức thực thi |
| :--- | :--- | :--- |
| **👑 1. Operations Supervisor** | Tiếp nhận chỉ đạo tự nhiên, phân tích ý định, điều phối Handoff tuần tự giữa các Agent và xuất báo cáo tổng hợp. | LLM (`gpt-4o-mini` / Gemini) |
| **📡 2. IoT Observation Agent** | Đọc dữ liệu Buffer, Anomaly Store (MOMENT) và Forecast Store (Chronos) trong bộ nhớ RAM ($<5\text{ms}$). | **Pure Python** (Zero LLM overhead) |
| **🛠️ 3. Maintenance Planning Agent** | Đối chiếu tình trạng cảm biến và lịch sử CMMS để lập Checklist kiểm tra kỹ thuật chi tiết. | LLM (Prompt ngữ cảnh hóa cao) |
| **🛡️ 4. Safety & Production Agent** | Đánh giá xung đột giữa An toàn máy móc & Tiến độ Đơn hàng gấp, đề xuất 3 phương án A/B/C và kích hoạt hàng đợi phê duyệt. | LLM (Trade-off Decision Making) |
| **⚡ 5. Factory Action Agent** | Thực thi ghi nhận CMMS / Incident, áp dụng **Idempotency Key Cache** chống trùng lặp và bước **Verification** kiểm tra chéo DB. | **Pure Python** (Enterprise Mock API) |

---

## 🧠 Bộ đôi Foundation AI Models (CUDA Real-time)

### 1. `AutonLab/MOMENT-1-small` (ICML 2024) — Anomaly Detection
- **Kiến trúc**: Transformer Encoder (Flan-T5 small backbone) chuyên biệt cho Time Series.
- **Tính năng cao cấp**:
  - **Masked Signal Reconstruction Loss**: Tái tạo dạng sóng lý tưởng $\hat{X}$ và đo sai số biến dạng $|X - \hat{X}|$.
  - **Smart Golden Baseline Freeze**: Tự động đóng băng Baseline chuẩn khi xảy ra sự cố kéo dài, triệt tiêu hoàn toàn hiện tượng "trôi ngưỡng / lầm tưởng sự cố là bình thường mới".
  - **Adaptive Dynamic IQR Quantile Threshold**: Ngưỡng tự co dãn thích ứng với môi trường vận hành.

### 2. `amazon/chronos-t5-tiny` — Probabilistic Forecasting
- **Kiến trúc**: Language Model for Time-Series (T5 architecture).
- **Tính năng cao cấp**:
  - **Monte-Carlo Sampling ($S=20$ mẫu)**: Sinh 20 kịch bản tương lai trong 12 bước ($H=12$).
  - **Dải phân vị xác suất $P_{10} \le P_{50} \le P_{90}$**: Đảm bảo tính đơn điệu toán học và hiển thị dưới dạng **Plotly Fan Chart**.
  - **Epistemic Uncertainty Spread Ratio**: Định lượng mức độ rủi ro (`LOW`, `MEDIUM`, `HIGH`).

---

## 🚀 Hướng dẫn Cài đặt & Khởi chạy

### 1. Yêu cầu Môi trường
- Python `3.10` trở lên.
- NVIDIA GPU (khuyến nghị có CUDA 12.x) hoặc CPU fallback.

### 2. Cài đặt Thư viện Phụ thuộc
```bash
pip install -r requirements.txt
```

### 3. Cấu hình Biến Môi trường
Tạo file `.env` từ mẫu `.env.example` và cập nhật thông tin:
```ini
# MQTT Broker BTC
MQTT_BROKER_HOST=mqtt-hackathon.lexatek.vn
MQTT_BROKER_PORT=443
MQTT_USERNAME=BRIDGE
MQTT_PASSWORD=your_mqtt_password_here
MQTT_TOPIC=hackathon/bridge/test/telemetry
MOCK_MQTT=false

# LLM Provider
AI_PROVIDER=openai
AI_MODEL_NAME=gpt-4o-mini
OPENAI_API_KEY=your-openai-api-key
```

### 4. Chạy Bộ Kiểm Thử Tự Động (8/8 Test Suites)
Chạy toàn bộ 5 Unit Tests và 3 E2E Scenarios chỉ với 1 câu lệnh:
```bash
python tests/run_all_tests.py
```

### 5. Khởi chạy Giao diện Điều Hành Control Room Dashboard
```bash
streamlit run src/dashboard/app.py --server.port 8503
```
Truy cập trình duyệt: **`http://localhost:8503`**

---

## 🎯 3 Kịch bản Kiểm thử Chuẩn (Benchmark Scenarios)

1. **▶ Kịch bản 1: Chuẩn bị Kiểm tra Động cơ MOTOR_01**
   - Rung động `MOTOR_01` leo thang $\to$ MOMENT phát hiện dị thường $\to$ Maintenance Agent lập Checklist kiểm tra ổ trục $\to$ Action Agent tạo Work Order có Verification.
2. **▶ Kịch bản 2: Khí GAS_01 Leo thang vs Đơn hàng Xuất khẩu Gấp**
   - Khí gas tăng trong lúc đơn hàng gấp $\to$ Safety Agent phát hiện xung đột $\to$ Sinh 3 Options A/B/C $\to$ Đưa vào Hàng đợi Phê duyệt $\to$ Quản lý ca duyệt Option B $\to$ Tạo Incident Report.
3. **▶ Kịch bản 3: Timeout & Dữ liệu Cũ LINE_01**
   - Dữ liệu `LINE_01` bị cũ ($>30\text{s}$) + Giả lập CMMS Gateway Timeout $\to$ Hệ thống xử lý an toàn và phục hồi Work Order qua Idempotency Key cache mà không bị trùng lặp.

---

## 📁 Cấu trúc Thư mục Dự án

```
Hackathon_SS2_SmartFactory/
├── .env.example                  # Mẫu cấu hình môi trường chuẩn
├── .gitignore                    # Bảo vệ secret và cache
├── README.md                     # Tài liệu hướng dẫn kỹ thuật chi tiết
├── requirements.txt              # Danh sách thư viện phụ thuộc
├── src/
│   ├── common/config.py          # Cấu hình Pydantic, dải thiết bị OEM
│   ├── ingestion/
│   │   ├── mqtt_client.py        # WebSocket WSS TLS 443 Client & Scenario Overrides
│   │   └── factory_simulator.py  # Mock telemetry generator
│   ├── processing/
│   │   └── buffer.py             # Sliding Window (100), Watermark & Freshness
│   ├── ai/
│   │   ├── moment_engine.py      # MOMENT-1-small, Smart Baseline Freeze, Incident Logger
│   │   └── chronos_engine.py     # Amazon Chronos Forecaster, Quantile Monotonicity
│   ├── agents/
│   │   ├── supervisor_agent.py   # Agent 1: Điều phối & Tổng hợp báo cáo
│   │   ├── iot_observer_agent.py # Agent 2: Đọc Snapshot & Feature Stores
│   │   ├── maintenance_agent.py  # Agent 3: Lập kế hoạch bảo dưỡng kỹ thuật
│   │   ├── safety_agent.py       # Agent 4: Đánh giá an toàn & 3 Options
│   │   ├── action_agent.py       # Agent 5: Gọi Tool, Idempotency & Verification
│   │   ├── llm_client.py         # OpenAI / Gemini dynamic client manager
│   │   └── schemas.py            # Pydantic data schemas cho Multi-Agent
│   ├── tools/
│   │   ├── cmms_api.py           # Enterprise CMMS Work Orders API
│   │   ├── incident_api.py       # Safety Incident Reporting API
│   │   └── approval_api.py       # Human-in-the-loop Pending Approval Queue
│   └── dashboard/
│       └── app.py                # Streamlit 4-Zone Dashboard & Plotly Interactive Charts
└── tests/
    ├── test_live_schema_unpacking.py     # Unit Test 1: Bóc tách mảng thiết bị BTC
    ├── test_buffer_watermark_live.py     # Unit Test 2: Sliding Window & Watermark
    ├── test_moment_live_calibration.py   # Unit Test 3: MOMENT Anomaly Detection
    ├── test_chronos_live_forecast.py     # Unit Test 4: Chronos Probabilistic Forecast
    ├── test_tool_idempotency_live.py     # Unit Test 5: Idempotency & Verification
    ├── test_e2e_live_scenario1_motor.py  # E2E Scenario 1: Bảo trì MOTOR_01
    ├── test_e2e_live_scenario2_gas.py    # E2E Scenario 2: Xung đột GAS_01 vs Đơn hàng
    ├── test_e2e_live_scenario3_stale.py  # E2E Scenario 3: Dữ liệu cũ & Timeout
    └── run_all_tests.py                  # Master Test Runner (Nghiệm thu toàn bộ)
```

---

## 🏆 Đội thi SEAL Hackathon 2026 - Nhóm BRIDGE
- **Repository Branch:** `Cuong_DevAI`
- **Môi trường vận hành:** PyTorch CUDA 12.1 / Python 3.10+
