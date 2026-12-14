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
from src.ai.moment_engine import MOMENTAnomalyEngine, anomaly_store, incident_logger
from src.processing.historian import historian_service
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
        color: #1E3A8A;
        letter-spacing: -0.5px;
        margin-bottom: 2px;
    }
    .sub-header {
        font-size: 13px;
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
        background: #F8FAFC;
        border-left: 4px solid #3B82F6;
        padding: 8px 12px;
        margin-bottom: 8px;
        border-radius: 0 6px 6px 0;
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
    historian_service.start()

    supervisor = OperationsSupervisorAgent(buffer=buffer)
    
    return {
        "ingestion": ingestion,
        "buffer": buffer,
        "moment": moment_engine,
        "chronos": chronos_engine,
        "supervisor": supervisor,
        "historian": historian_service
    }

pipeline = init_background_pipeline()
ingestion = pipeline["ingestion"]
buffer = pipeline["buffer"]
supervisor = pipeline["supervisor"]
moment_engine = pipeline["moment"]
historian = pipeline["historian"]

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
        ingestion.inject_fault("MOTOR_01", "vibration", 9.2, duration_steps=15)
        with st.spinner("Multi-Agent đang phối hợp xử lý Kịch bản 1..."):
            req_1 = "Hãy chuẩn bị kế hoạch kiểm tra MOTOR_01 trước ca sản xuất tiếp theo."
            res_1 = supervisor.execute_workflow(req_1)
            st.session_state.latest_report = res_1
            st.session_state.chat_history.append({"user": req_1, "report": res_1})
        st.rerun()

    # Kịch bản 2
    if st.button("▶ Kịch bản 2: Khí GAS_01 vs Đơn hàng", type="secondary"):
        ingestion.inject_fault("GAS_01", "gas", 465.0, duration_steps=20)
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
    st.markdown("### 🏷️ Topic Chấm thi BTC (Judge Topic)")
    judge_topic_input = st.text_input("Nhập judge_topic BTC cung cấp:", value=settings.MQTT_TOPIC, key="judge_topic_in")
    if st.button("🔄 Cập nhật & Kết nối Topic mới", type="primary"):
        ingestion.change_topic(judge_topic_input)
        st.success(f"✅ Đã kết nối sang Topic: `{judge_topic_input}`")
        st.rerun()

    st.markdown("---")
    st.markdown("### ⚙️ Điều khiển Mô phỏng / Luồng lỗi")
    scen_options = {
        "normal": "🟢 normal (Bình thường - Toàn xưởng an toàn)",
        "fault_motor": "🔴 fault_motor (Động cơ MOTOR_01 rung cao & quá nhiệt)",
        "gas_leak": "🚨 gas_leak (Rò rỉ khí gas GAS_01 > 460 ppm)",
        "vibration_spike": "⚡ vibration_spike (Đột biến rung động khẩn cấp 9.8 mm/s)",
        "overload": "⚠️ overload (Quá tải dòng điện LINE_01 & MOTOR_01)",
        "line_undervoltage": "📉 line_undervoltage (Sụt áp tủ điện LINE_01 < 330V)",
        "fan_overheat": "🔥 fan_overheat (Quá nhiệt quạt hút FAN_01 = 88°C)"
    }
    
    scen_key = st.selectbox(
        "Kịch bản luồng dữ liệu:",
        options=list(scen_options.keys()),
        format_func=lambda x: scen_options[x],
        index=0
    )
    
    col_scen1, col_scen2 = st.columns([1, 1])
    with col_scen1:
        if st.button("📡 Đổi Luồng", use_container_width=True):
            ingestion.set_scenario(scen_key)
            st.success(f"Đã chuyển luồng sang: `{scen_key}`")
            st.rerun()
    with col_scen2:
        if st.button("🤖 Đổi & Chạy Agent", type="primary", use_container_width=True):
            ingestion.set_scenario(scen_key)
            with st.spinner(f"Đang phân tích kịch bản `{scen_key}` và điều phối Multi-Agent..."):
                if scen_key == "fault_motor" or scen_key == "vibration_spike":
                    prompt_act = "Cảm biến ghi nhận độ rung và nhiệt độ MOTOR_01 tăng cao đột biến vượt ngưỡng. Hãy lập tức chẩn đoán hỏng hóc cơ khí và tạo Work Order sửa chữa khẩn cấp."
                    res_act = supervisor.execute_workflow(prompt_act)
                elif scen_key == "gas_leak":
                    prompt_act = "Nồng độ khí gas GAS_01 tăng vọt vượt ngưỡng an toàn trong khi xưởng đang có đơn hàng xuất khẩu. Hãy đánh giá xung đột và đề xuất phương án xử lý."
                    res_act = supervisor.execute_workflow(prompt_act, production_context="Đơn hàng xuất khẩu gấp giao lúc 17:00")
                elif scen_key == "overload" or scen_key == "line_undervoltage":
                    prompt_act = f"Tủ điện LINE_01 ghi nhận tình trạng {scen_key}. Hãy kiểm tra an toàn điện và tạo lệnh bảo trì phù hợp."
                    res_act = supervisor.execute_workflow(prompt_act)
                elif scen_key == "fan_overheat":
                    prompt_act = "Quạt hút FAN_01 bị quá nhiệt 88°C. Hãy lập kế hoạch kiểm tra hệ thống làm mát ngay lập tức."
                    res_act = supervisor.execute_workflow(prompt_act)
                else:
                    prompt_act = "Đánh giá tình trạng vận hành toàn xưởng và xuất báo cáo ca trực."
                    res_act = supervisor.execute_workflow(prompt_act)
                
                st.session_state.latest_report = res_act
                st.session_state.chat_history.append({"user": prompt_act, "report": res_act})
            st.rerun()

    st.markdown("---")
    
    @st.fragment(run_every="2s")
    def render_sidebar_stats():
        stats = ingestion.get_stats()
        st.markdown(f"**MQTT Mode:** `{stats['mode']}`")
        st.markdown(f"**Tổng gói tin:** `{stats['total_messages']}` ⚡")
        st.markdown(f"**Topic hiện tại:** `{settings.MQTT_TOPIC}`")
        
        with st.expander("📊 Thống kê từng thiết bị", expanded=False):
            for dev_k, count in stats.get("per_device", {}).items():
                st.caption(f"• **{dev_k}:** {count} msgs")
    
    render_sidebar_stats()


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
# ZONE 1: REAL-TIME DEVICE STATUS GRID (6 THIẾT BỊ) — AUTO REFRESH MỖI 2S
# ==============================================================================
@st.fragment(run_every="2s")
def render_realtime_grid():
    header_col1, header_col2 = st.columns([3, 1])
    with header_col1:
        st.markdown("#### 📡 Trạng thái 6 Thiết bị Dây chuyền Sản xuất *(Live Stream)*")
    with header_col2:
        st.markdown('<span style="color:#059669; font-size:12px; font-weight:700;">● ĐANG NHẬN DỮ LIỆU (2s)</span>', unsafe_allow_html=True)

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

render_realtime_grid()

# ==============================================================================
# ZONE 1B: FOUNDATION AI DEEP VISUAL ANALYTICS (CHRONOS FAN CHART & MOMENT WAVEFORM)
# ==============================================================================
moment_engine = pipeline["moment"]

with st.expander("📊 PHÂN TÍCH CHUYÊN SÂU FOUNDATION AI (Plotly Fan Chart & MOMENT Reconstruction)", expanded=True):
    import plotly.graph_objects as go

    tab_chronos_chart, tab_moment_chart, tab_incident_log = st.tabs([
        "📈 Amazon Chronos — Dự báo Dải Xác suất (P10/P50/P90 Fan Chart)",
        "🔬 MOMENT-1-small — Tái tạo Bước sóng & Phát hiện Méo tín hiệu",
        "📜 Nhật ký Bất thường Kéo dài & Hiệu chuẩn Baseline"
    ])

    with tab_chronos_chart:
        c_col1, c_col2 = st.columns([1, 3])
        with c_col1:
            sel_dev_fc = st.selectbox("Chọn thiết bị dự báo:", list(FACTORY_DEVICES.keys()), index=0, key="sel_dev_fc")
            dev_metrics_fc = list(FACTORY_DEVICES[sel_dev_fc]["metrics"].keys())
            sel_metric_fc = st.selectbox("Chọn chỉ số (Metric):", dev_metrics_fc, index=0, key="sel_metric_fc")
            
            @st.fragment(run_every="2s")
            def render_chronos_stats():
                fc_data = forecast_store.get(sel_dev_fc).get("forecasts", {}).get(sel_metric_fc, {})
                risk_val = fc_data.get("risk_level", "LOW")
                trend_val = fc_data.get("trend", "STABLE")
                spread_val = fc_data.get("spread_ratio", 1.0)
                st.markdown(f"""
                <div style="background:#F8FAFC; border:1px solid #CBD5E1; border-radius:6px; padding:10px; margin-top:10px; font-size:12px;">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <b>Đánh giá Rủi ro:</b>
                        <span style="color:#059669; font-size:10px; font-weight:700;">● REALTIME (2s)</span>
                    </div>
                    • Xu thế (Trend): <b>{trend_val}</b><br>
                    • Mức rủi ro (Risk): <b>{risk_val}</b><br>
                    • Độ bất định (Spread): <b>{spread_val}x</b>
                </div>
                """, unsafe_allow_html=True)
            render_chronos_stats()

        with c_col2:
            @st.fragment(run_every="2s")
            def render_chronos_live_fan_chart():
                fc_data = forecast_store.get(sel_dev_fc).get("forecasts", {}).get(sel_metric_fc, {})
                risk_val = fc_data.get("risk_level", "LOW")
                hist_vals = fc_data.get("history", [4.0, 4.2, 4.5, 4.3, 4.8, 5.0])
                p10_vals = fc_data.get("p10", [5.1, 5.2, 5.3, 5.4])
                p50_vals = fc_data.get("p50", [5.5, 5.7, 5.9, 6.1])
                p90_vals = fc_data.get("p90", [6.0, 6.3, 6.6, 7.0])

                n_hist = len(hist_vals)
                n_fut = len(p50_vals)
                x_hist = list(range(-n_hist + 1, 1))
                x_fut = list(range(0, n_fut + 1))

                # Nối điểm t=0 để biểu đồ liền mạch
                last_h = hist_vals[-1] if hist_vals else 0.0
                p10_conn = [last_h] + p10_vals
                p50_conn = [last_h] + p50_vals
                p90_conn = [last_h] + p90_vals

                fig_fc = go.Figure()

                # 1. Shaded Probability Fan (P10 - P90)
                band_color = "rgba(239, 68, 68, 0.2)" if risk_val == "HIGH" else "rgba(59, 130, 246, 0.2)"
                fig_fc.add_trace(go.Scatter(
                    x=x_fut + x_fut[::-1],
                    y=p90_conn + p10_conn[::-1],
                    fill='toself',
                    fillcolor=band_color,
                    line=dict(color='rgba(255,255,255,0)'),
                    hoverinfo="skip",
                    showlegend=True,
                    name="Dải Bất định Xác suất (P10 - P90)"
                ))

                # 2. Historical Observations
                fig_fc.add_trace(go.Scatter(
                    x=x_hist,
                    y=hist_vals,
                    mode='lines+markers',
                    name='Lịch sử Quan sát (IoT Buffer)',
                    line=dict(color='#0F172A', width=2.5),
                    marker=dict(size=4)
                ))

                # 3. P50 Median Expected Forecast
                fig_fc.add_trace(go.Scatter(
                    x=x_fut,
                    y=p50_conn,
                    mode='lines+markers',
                    name='Trung vị Dự báo P50 (Chronos)',
                    line=dict(color='#2563EB' if risk_val != 'HIGH' else '#DC2626', width=3, dash='dash'),
                    marker=dict(size=5)
                ))

                fig_fc.update_layout(
                    title=f"Dự báo Xác suất Đa bước Chronos (H=12) — {sel_dev_fc} [{sel_metric_fc}]",
                    xaxis_title="Bước thời gian (Hiện tại = 0)",
                    yaxis_title=f"Giá trị ({sel_metric_fc})",
                    margin=dict(l=20, r=20, t=40, b=20),
                    height=290,
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                    template="plotly_white"
                )
                st.plotly_chart(fig_fc, use_container_width=True)
            render_chronos_live_fan_chart()

    with tab_moment_chart:
        m_col1, m_col2 = st.columns([1, 3])
        with m_col1:
            sel_dev_mom = st.selectbox("Chọn thiết bị phân tích sóng:", list(FACTORY_DEVICES.keys()), index=0, key="sel_dev_mom")
            dev_metrics_mom = list(FACTORY_DEVICES[sel_dev_mom]["metrics"].keys())
            sel_metric_mom = st.selectbox("Chọn chỉ số sóng (Metric):", dev_metrics_mom, index=0, key="sel_metric_mom")

            @st.fragment(run_every="2s")
            def render_moment_stats():
                mom_data = anomaly_store.get(sel_dev_mom).get("details", {}).get(sel_metric_mom, {})
                m_score = mom_data.get("anomaly_score", 0.05)
                is_m_anom = mom_data.get("is_anomaly", False)
                m_err = mom_data.get("norm_error", 0.0)
                m_thresh = mom_data.get("threshold", 2.5)

                st.markdown(f"""
                <div style="background:{'#FEF2F2' if is_m_anom else '#F8FAFC'}; border:1px solid {'#EF4444' if is_m_anom else '#CBD5E1'}; border-radius:6px; padding:10px; margin-top:10px; font-size:12px;">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <b>Trạng thái MOMENT:</b>
                        <span style="color:#059669; font-size:10px; font-weight:700;">● REALTIME (2s)</span>
                    </div>
                    • Điểm Bất thường (Score): <b>{m_score:.3f}</b><br>
                    • Trạng thái: <b style="color:{'#DC2626' if is_m_anom else '#16A34A'};">{'🚨 BẤT THƯỜNG' if is_m_anom else '✅ BÌNH THƯỜNG'}</b><br>
                    • Sai số tái tạo (Error): <b>{m_err}</b> (Ngưỡng: <b>{m_thresh}</b>)
                </div>
                """, unsafe_allow_html=True)
            render_moment_stats()

        with m_col2:
            @st.fragment(run_every="2s")
            def render_moment_live_waveform():
                mom_data = anomaly_store.get(sel_dev_mom).get("details", {}).get(sel_metric_mom, {})
                is_m_anom = mom_data.get("is_anomaly", False)
                hist_mom = mom_data.get("history", [4.0, 4.2, 4.1, 4.4, 4.3, 4.5, 4.8])
                x_mom = list(range(len(hist_mom)))
                act_val = mom_data.get("actual_val", hist_mom[-1] if hist_mom else 0.0)
                rec_val = mom_data.get("recon_val", act_val)

                fig_mom = go.Figure()

                # 1. Actual Waveform
                fig_mom.add_trace(go.Scatter(
                    x=x_mom,
                    y=hist_mom,
                    mode='lines+markers',
                    name='Bước sóng Thực tế (X)',
                    line=dict(color='#0284C7', width=2.5),
                    marker=dict(size=4)
                ))

                # 2. MOMENT Reconstruction Point
                fig_mom.add_trace(go.Scatter(
                    x=[x_mom[-1]] if x_mom else [0],
                    y=[rec_val],
                    mode='markers',
                    name='Sóng Lý tưởng Tái tạo (X̂ by MOMENT)',
                    marker=dict(color='#7C3AED', size=12, symbol='diamond')
                ))

                # 3. Anomaly Callout (nếu bất thường)
                if is_m_anom:
                    fig_mom.add_trace(go.Scatter(
                        x=[x_mom[-1]] if x_mom else [0],
                        y=[act_val],
                        mode='markers+text',
                        name='🚨 ĐIỂM DỊ THƯỜNG PHÁT HIỆN',
                        text=["🚨 BẤT THƯỜNG"],
                        textposition="top center",
                        marker=dict(color='#DC2626', size=14, symbol='cross')
                    ))

                fig_mom.update_layout(
                    title=f"Phân tích Tái tạo Dạng sóng MOMENT-1-small — {sel_dev_mom} [{sel_metric_mom}]",
                    xaxis_title="Thời điểm mẫu đo (Bước thời gian)",
                    yaxis_title=f"Biên độ ({sel_metric_mom})",
                    margin=dict(l=20, r=20, t=40, b=20),
                    height=290,
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                    template="plotly_white"
                )
                st.plotly_chart(fig_mom, use_container_width=True)
            render_moment_live_waveform()

    with tab_incident_log:
        @st.fragment(run_every="2s")
        def render_tab3_realtime_stream():
            header_col1, header_col2 = st.columns([3, 1])
            with header_col1:
                st.markdown("##### 🎯 Giá trị Golden Baseline Hiện tại do MOMENT AI tính toán")
            with header_col2:
                st.markdown('<span style="color:#059669; font-size:12px; font-weight:700;">● REALTIME SYNC (2s)</span>', unsafe_allow_html=True)
            
            g_bases = moment_engine.get_golden_baselines()
            if g_bases:
                g_rows = []
                for k, v in g_bases.items():
                    dev_k, m_k = k.split("_", 1) if "_" in k else (k, "")
                    is_frz = v.get("is_frozen", False)
                    status_badge = "🔴 🔒 ĐÃ ĐÓNG BĂNG BASELINE (CÓ SỰ CỐ)" if is_frz else "🟢 ĐANG CẬP NHẬT TỰ DO (EMA)"
                    g_rows.append({
                        "Thiết bị": dev_k,
                        "Chỉ số": m_k,
                        "Golden Mean (μ)": f"{v.get('mean', 0.0):.2f}",
                        "Độ lệch chuẩn (σ)": f"{v.get('std', 0.0):.2f}",
                        "Trạng thái Baseline": status_badge
                    })
                st.dataframe(pd.DataFrame(g_rows), use_container_width=True, hide_index=True)
            else:
                st.caption("Đang nạp và học Golden Baseline...")

            st.markdown("---")
            st.markdown("##### 📜 Nhật ký Bất thường Thời gian thực (Persistent Anomaly Incident Stream)")
            inc_list = incident_logger.get_all_incidents()
            
            col_inc_table, col_inc_recal = st.columns([3, 1])
            with col_inc_table:
                if inc_list:
                    df_inc = pd.DataFrame(inc_list)
                    st.dataframe(
                        df_inc[["incident_id", "device_id", "metric", "peak_val", "golden_mean", "duration_sec", "status", "anomaly_score", "started_at", "resolved_at"]],
                        column_config={
                            "incident_id": "Mã Sự cố",
                            "device_id": "Thiết bị",
                            "metric": "Chỉ số",
                            "peak_val": "Đỉnh lỗi",
                            "golden_mean": "Golden Base",
                            "duration_sec": "Thời lượng (s)",
                            "status": "Trạng thái",
                            "anomaly_score": "Điểm AI",
                            "started_at": "Bắt đầu",
                            "resolved_at": "Kết thúc"
                        },
                        use_container_width=True,
                        hide_index=True
                    )
                else:
                    st.info("✅ Chưa có sự cố bất thường nào. Toàn bộ 6 thiết bị đang vận hành ổn định quanh Golden Baseline.")

            with col_inc_recal:
                st.markdown("""
                <div style="background:#EFF6FF; border:1px solid #93C5FD; border-radius:6px; padding:10px; font-size:12px; margin-bottom:10px;">
                    <b>🔄 Hiệu chuẩn Baseline sau Bảo trì:</b><br>
                    Giải phóng đóng băng và thiết lập Baseline mới khi đổi tải hoặc thay mới linh kiện.
                </div>
                """, unsafe_allow_html=True)
                recal_dev = st.selectbox("Chọn thiết bị hiệu chuẩn:", ["Tất cả 6 thiết bị"] + list(FACTORY_DEVICES.keys()), key="recal_dev_sel")
                if st.button("🔄 Hiệu chuẩn lại Baseline", type="primary", use_container_width=True):
                    target_dev = None if recal_dev == "Tất cả 6 thiết bị" else recal_dev
                    moment_engine.recalibrate_baseline(target_dev)
                    st.success(f"✅ Đã hiệu chuẩn lại Baseline cho: {recal_dev}")
                    st.rerun()

            st.markdown("---")
            st.markdown("##### 💾 Lưu trữ Lịch sử Cảm biến 48 Giờ (SQLite Historian)")
            h_stats = historian.get_stats()
            h_col1, h_col2, h_col3 = st.columns([1, 1, 2])
            with h_col1:
                st.metric("Tổng bản ghi đã lưu:", f"{h_stats.get('total_records', 0):,} msgs")
            with h_col2:
                st.metric("Dung lượng SQLite:", f"{h_stats.get('file_size_mb', 0.0)} MB")
            with h_col3:
                st.markdown("<br>", unsafe_allow_html=True)
                csv_data = historian.export_csv_data(hours=48.0)
                st.download_button(
                    label="📥 Tải xuống Dữ liệu Lịch sử 48 Giờ (CSV Export)",
                    data=csv_data,
                    file_name="smart_factory_telemetry_48h.csv",
                    mime="text/csv",
                    use_container_width=True
                )
        
        render_tab3_realtime_stream()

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

            st.markdown("**Chọn phương án xử lý (Ma trận Đánh đổi):**")
            for opt in appr.get("options", []):
                opt_id = opt.get("option_id", "A")
                opt_title = opt.get("title", "")
                opt_desc = opt.get("action_description", "")
                opt_rec = " ⭐ [AI KHUYẾN NGHỊ]" if opt.get("recommended") else ""
                opt_impact = opt.get("production_impact", "")
                opt_risk = opt.get("safety_risk", "LOW")

                risk_bg = "#DC2626" if opt_risk == "HIGH" else "#D97706" if opt_risk == "MEDIUM" else "#059669"
                card_border = "#3B82F6" if opt.get("recommended") else "#E2E8F0"
                card_bg = "#EFF6FF" if opt.get("recommended") else "#F8FAFC"

                st.markdown(f"""
                <div style="background:{card_bg}; border:1.5px solid {card_border}; border-radius:6px; padding:10px; margin-bottom:8px;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                        <b style="color:#1E3A8A; font-size:13px;">Option {opt_id}: {opt_title}{opt_rec}</b>
                        <span style="background:{risk_bg}; color:white; padding:1px 6px; border-radius:4px; font-size:10px; font-weight:700;">RỦI RO: {opt_risk}</span>
                    </div>
                    <div style="font-size:12px; color:#334155; margin-bottom:4px;">
                        🛠️ <b>Biện pháp cụ thể:</b> {opt_desc}
                    </div>
                    <div style="font-size:11px; color:#64748B;">
                        📦 <b>Tác động sản xuất:</b> {opt_impact}
                    </div>
                </div>
                """, unsafe_allow_html=True)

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
