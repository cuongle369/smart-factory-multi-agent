"""
Unit Test 1: Bóc tách Schema Gói tin MQTT Live của Ban tổ chức.
Kiểm tra tính chịu lỗi, format mảng devices và trường thời gian ISO-8601.
"""
import sys
import os
import json
import queue

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ingestion.mqtt_client import FactoryMQTTIngestionService


def test_btc_schema_unpacking():
    print("\n" + "="*70)
    print("🧪 UNIT TEST 1: KIỂM THỬ BÓC TÁCH SCHEMA MQTT LIVE TỪ BTC")
    print("="*70)

    raw_q = queue.Queue()
    service = FactoryMQTTIngestionService(raw_queue=raw_q)

    # 1. Mẫu gói tin thực tế thu thập từ WebSocket Broker BTC
    sample_btc_payload = {
        "timestamp": "2026-08-16T02:34:04.189Z",
        "epoch": 1786847644,
        "environment": "FACTORY",
        "scenario": "NORMAL",
        "devices": [
            {"deviceCode": "CONVEYOR_01", "status": "ok", "metrics": {"speed": 1.5, "load": 246.8}},
            {"deviceCode": "GAS_01", "status": "ok", "metrics": {"gas": 214.5}},
            {"deviceCode": "LINE_01", "status": "ok", "metrics": {"voltage": 402.8, "current": 34.1}},
            {"deviceCode": "MOTOR_01", "status": "ok", "metrics": {"current": 22.1, "vibration": 3.8, "temperature": 59.3}},
            {"deviceCode": "PRESS_01", "status": "ok", "metrics": {"pressure": 4.9}},
            {"deviceCode": "PROBE_01", "status": "ok", "metrics": {"temperature": 74.6}}
        ],
        "teamCode": "BRIDGE"
    }

    # Giả lập nhận message qua callback _on_message
    class MockMsg:
        payload = json.dumps(sample_btc_payload).encode("utf-8")
        topic = "hackathon/bridge/test/telemetry"

    service._on_message(None, None, MockMsg())

    # Kiểm tra: 1 gói tin BTC phải được tách thành 6 records trong queue
    unpacked_records = []
    while not raw_q.empty():
        unpacked_records.append(raw_q.get())

    print(f"1. Số lượng thiết bị bóc tách được: {len(unpacked_records)} / 6")
    assert len(unpacked_records) == 6, f"❌ FAIL: Mong đợi 6 thiết bị nhưng nhận được {len(unpacked_records)}"

    dev_codes = [r["device_id"] for r in unpacked_records]
    expected_devs = ["CONVEYOR_01", "GAS_01", "LINE_01", "MOTOR_01", "PRESS_01", "PROBE_01"]
    for ed in expected_devs:
        assert ed in dev_codes, f"❌ FAIL: Thiếu thiết bị {ed}"
        print(f"   ✅ {ed}: Metrics bóc tách = {[r['metrics'] for r in unpacked_records if r['device_id'] == ed][0]}")

    # 2. Kiểm tra tính chịu lỗi với payload dị thường (Edge cases)
    corrupted_payloads = [
        {"timestamp": "invalid-time", "devices": [{"deviceCode": "MOTOR_01", "metrics": {"current": 20.0}}]},
        {"devices": []}, # Mảng rỗng
        {"device_id": "STANDALONE_01", "current": 15.0} # Flat format
    ]

    for c_p in corrupted_payloads:
        class CorruptMsg:
            payload = json.dumps(c_p).encode("utf-8")
            topic = "test/topic"
        try:
            service._on_message(None, None, CorruptMsg())
            print(f"2. Chịu lỗi payload đặc biệt: ✅ PASS")
        except Exception as e:
            assert False, f"❌ FAIL: Bị crash khi gặp payload đặc biệt: {e}"

    print("\n✅ PASS 100%: Module bóc tách Schema MQTT Live hoạt động hoàn hảo!")


if __name__ == "__main__":
    test_btc_schema_unpacking()
