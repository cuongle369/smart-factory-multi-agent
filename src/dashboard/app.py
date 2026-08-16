"""
Smart Factory Control Room Dashboard — Streamlit Application (Port 8503).
Thiết kế chuyên biệt cho phòng điều hành nhà máy:
Zone 1: Real-time Device Grid (Status, Telemetry, MOMENT Anomaly Score, Chronos Trend, Freshness)
Zone 2: Multi-Agent Collaboration Live Workspace (3 Nút Demo 1-Click, Chat tự nhiên, Step-by-Step Handoff Trace)
Zone 3: Pending Approvals Hub (Human-in-the-loop: Phê duyệt / Từ chối cho Quản lý ca)
Zone 4: Active Work Orders, Incidents & Immutable Audit Trail
"""
import sys
import os
import time
import queue

# Thêm path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from src.common.config import settings, FACTORY_DEVICES
from src.ingestion.mqtt_client import FactoryMQTTIngestionService
from src.processing.buffer import FactoryStreamBuffer
from src.ai.moment_engine import MOMENTAnomalyEngine, anomaly_store
from src.ai.chronos_engine import ChronosForecastEngine, forecast_store
from src.tools.cmms_api import cmms_client
from src.tools.incident_api import incident_client
from src.tools.approval_api import approval_client
from src.agents.supervisor_agent import OperationsSupervisorAgent

