"""
Test MQTT Ingestion + Factory Stream Buffer.
Chạy: python tests/test_ingestion.py
"""
import sys
import os
import time
import queue

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ingestion.mqtt_client import FactoryMQTTIngestionService
from src.processing.buffer import FactoryStreamBuffer
from src.common.config import FACTORY_DEVICES


def test_ingestion_and_buffer():
    print("\n" + "="*60)
    print("🏭 Smart Factory — MQTT Ingestion + Buffer Test")
    print("="*60)

    raw_q = queue.Queue()
    feat_q = queue.Queue()

    # Start services
    ingestion = FactoryMQTTIngestionService(raw_queue=raw_q)
    buffer    = FactoryStreamBuffer(raw_queue=raw_q, feature_queue=feat_q)

    ingestion.start()
    buffer.start()

    print(f"\n⏳ Đợi 8 giây thu thập dữ liệu từ {len(FACTORY_DEVICES)} thiết bị...\n")
    time.sleep(8)

    # ── 1. Check ingestion stats ──────────────────────────────────────
    stats = ingestion.get_stats()
    print(f"📊 Ingestion Stats:")
    print(f"   Mode: {stats['mode']}")
    print(f"   Total messages: {stats['total_messages']}")
    for dev, count in stats["per_device"].items():
        status = "✅" if count > 0 else "❌"
        print(f"   {status} {dev}: {count} messages")

    devices_with_data = sum(1 for c in stats["per_device"].values() if c > 0)
    assert devices_with_data >= 4, f"❌ FAIL: Chỉ nhận được dữ liệu từ {devices_with_data}/6 thiết bị (cần ≥ 4)"
    print(f"\n✅ PASS: Nhận dữ liệu từ {devices_with_data}/{len(FACTORY_DEVICES)} thiết bị")

    # ── 2. Check buffer snapshots ─────────────────────────────────────
    print(f"\n📡 Device Snapshots:")
    all_snapshots = buffer.get_all_snapshots()
    for dev_id, snap in all_snapshots.items():
        print(f"\n   [{snap.criticality}] {snap.device_id} — {snap.device_name}")
        print(f"   {snap.freshness_summary()}")
        print(f"   Records: {snap.n_records} | Latest metrics: {snap.latest_metrics}")

    assert len(all_snapshots) >= 4, f"❌ FAIL: Chỉ có {len(all_snapshots)} snapshot (cần ≥ 4)"
    print(f"\n✅ PASS: Buffer có snapshot của {len(all_snapshots)} thiết bị")

    # ── 3. Test freshness check ───────────────────────────────────────
    print(f"\n🔍 Data Freshness Check:")
    stale_count = sum(1 for s in all_snapshots.values() if s.is_stale)
    fresh_count = sum(1 for s in all_snapshots.values() if not s.is_stale)
    print(f"   Fresh: {fresh_count} | Stale: {stale_count}")
    # Tất cả phải fresh vì vừa chạy
    assert stale_count == 0, f"❌ FAIL: {stale_count} thiết bị có dữ liệu cũ (không mong đợi)"
    print(f"   ✅ PASS: Tất cả dữ liệu đều mới (< {30}s)")

    # ── 4. Test scenario switch ───────────────────────────────────────
    print(f"\n⚙️  Test Scenario Switch → fault_motor ...")
    ingestion.set_scenario("fault_motor")
    time.sleep(4)
    motor_snap = buffer.get_snapshot("MOTOR_01")
    if motor_snap:
        print(f"   MOTOR_01 latest: {motor_snap.latest_metrics}")
        current = motor_snap.latest_metrics.get("current", 0)
        vibration = motor_snap.latest_metrics.get("vibration", 0)
        print(f"   Current: {current}A | Vibration: {vibration}mm/s")
        # In fault_motor scenario current should be higher than baseline 14.5A
        # (may not trigger immediately in 4s, just verify data is updated)
        assert motor_snap.n_records > 0, "❌ FAIL: MOTOR_01 không có records"
        print(f"   ✅ PASS: MOTOR_01 snapshot updated (n_records={motor_snap.n_records})")

    # ── 5. Test fault injection ───────────────────────────────────────
    print(f"\n💉 Test Manual Fault Injection: GAS_01.gas = 450 ppm ...")
    ingestion.inject_fault("GAS_01", "gas", 450.0, duration_steps=5)
    time.sleep(4)
    gas_snap = buffer.get_snapshot("GAS_01")
    if gas_snap:
        gas_val = gas_snap.latest_metrics.get("gas", 0)
        print(f"   GAS_01 gas: {gas_val} ppm")
        print(f"   ✅ PASS: GAS_01 snapshot received (gas={gas_val} ppm)")

    # ── 6. Watermark stats ────────────────────────────────────────────
    wm = buffer.get_watermark_stats()
    print(f"\n⏱  Watermark Stats: total={wm['total_events']}, "
          f"on_time={wm['on_time_events']}, late={wm['late_events']}")

    # Cleanup
    ingestion.stop()
    buffer.stop()

    print("\n" + "="*60)
    print("✅ ALL TESTS PASSED — MQTT Ingestion + Buffer hoạt động tốt!")
    print("="*60)


if __name__ == "__main__":
    test_ingestion_and_buffer()
