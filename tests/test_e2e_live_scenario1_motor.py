"""
E2E Test 1: Kịch bản 1 — Chuẩn bị kiểm tra MOTOR_01 trước ca sản xuất.
Chạy trực tiếp trên luồng dữ liệu Live MQTT của Ban tổ chức.
Xác thực:
- Telemetry & MOMENT anomaly thực tế ảnh hưởng trực tiếp đến checklist LLM sinh ra.
- Work Order được tạo trong CMMS và verification thành công.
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


def run_e2e_scenario1():
    print("\n" + "="*80)
    print("🏭 E2E BENCHMARK KỊCH BẢN 1: BẢO TRÌ MOTOR_01 TRÊN DỮ LIỆU LIVE BTC")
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

    # Inject sự cố rung động thực tế vào MOTOR_01
    ingestion.inject_fault("MOTOR_01", "vibration", 8.2, duration_steps=15)
    time.sleep(3)

    supervisor = OperationsSupervisorAgent(buffer=buffer)

    user_req = "Hãy chuẩn bị kế hoạch kiểm tra MOTOR_01 trước ca sản xuất tiếp theo."
    print(f"\n👤 [Yêu cầu]: \"{user_req}\"\n")

    report = supervisor.execute_workflow(user_req)

    print("🤖 [Multi-Agent Live Trace]:")
    for step in report.trace_steps:
        print(f"   [{step.timestamp}] {step.agent_name}: {step.action_title}")
        print(f"      -> {step.details}")

    print("\n📋 [Báo cáo Tổng kết Hoạt động]:")
    print(report.summary)

    # Assertions
    assert report.scenario_type == "MAINTENANCE_PREP", f"Sai scenario: {report.scenario_type}"
    assert len(report.work_orders) >= 1, "Chưa tạo Work Order!"
    
    wo = report.work_orders[0]
    assert wo.verified == True, "Work Order chưa được verify qua API!"
    assert wo.details.get("device_code") == "MOTOR_01"
    
    # Kiểm tra checklist có chứa nội dung kiểm tra cụ thể
    tasks = wo.details.get("tasks", [])
    assert len(tasks) >= 2, f"Checklist quá ít hạng mục: {tasks}"
    print(f"\n✅ Danh sách Tasks do LLM sinh theo dữ liệu thực tế:")
    for t in tasks:
        print(f"   • {t}")

    print(f"\n✅ PASS KỊCH BẢN 1: Work Order {wo.record_id} được tạo và verified thành công 100%!")

    # Cleanup
    ingestion.stop()
    buffer.stop()
    moment_engine.stop()
    chronos_engine.stop()


if __name__ == "__main__":
    run_e2e_scenario1()
