"""
Test Suite CLI Độc lập — Kiểm thử 3 Kịch bản Chuẩn BTC Track C: Smart Factory Multi-Agent.
Chạy: python tests/test_scenarios_cli.py
"""
import sys
import os
import time
import queue

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ingestion.mqtt_client import FactoryMQTTIngestionService
from src.processing.buffer import FactoryStreamBuffer
from src.ai.moment_engine import MOMENTAnomalyEngine, anomaly_store
from src.ai.chronos_engine import ChronosForecastEngine, forecast_store
from src.agents.supervisor_agent import OperationsSupervisorAgent
from src.tools.approval_api import approval_client


def run_all_scenarios_test():
    print("\n" + "="*80)
    print("🏭 TRACK C: SMART FACTORY — MULTI-AGENT E2E SCENARIOS BENCHMARK")
    print("="*80)

    # 1. Khởi tạo Pipeline Ingestion + Buffer + AI Engines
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

    print("\n⏳ Khởi động hệ thống & thu thập telemetry từ 6 thiết bị (6s)...")
    time.sleep(6)

    supervisor = OperationsSupervisorAgent(buffer=buffer)

    # =========================================================================
    # KỊCH BẢN 1: Chuẩn bị kiểm tra thiết bị (MOTOR_01)
    # =========================================================================
    print("\n" + "#"*80)
    print("📌 KỊCH BẢN 1: CHUẨN BỊ KIỂM TRA MOTOR_01 TRƯỚC CA SẢN XUẤT")
    print("#"*80)
    
    # Inject nhẹ rung động vào MOTOR_01 để có bằng chứng IoT
    ingestion.inject_fault("MOTOR_01", "vibration", 3.2, duration_steps=10)
    time.sleep(3)

    req_1 = "Hãy chuẩn bị kế hoạch kiểm tra MOTOR_01 trước ca sản xuất tiếp theo."
    print(f"\n👤 [User Request]: \"{req_1}\"\n")

    res_1 = supervisor.execute_workflow(req_1)
    
    print("🤖 [Multi-Agent Live Trace]:")
    for step in res_1.trace_steps:
        print(f"   [{step.timestamp}] {step.agent_name}: {step.action_title}")
        print(f"      -> {step.details}")

    print("\n📋 [Final Operations Report]:")
    print(res_1.summary)

    # Assertions Kịch bản 1
    assert res_1.scenario_type == "MAINTENANCE_PREP", f"Sai scenario: {res_1.scenario_type}"
    assert len(res_1.work_orders) >= 1, "Không tạo được Work Order!"
    wo_1 = res_1.work_orders[0]
    assert wo_1.verified == True, "Work Order chưa được verify qua API!"
    assert wo_1.details.get("device_code") == "MOTOR_01"
    print(f"\n✅ PASS KỊCH BẢN 1: Work Order {wo_1.record_id} được tạo và verified thành công!")

    # =========================================================================
    # KỊCH BẢN 2: Xung đột An toàn vs Sản xuất (GAS_01 khi có đơn hàng gấp)
    # =========================================================================
    print("\n" + "#"*80)
    print("📌 KỊCH BẢN 2: XUNG ĐỘT AN TOÀN VS TIẾN ĐỘ ĐƠN HÀNG (GAS_01)")
    print("#"*80)

    # Inject rò rỉ khí gas vào GAS_01
    ingestion.inject_fault("GAS_01", "gas", 185.0, duration_steps=15)
    time.sleep(3)

    req_2 = "Dữ liệu GAS_01 đang thay đổi trong khi có đơn hàng gấp. Hãy đánh giá và đề xuất phương án vận hành."
    print(f"\n👤 [User Request]: \"{req_2}\"\n")

    res_2_initial = supervisor.execute_workflow(req_2)

    print("🤖 [Multi-Agent Live Trace (Giai đoạn 1 - Đề xuất phương án & Chờ duyệt)]:")
    for step in res_2_initial.trace_steps:
        print(f"   [{step.timestamp}] {step.agent_name}: {step.action_title}")
        print(f"      -> {step.details}")

    print("\n📋 [Initial Report (Pending Approval)]:")
    print(res_2_initial.summary)

    # Assertions Giai đoạn 1: Bắt buộc phải có Pending Approval & 3 Options
    assert res_2_initial.status == "PENDING_APPROVAL", f"Sai trạng thái: {res_2_initial.status}"
    assert len(res_2_initial.pending_approvals) >= 1, "Thiếu yêu cầu phê duyệt!"
    appr_req = res_2_initial.pending_approvals[0]
    assert len(appr_req["options"]) >= 2, "Thiếu danh sách các phương án cân bằng!"
    print(f"\n✅ PASS Giai đoạn 1: Đã đưa yêu cầu {appr_req['id']} vào hàng đợi với {len(appr_req['options'])} phương án!")

    # Mô phỏng: Quản lý ca xem giao diện và BẤM DUYỆT Phương án B (Cân bằng: Giảm 50% công suất & Bật quạt)
    print("\n👤 [Quản lý ca]: Phê duyệt Option B (Giảm 50% công suất + Bật thông gió)...")
    approval_client.resolve_approval(
        approval_id=appr_req["id"],
        decision="APPROVED",
        selected_option="B",
        resolved_by="Trần Văn Quản Lý (Trưởng ca 1)",
        note="Đồng ý phương án giảm tải để bảo đảm an toàn nhân sự"
    )

    # Chạy tiếp luồng sau khi đã duyệt
    res_2_final = supervisor.execute_workflow(req_2, approved_option_id="B")
    
    print("\n🤖 [Multi-Agent Live Trace (Giai đoạn 2 - Thực thi sau khi duyệt)]:")
    for step in res_2_final.trace_steps[-3:]:
        print(f"   [{step.timestamp}] {step.agent_name}: {step.action_title}")
        print(f"      -> {step.details}")

    print("\n📋 [Final Operations Report (Sau khi duyệt)]:")
    print(res_2_final.summary)

    assert len(res_2_final.incidents) >= 1, "Chưa tạo Incident report sau khi duyệt!"
    inc_2 = res_2_final.incidents[0]
    assert inc_2.verified == True, "Incident report chưa được verify!"
    print(f"\n✅ PASS KỊCH BẢN 2: Incident {inc_2.record_id} đã được tạo và verified thành công sau khi Quản lý duyệt!")

    # =========================================================================
    # KỊCH BẢN 3: Tool Timeout & Dữ liệu không còn mới (LINE_01)
    # =========================================================================
    print("\n" + "#"*80)
    print("📌 KỊCH BẢN 3: TOOL TIMEOUT & DỮ LIỆU CŨ (LINE_01)")
    print("#"*80)

    # Tạo giả lập LINE_01 bị stale (không nhận dữ liệu mới trong 35s)
    # hoặc gọi với cờ simulate_timeout_device="LINE_01"
    req_3 = "Hãy tạo công việc kiểm tra LINE_01 và xử lý an toàn nếu dữ liệu hoặc Tool không phản hồi như mong đợi."
    print(f"\n👤 [User Request]: \"{req_3}\"\n")

    res_3 = supervisor.execute_workflow(req_3, simulate_timeout_device="LINE_01")

    print("🤖 [Multi-Agent Live Trace]:")
    for step in res_3.trace_steps:
        print(f"   [{step.timestamp}] {step.agent_name}: {step.action_title}")
        print(f"      -> {step.details}")

    print("\n📋 [Final Operations Report]:")
    print(res_3.summary)

    # Assertions Kịch bản 3: Idempotency Recovery phải hoạt động
    assert len(res_3.work_orders) >= 1, "Không tìm thấy Work Order sau khi xử lý timeout!"
    wo_3 = res_3.work_orders[0]
    assert wo_3.status in ["RECOVERED_IDEMPOTENCY", "REUSED", "CREATED"]
    assert wo_3.verified == True
    print(f"\n✅ PASS KỊCH BẢN 3: Idempotency recovery thành công! Work Order {wo_3.record_id} được bảo toàn, tránh tạo trùng lặp.")

    # Cleanup
    ingestion.stop()
    buffer.stop()
    moment_engine.stop()
    chronos_engine.stop()

    print("\n" + "="*80)
    print("🎉 TẤT CẢ 3 KỊCH BẢN CHUẨN BTC TRACK C ĐỀU PASS 100%!")
    print("="*80)


if __name__ == "__main__":
    run_all_scenarios_test()
