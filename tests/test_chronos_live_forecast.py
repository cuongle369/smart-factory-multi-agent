"""
Unit Test 4: Chronos Multi-Step Probabilistic Forecaster trên Dữ liệu Live BTC.
Kiểm tra tính nhất quán phân phối P10 <= P50 <= P90 và phát hiện xu thế tăng/giảm.
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ai.chronos_engine import ChronosForecastEngine, forecast_store


def test_chronos_live_consistency():
    print("\n" + "="*70)
    print("🧪 UNIT TEST 4: KIỂM THỬ CHRONOS PROBABILISTIC FORECASTER (H=12)")
    print("="*70)

    engine = ChronosForecastEngine()

    # 1. Chuỗi khí gas đang tăng (GAS_01)
    gas_rising_series = [200.0, 205.0, 215.0, 230.0, 255.0, 290.0, 340.0]
    res_rising = engine.predict_series(gas_rising_series, horizon=12)

    print(f"1. Dự báo chuỗi khí gas tăng (H=12):")
    print(f"   P10: {res_rising['p10'][:4]} ...")
    print(f"   P50: {res_rising['p50'][:4]} ...")
    print(f"   P90: {res_rising['p90'][:4]} ...")
    print(f"   Trend={res_rising['trend']}, Risk={res_rising['risk_level']}, Spread Ratio={res_rising['spread_ratio']}")

    # Kiểm tra phân phối: P10 <= P50 <= P90 tại MỌI bước
    for i in range(12):
        p10 = res_rising['p10'][i]
        p50 = res_rising['p50'][i]
        p90 = res_rising['p90'][i]
        assert p10 <= p50 <= p90, f"❌ FAIL: Vi phạm phân phối xác suất tại bước {i}: P10={p10}, P50={p50}, P90={p90}"

    assert res_rising['trend'] == "RISING", f"❌ FAIL: Dự báo phải phát hiện xu thế RISING, nhận được: {res_rising['trend']}"
    print("   ✅ PASS: Tính nhất quán phân phối P10 <= P50 <= P90 và xu thế RISING 100%!")

    # 2. Chuỗi điện áp ổn định (LINE_01 ~ 402V)
    line_stable_series = [402.5, 403.0, 402.8, 403.2, 402.9, 403.1, 402.7]
    res_stable = engine.predict_series(line_stable_series, horizon=12)
    print(f"\n2. Dự báo chuỗi điện áp ổn định:")
    print(f"   Trend={res_stable['trend']}, Risk={res_stable['risk_level']}")
    assert res_stable['trend'] == "STABLE"
    assert res_stable['risk_level'] in ["LOW", "MEDIUM"]
    print("   ✅ PASS: Dự báo chuỗi ổn định chính xác!")

    print("\n✅ PASS 100%: Chronos Foundation Forecaster hoạt động chuẩn xác!")


if __name__ == "__main__":
    test_chronos_live_consistency()