st.set_page_config(
    page_title="SEAL Hackathon - Smart Factory Multi-Agent",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS cho phong cách Control Room hiện đại
st.markdown("""
<style>
    .main-header {
        font-size: 24px;
        font-weight: 800;
        color: #1E293B;
        padding-bottom: 5px;
    }
    .sub-header {
        font-size: 14px;
        color: #64748B;
        margin-bottom: 15px;
    }
    .metric-card {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 12px;
        margin-bottom: 10px;
    }
    .agent-step {
        background-color: #FFFFFF;
        border-left: 4px solid #3B82F6;
        border-radius: 4px;
        padding: 8px 12px;
        margin-bottom: 8px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .stButton>button {
        width: 100%;
        border-radius: 6px;
        font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)


# ==============================================================================
# SINGLETON BACKGROUND SERVICES KHỞI TẠO (Cached qua Session State)
# ==============================================================================
@st.cache_resource
def init_background_pipeline():
    raw_q = queue.Queue()
    feat_q = queue.Queue()
    
    ingestion = FactoryMQTTIngestionService(raw_queue=raw_q)
    buffer = FactoryStreamBuffer(raw_queue=raw_q, feature_queue=feat_q)
    
    moment_engine = MOMENTAnomalyEngine(buffer_service=buffer)
    chronos_engine = ChronosForecastEngine(buffer_service=buffer)

    ingestion.start()
    buffer.start()
    moment_engine.start()
    chronos_engine.start()

    supervisor = OperationsSupervisorAgent(buffer=buffer)
    
    return {
        "ingestion": ingestion,
        "buffer": buffer,
        "moment": moment_engine,
        "chronos": chronos_engine,
        "supervisor": supervisor
    }

pipeline = init_background_pipeline()
ingestion = pipeline["ingestion"]
buffer = pipeline["buffer"]
supervisor = pipeline["supervisor"]

# Session State
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "latest_report" not in st.session_state:
    st.session_state.latest_report = None


# ==============================================================================
# SIDEBAR: KỊCH BẢN DEMO 1-CLICK & MQTT CONTROLS
# ==============================================================================
with st.sidebar:
    st.markdown("### 🎯 Kịch bản Demo BTC (1-Click)")
    st.caption("Chạy tự động các kịch bản chuẩn đánh giá của BTC:")

    # Kịch bản 1
    if st.button("▶ Kịch bản 1: Kiểm tra MOTOR_01", type="secondary"):
        ingestion.inject_fault("MOTOR_01", "vibration", 3.2, duration_steps=15)
        with st.spinner("Multi-Agent đang phối hợp xử lý Kịch bản 1..."):
            req_1 = "Hãy chuẩn bị kế hoạch kiểm tra MOTOR_01 trước ca sản xuất tiếp theo."
            res_1 = supervisor.execute_workflow(req_1)
            st.session_state.latest_report = res_1
            st.session_state.chat_history.append({"user": req_1, "report": res_1})
        st.rerun()

    # Kịch bản 2
    if st.button("▶ Kịch bản 2: Khí GAS_01 vs Đơn hàng", type="secondary"):
        ingestion.inject_fault("GAS_01", "gas", 195.0, duration_steps=20)
        with st.spinner("Multi-Agent đang đánh giá xung đột An toàn vs Sản xuất..."):
            req_2 = "Dữ liệu GAS_01 đang thay đổi trong khi có đơn hàng gấp. Hãy đánh giá và đề xuất phương án vận hành."
            res_2 = supervisor.execute_workflow(req_2, production_context="Đơn hàng gấp xuất khẩu cần hoàn tất lúc 10:00")
            st.session_state.latest_report = res_2
            st.session_state.chat_history.append({"user": req_2, "report": res_2})
        st.rerun()

    # Kịch bản 3
    if st.button("▶ Kịch bản 3: Timeout & Dữ liệu cũ LINE_01", type="secondary"):
        with st.spinner("Multi-Agent đang xử lý an toàn và phục hồi Idempotency..."):
            req_3 = "Hãy tạo công việc kiểm tra LINE_01 và xử lý an toàn nếu dữ liệu hoặc Tool không phản hồi như mong đợi."
            res_3 = supervisor.execute_workflow(req_3, simulate_timeout_device="LINE_01")
            st.session_state.latest_report = res_3
            st.session_state.chat_history.append({"user": req_3, "report": res_3})
        st.rerun()

    st.markdown("---")
    st.markdown("### ⚙️ Điều khiển Mô phỏng / MQTT")
    scen_choice = st.selectbox(
        "Kịch bản luồng dữ liệu:",
        ["normal", "fault_motor", "gas_leak", "overload", "line_undervoltage"],
        index=0
    )
    if st.button("Áp dụng kịch bản dữ liệu"):
        ingestion.set_scenario(scen_choice)
        st.success(f"Đã chuyển luồng dữ liệu sang: {scen_choice}")

    st.markdown("---")
    stats = ingestion.get_stats()
    st.markdown(f"**MQTT Mode:** `{stats['mode']}`")
    st.markdown(f"**Tổng gói tin:** `{stats['total_messages']}`")
    st.markdown(f"**Topic:** `{settings.MQTT_TOPIC}`")


# ==============================================================================
# MAIN PAGE: HEADER
# ==============================================================================
col_title, col_status = st.columns([3, 1])
with col_title:
    st.markdown('<div class="main-header">🏭 SMART FACTORY CONTROL ROOM</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Multi-Agent Industrial Operations & Maintenance Coordination | SEAL Hackathon 2026</div>', unsafe_allow_html=True)

with col_status:
    st.markdown(f"""
    <div style="background:#ECFDF5; border:1px solid #10B981; border-radius:6px; padding:6px 12px; text-align:center;">
        <span style="color:#059669; font-weight:700;">🟢 HỆ THỐNG TRỰC TUYẾN</span><br>
        <span style="color:#065F46; font-size:11px;">MOMENT + Chronos trên CUDA</span>
    </div>
    """, unsafe_allow_html=True)


# ==============================================================================
# ZONE 1: REAL-TIME DEVICE STATUS GRID (6 THIẾT BỊ)
# ==============================================================================
st.markdown("#### 📡 Trạng thái 6 Thiết bị Dây chuyền Sản xuất")

dev_cols = st.columns(6)
all_snaps = buffer.get_all_snapshots()
all_anoms = anomaly_store.get_all()
all_forecasts = forecast_store.get_all()

for idx, (dev_code, dev_spec) in enumerate(FACTORY_DEVICES.items()):
    snap = all_snaps.get(dev_code)
    anom = all_anoms.get(dev_code, {})
    fc = all_forecasts.get(dev_code, {})

    with dev_cols[idx]:
        is_anom = anom.get("is_anomaly", False)
        anom_score = anom.get("anomaly_score", 0.05)
        risk_lvl = fc.get("risk_level", "LOW")
        is_stale = snap.is_stale if snap else False

        # Card Border Color
        border_col = "#EF4444" if is_anom else "#F59E0B" if risk_lvl == "HIGH" else "#E2E8F0"
        bg_col = "#FEF2F2" if is_anom else "#FFFFFF"

        metrics_html = []
        if snap and snap.latest_metrics:
            for m_k, m_v in snap.latest_metrics.items():
                unit = dev_spec["metrics"].get(m_k, {}).get("unit", "")
                disp = dev_spec["metrics"].get(m_k, {}).get("display", m_k)
                metrics_html.append(f"<b>{disp}:</b> {m_v:.1f} {unit}")
        metrics_str = "<br>".join(metrics_html) if metrics_html else "Đang nhận dữ liệu..."

        freshness_badge = '<span style="color:#DC2626; font-size:10px;">⚠️ CŨ</span>' if is_stale else '<span style="color:#16A34A; font-size:10px;">✅ FRESH</span>'
        anom_badge = f'<span style="background:{"#EF4444" if is_anom else "#10B981"}; color:white; padding:1px 5px; border-radius:3px; font-size:10px;">AI: {anom_score:.2f}</span>'

        st.markdown(f"""
        <div style="background:{bg_col}; border:2px solid {border_col}; border-radius:8px; padding:8px; height:150px; font-size:12px;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                <b>{dev_code}</b>
                {freshness_badge}
            </div>
            <div style="color:#64748B; font-size:11px; margin-bottom:4px;">{dev_spec['name']}</div>
            <div style="margin-bottom:6px;">{metrics_str}</div>
            <div style="display:flex; justify-content:space-between; align-items:center;">
                {anom_badge}
                <span style="font-size:10px; color:#6B7280;">Dự báo: <b>{risk_lvl}</b></span>
            </div>
        </div>
        """, unsafe_allow_html=True)

st.markdown("---")


# ==============================================================================
# ZONE 2 & 3: MULTI-AGENT WORKSPACE & HUMAN APPROVALS HUB
# ==============================================================================
col_left, col_right = st.columns([3, 2])

with col_left:
    st.markdown("#### 🤖 Trung tâm Phối hợp Multi-Agent AI")

    # User Command Input
    user_input = st.text_input("💬 Nhập chỉ đạo vận hành hoặc yêu cầu bảo trì:", placeholder="Ví dụ: Kiểm tra MOTOR_01 trước ca sáng...")
    if st.button("🚀 Gửi chỉ đạo đến Multi-Agent", type="primary") and user_input:
        with st.spinner("Các Agent đang trao đổi, phân công và gọi Tool..."):
            rep = supervisor.execute_workflow(user_input)
            st.session_state.latest_report = rep
            st.session_state.chat_history.append({"user": user_input, "report": rep})
        st.rerun()

    # Hiển thị Live Trace Handoff của Report mới nhất
    latest_rep = st.session_state.latest_report
    if latest_rep:
        st.markdown("##### 📜 Tiến trình Điều phối & Handoff giữa các Agent:")
        for step in latest_rep.trace_steps:
            st.markdown(f"""
            <div class="agent-step">
                <div style="display:flex; justify-content:space-between;">
                    <b style="color:#1E3A8A;">{step.agent_name}</b>
                    <span style="color:#94A3B8; font-size:11px;">{step.timestamp}</span>
                </div>
                <div style="font-size:13px; font-weight:600; color:#334155; margin-top:2px;">{step.action_title}</div>
                <div style="font-size:12px; color:#475569; margin-top:2px;">{step.details}</div>
            </div>
            """, unsafe_allow_html=True)

        st.markdown("##### 📋 Báo cáo Tổng hợp (Operations Summary):")
        st.info(latest_rep.summary)


with col_right:
    # ── ZONE 3: PENDING APPROVALS HUB (HUMAN-IN-THE-LOOP) ──────────────────────
    st.markdown("#### 👤 Hàng đợi Phê duyệt của Quản lý ca (Human-in-the-loop)")
    pending_list = approval_client.get_pending_approvals()

    if not pending_list:
        st.success("✅ Không có yêu cầu nào đang chờ phê duyệt.")
    else:
        for appr in pending_list:
            st.markdown(f"""
            <div style="background:#FFFBEB; border:1px solid #F59E0B; border-radius:6px; padding:10px; margin-bottom:10px;">
                <div style="display:flex; justify-content:space-between;">
                    <b style="color:#92400E;">⚠️ {appr['title']}</b>
                    <span style="background:#DC2626; color:white; padding:1px 6px; border-radius:4px; font-size:11px;">{appr['urgency']}</span>
                </div>
                <div style="font-size:12px; color:#78350F; margin:5px 0;">{appr['summary']}</div>
            </div>
            """, unsafe_allow_html=True)

            st.markdown("**Chọn phương án xử lý:**")
            for opt in appr.get("options", []):
                opt_id = opt.get("option_id", "A")
                opt_title = opt.get("title", "")
                opt_rec = " ⭐ [KHUYẾN NGHỊ]" if opt.get("recommended") else ""
                opt_impact = opt.get("production_impact", "")
                opt_risk = opt.get("safety_risk", "")

                st.markdown(f"- **Option {opt_id}**: {opt_title}{opt_rec} | Sản xuất: *{opt_impact}* | An toàn: *{opt_risk}*")

                col_btn1, col_btn2 = st.columns([1, 1])
                with col_btn1:
                    if st.button(f"✅ DUYỆT Option {opt_id}", key=f"appr_{appr['id']}_{opt_id}"):
                        approval_client.resolve_approval(
                            approval_id=appr["id"],
                            decision="APPROVED",
                            selected_option=opt_id,
                            resolved_by="Trần Văn Quản Lý (Shift Manager)"
                        )
                        # Thực thi tiếp workflow sau khi duyệt
                        with st.spinner(f"Đang thực thi Option {opt_id}..."):
                            res_cont = supervisor.execute_workflow(
                                user_request=f"Thực thi quyết định Option {opt_id} cho sự cố {appr['title']}",
                                approved_option_id=opt_id
                            )
                            st.session_state.latest_report = res_cont
                        st.rerun()

    st.markdown("---")

    # ── ZONE 4: ACTIVE WORK ORDERS, INCIDENTS & AUDIT TRAIL ──────────────────
    st.markdown("#### 🛠️ Work Orders & Báo cáo Sự cố (CMMS Live)")
    
    tab_wo, tab_inc = st.tabs(["Lệnh Bảo trì (Work Orders)", "Sự cố An toàn (Incidents)"])

    with tab_wo:
        wos = cmms_client.list_work_orders(limit=5)
        if wos:
            for wo in wos:
                verified_tag = "✅ VERIFIED" if wo.get("verified") else "⏳ UNVERIFIED"
                st.markdown(f"""
                <div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:6px; padding:8px; margin-bottom:6px; font-size:12px;">
                    <div style="display:flex; justify-content:space-between;">
                        <b>{wo['id']}</b> ({wo.get('device_code')})
                        <span style="color:#059669; font-weight:700;">{verified_tag}</span>
                    </div>
                    <div><b>Tiêu đề:</b> {wo.get('title')}</div>
                    <div><b>Hạng mục:</b> {', '.join(wo.get('tasks', []))}</div>
                    <div style="color:#64748B; font-size:11px;">Tạo lúc: {wo.get('created_at')} | Ưu tiên: {wo.get('priority')}</div>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.caption("Chưa có Work Order nào.")

    with tab_inc:
        incs = incident_client.list_incidents(limit=5)
        if incs:
            for inc in incs:
                st.markdown(f"""
                <div style="background:#FEF2F2; border:1px solid #F87171; border-radius:6px; padding:8px; margin-bottom:6px; font-size:12px;">
                    <div style="display:flex; justify-content:space-between;">
                        <b style="color:#DC2626;">{inc['id']}</b> ({inc.get('severity')})
                        <span style="color:#059669; font-weight:700;">{'✅ VERIFIED' if inc.get('verified') else ''}</span>
                    </div>
                    <div><b>Tiêu đề:</b> {inc.get('title')}</div>
                    <div><b>Biện pháp:</b> {inc.get('mitigation_plan')}</div>
                    <div style="color:#64748B; font-size:11px;">Người duyệt: {inc.get('approved_by')} | Trạng thái: {inc.get('status')}</div>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.caption("Chưa có sự cố nào ghi nhận.")
