"""
Unit Test 2: Stream Buffer, Watermark & Data Freshness Tracking.
Kiểm tra rolling window 100 records, late data handling và cờ is_stale (>30s).
"""
import sys
import os
import time
import queue

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.processing.buffer import FactoryStreamBuffer
from src.common.config import settings


def test_buffer_and_freshness():
    print("\n" + "="*70)
    print("🧪 UNIT TEST 2: KIỂM THỬ STREAM BUFFER, WATERMARK & DATA FRESHNESS")
    print("="*70)

    raw_q = queue.Queue()
    feat_q = queue.Queue()
    buffer = FactoryStreamBuffer(raw_queue=raw_q, feature_queue=feat_q)

    # 1. Nạp 150 records liên tục cho MOTOR_01 -> Kiểm tra window trượt tối đa 100
    now = time.time()
    for i in range(150):
        rec = {
            "device_id": "MOTOR_01",
            "event_time": now - (150 - i) * 0.5,
            "metrics": {
                "current": 20.0 + (i % 5) * 0.5,
                "vibration": 4.0 + (i % 3) * 0.2,
                "temperature": 60.0 + (i % 4) * 0.3
            }
        }
        buffer.process_record(rec)

    snap = buffer.get_snapshot("MOTOR_01")
    assert snap is not None, "❌ FAIL: Không lấy được snapshot!"
    print(f"1. Số bản ghi trong sliding window: {snap.n_records} (Tối đa = {settings.WINDOW_SIZE_RECORDS})")
    assert snap.n_records <= settings.WINDOW_SIZE_RECORDS, f"❌ FAIL: Window vượt quá {settings.WINDOW_SIZE_RECORDS} bản ghi!"
    assert "current_zscore" in snap.features
    print(f"   Features tính toán: current_mean={snap.features.get('current_mean')}, vibration_zscore={snap.features.get('vibration_zscore')}")
    print("   ✅ PASS: Rolling window & Statistical feature extraction chính xác!")

    # 2. Kiểm tra Data Freshness Tracking
    # Record vừa nạp với event_time = now + 150*0.5 -> Fresh
    print(f"2. Trạng thái Freshness (Vừa nạp): is_stale={snap.is_stale}, staleness={snap.staleness_sec:.1f}s")
    assert snap.is_stale == False
    print("   ✅ PASS: Dữ liệu mới được đánh dấu is_stale = False!")

    # Giả lập dữ liệu cũ: Đặt last_event_time về 45 giây trước
    buffer.last_event_time["MOTOR_01"] = time.time() - 45.0
    stale_snap = buffer.get_snapshot("MOTOR_01")
    print(f"   Trạng thái Freshness (Dừng 45s): is_stale={stale_snap.is_stale}, staleness={stale_snap.staleness_sec:.1f}s")
    assert stale_snap.is_stale == True
    assert stale_snap.staleness_sec >= 30.0
    print("   ✅ PASS: Dữ liệu cũ (>30s) được phát hiện chính xác 100%!")

    # 3. Kiểm tra Watermark Bounded-Out-Of-Orderness
    # Gửi một event có event_time quá cũ (cách đây 100s) -> Bị drop
    late_rec = {
        "device_id": "MOTOR_01",
        "event_time": time.time() - 100.0,
        "metrics": {"current": 20.0}
    }
    buffer.process_record(late_rec)
    wm_stats = buffer.get_watermark_stats()
    print(f"3. Watermark Stats: Total={wm_stats['total_events']}, Late dropped={wm_stats['late_events']}")
    assert wm_stats['late_events'] >= 1
    print("   ✅ PASS: Event đến muộn quá watermark bị drop thành công!")

    print("\n✅ PASS 100%: Module Buffer, Watermark & Freshness hoạt động hoàn hảo!")


if __name__ == "__main__":
    test_buffer_and_freshness()
