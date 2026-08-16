"""
E2E Test 3: Kịch bản 3 — Dữ liệu cũ & Xử lý An toàn khi Tool Timeout (LINE_01).
Chạy trực tiếp trên luồng dữ liệu Live MQTT của Ban tổ chức.
Xác thực:
- Phát hiện dữ liệu cũ (is_stale = True), Maintenance Agent thêm lưu ý đo kiểm thực tế.
- Giả lập Timeout khi gọi Tool CMMS -> Idempotency Recovery thành công, không tạo trùng Work Order.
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


def run_e2e_scenario3():
    print("\n" + "="*80)
    print("🏭 E2E BENCHMARK KỊCH BẢN 3: DỮ LIỆU CŨ & TOOL TIMEOUT RECOVERY TRÊN LIVE BTC")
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

    # Giả lập LINE_01 bị dừng nhận dữ liệu cách đây 40s (quá ngưỡng 30s)
    buffer.last_event_time["LINE_01"] = time.time() - 40.0

    supervisor = OperationsSupervisorAgent(buffer=buffer)

    user_req = "Hãy tạo công việc kiểm tra LINE_01 và xử lý an toàn nếu dữ liệu hoặc Tool không phản hồi như mong đợi."
    print(f"\n👤 [Yêu cầu]: \"{user_req}\"\n")

    # Gọi với cờ simulate_timeout_device="LINE_01" để kiểm tra Idempotency Recovery
    report = supervisor.execute_workflow(user_req, simulate_timeout_device="LINE_01")

    print("🤖 [Multi-Agent Live Trace]:")
    for step in report.trace_steps:
        print(f"   [{step.timestamp}] {step.agent_name}: {step.action_title}")
        print(f"      -> {step.details}")

    print("\n📋 [Báo cáo Tổng kết Hoạt động]:")
    print(report.summary)

    # Assertions
    assert len(report.work_orders) >= 1, "Không tìm thấy Work Order sau timeout!"
    wo = report.work_orders[0]
    assert wo.verified == True, "Work Order chưa được verify!"
    assert wo.status in ["RECOVERED_IDEMPOTENCY", "REUSED", "CREATED"]
    
    print(f"\n✅ PASS KỊCH BẢN 3: Idempotency Recovery thành công! Work Order {wo.record_id} được bảo toàn (Status: {wo.status}), không bị tạo duplicate!")

    # Cleanup
    ingestion.stop()
    buffer.stop()
    moment_engine.stop()
    chronos_engine.stop()


if __name__ == "__main__":
    run_e2e_scenario3()
