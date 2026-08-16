"""
Master Test Runner: Chạy toàn bộ Test Suites (Unit Tests + E2E Scenarios) trên luồng Live BTC.
Chạy: python tests/run_all_tests.py
"""
import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tests.test_live_schema_unpacking import test_btc_schema_unpacking
from tests.test_buffer_watermark_live import test_buffer_and_freshness
from tests.test_moment_live_calibration import test_moment_live_accuracy
from tests.test_chronos_live_forecast import test_chronos_live_consistency
from tests.test_tool_idempotency_live import test_tools_complete

from tests.test_e2e_live_scenario1_motor import run_e2e_scenario1
from tests.test_e2e_live_scenario2_gas import run_e2e_scenario2
from tests.test_e2e_live_scenario3_stale import run_e2e_scenario3


def run_full_verification():
    start_total = time.time()
    print("\n" + "="*80)
    print("🏆 SEAL HACKATHON 2026 — MASTER TEST SUITE (TRACK C: SMART FACTORY)")
    print("="*80)

    results = []

    # ── TẦNG 1: UNIT TESTS ───────────────────────────────────────────────────
    unit_tests = [
        ("Unit Test 1: Bóc tách Schema Live BTC", test_btc_schema_unpacking),
        ("Unit Test 2: Stream Buffer, Watermark & Freshness", test_buffer_and_freshness),
        ("Unit Test 3: MOMENT-1-small Anomaly Detection (CUDA)", test_moment_live_accuracy),
        ("Unit Test 4: Chronos Forecaster (H=12 Probabilistic)", test_chronos_live_consistency),
        ("Unit Test 5: Tool Execution, Idempotency & Verification", test_tools_complete),
    ]

    for name, func in unit_tests:
        t0 = time.time()
        try:
            func()
            elapsed = (time.time() - t0) * 1000
            results.append((name, "PASS ✅", f"{elapsed:.1f}ms"))
        except Exception as e:
            elapsed = (time.time() - t0) * 1000
            results.append((name, f"FAIL ❌ ({e})", f"{elapsed:.1f}ms"))

    # ── TẦNG 2: E2E SCENARIOS TRÊN LIVE DATA ─────────────────────────────────
    e2e_tests = [
        ("E2E Scenario 1: Bảo trì MOTOR_01 & Kế hoạch Contextual", run_e2e_scenario1),
        ("E2E Scenario 2: Xung đột GAS_01 vs Đơn hàng & Human Approval", run_e2e_scenario2),
        ("E2E Scenario 3: Dữ liệu cũ & CMMS Timeout Recovery", run_e2e_scenario3),
    ]

    for name, func in e2e_tests:
        t0 = time.time()
        try:
            func()
            elapsed = (time.time() - t0)
            results.append((name, "PASS ✅", f"{elapsed:.2f}s"))
        except Exception as e:
            elapsed = (time.time() - t0)
            results.append((name, f"FAIL ❌ ({e})", f"{elapsed:.2f}s"))

    # ── TỔNG KẾT NGHIỆM THU ──────────────────────────────────────────────────
    total_sec = time.time() - start_total
    print("\n" + "="*80)
    print("📊 BẢNG TỔNG KẾT KẾT QUẢ KIỂM THỬ TOÀN BỘ HỆ THỐNG")
    print("="*80)
    print(f"{'STT':<4} | {'Tên Hạng mục Kiểm thử':<55} | {'Trạng thái':<10} | {'Thời gian'}")
    print("-"*80)
    for idx, (tname, status, ttime) in enumerate(results, 1):
        print(f"{idx:<4} | {tname:<55} | {status:<10} | {ttime}")
    print("="*80)
    print(f"Tổng thời gian chạy toàn bộ Test Suites: {total_sec:.2f}s")

    all_passed = all("PASS" in res[1] for res in results)
    if all_passed:
        print("\n🎉 XÁC NHẬN: 100% TẤT CẢ TEST CASES ĐỀU HOẠT ĐỘNG THỰC TẾ TRÊN DỮ LIỆU BTC!")
    else:
        print("\n⚠️ CÓ HẠNG MỤC CHƯA ĐẠT, CẦN KIỂM TRA LẠI.")


if __name__ == "__main__":
    run_full_verification()
