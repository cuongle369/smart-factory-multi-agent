"""
E2E Test 2: Kịch bản 2 — Xung đột An toàn vs Tiến độ Đơn hàng (GAS_01).
Chạy trực tiếp trên luồng dữ liệu Live MQTT của Ban tổ chức.
Xác thực:
- Phát hiện rò rỉ khí gas leo thang qua MOMENT & Chronos.
- Sinh 3 phương án lựa chọn kèm trade-off vào Hàng đợi Phê duyệt.
- Quản lý duyệt Option B -> Action Agent tạo Incident Report và Verification thành công.
"""
import sys
import os
import time
import queue

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ingestion.mqtt_client import FactoryMQTTIngestionService
from src.processing.buffer import FactoryStreamBuffer
from src.ai.moment_engine import MOMENTAnomalyEngine
from src.ai.chronos_engine import ChronosForecastEngine
from src.agents.supervisor_agent import OperationsSupervisorAgent
from src.tools.approval_api import approval_client


def run_e2e_scenario2():
    print("\n" + "="*80)
    print("🏭 E2E BENCHMARK KỊCH BẢN 2: XUNG ĐỘT AN TOÀN VS ĐƠN HÀNG TRÊN LIVE BTC")
    print("="*80)

    # 1. Khởi động Pipeline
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

    print("\n⏳ Thu thập dữ liệu live từ Broker BTC (5s)...")
    time.sleep(5)

    # Inject nồng độ khí gas leo thang vào GAS_01
    ingestion.inject_fault("GAS_01", "gas", 460.0, duration_steps=20)
    time.sleep(3)

    supervisor = OperationsSupervisorAgent(buffer=buffer)

    user_req = "Dữ liệu GAS_01 đang thay đổi trong khi có đơn hàng gấp. Hãy đánh giá và đề xuất phương án vận hành."
    print(f"\n👤 [Yêu cầu]: \"{user_req}\"\n")

    # ── GIAI ĐOẠN 1: ĐỀ XUẤT PHƯƠNG ÁN & CHỜ QUẢN LÝ DUYỆT ────────────────────
    rep_stage1 = supervisor.execute_workflow(
        user_req,
        production_context="Đơn hàng gấp 5,000 sản phẩm cần xuất xưởng lúc 11:00!"
    )

    print("🤖 [Multi-Agent Live Trace (Giai đoạn 1)]:")
    for step in rep_stage1.trace_steps:
        print(f"   [{step.timestamp}] {step.agent_name}: {step.action_title}")
        print(f"      -> {step.details}")

    assert rep_stage1.status == "PENDING_APPROVAL", f"Sai trạng thái: {rep_stage1.status}"
    assert len(rep_stage1.pending_approvals) >= 1, "Chưa đưa vào Approval Queue!"
    
    appr_req = rep_stage1.pending_approvals[0]
    options = appr_req.get("options", [])
    print(f"\n📋 Danh sách {len(options)} Phương án Cân bằng do Safety Agent đề xuất:")
    for opt in options:
        print(f"   • Option {opt.get('option_id')}: {opt.get('title')} | Sản xuất: {opt.get('production_impact')} | Mức độ Rủi ro: {opt.get('safety_risk')}")

    assert len(options) >= 2, "Thiếu phương án lựa chọn!"
    print(f"\n✅ PASS GIAI ĐOẠN 1: Đã đưa yêu cầu {appr_req['id']} vào hàng đợi phê duyệt!")

    # ── GIAI ĐOẠN 2: QUẢN LÝ CA DUYỆT OPTION B VÀ THỰC THI ────────────────────
    print("\n👤 [Quản lý ca]: Bấm duyệt Option B (Giảm tải 50% công suất & Bật quạt thông gió)...")
    approval_client.resolve_approval(
        approval_id=appr_req["id"],
        decision="APPROVED",
        selected_option="B",
        resolved_by="Trần Văn Quản Lý (Trưởng ca A)",
        note="Đồng ý giảm công suất để đảm bảo an toàn nhân sự"
    )

    rep_stage2 = supervisor.execute_workflow(user_req, approved_option_id="B")

    print("\n🤖 [Multi-Agent Live Trace (Giai đoạn 2 - Sau khi duyệt)]:")
    for step in rep_stage2.trace_steps[-3:]:
        print(f"   [{step.timestamp}] {step.agent_name}: {step.action_title}")
        print(f"      -> {step.details}")

    print("\n📋 [Báo cáo Tổng kết Hoạt động Sau Phê Duyệt]:")
    print(rep_stage2.summary)

    assert len(rep_stage2.incidents) >= 1, "Chưa tạo Incident Report!"
    inc = rep_stage2.incidents[0]
    assert inc.verified == True, "Incident chưa được verify!"
    print(f"\n✅ PASS KỊCH BẢN 2: Incident {inc.record_id} được tạo và verified thành công sau khi Quản lý duyệt!")

    # Cleanup
    ingestion.stop()
    buffer.stop()
    moment_engine.stop()
    chronos_engine.stop()


if __name__ == "__main__":
    run_e2e_scenario2()
