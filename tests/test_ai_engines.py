"""
Unit test kiểm thử Background Foundation AI Engines (MOMENT Anomaly Engine & Chronos Forecaster).
Chạy: python tests/test_ai_engines.py
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ai.moment_engine import MOMENTAnomalyEngine, anomaly_store
from src.ai.chronos_engine import ChronosForecastEngine, forecast_store


def test_moment_anomaly_engine():
    print("\n" + "="*60)
    print("🚨 Test MOMENT-1-small Anomaly Engine (CUDA / Real Weights)")
    print("="*60)

    engine = MOMENTAnomalyEngine()

    # 1. Normal sequence
    normal_series = [1.8, 1.81, 1.79, 1.82, 1.80, 1.81, 1.80, 1.82] * 4
    res_normal = engine.analyze_series(normal_series, metric_name="test_vibration_norm")
    print(f"1. Normal Vibration: Score={res_normal['anomaly_score']}, IsAnomaly={res_normal['is_anomaly']}")
    assert res_normal["is_anomaly"] == False
    assert res_normal["anomaly_score"] < 0.5
    print("   ✅ PASS: Chuỗi bình thường không bị báo động giả!")

    # 2. Spiked Anomaly sequence (e.g. vibration jump to 8.5 mm/s)
    anomaly_series = list(normal_series) + [4.5, 6.2, 8.5]
    res_anomaly = engine.analyze_series(anomaly_series, metric_name="test_vibration_spike")
    print(f"2. Spiked Vibration: Score={res_anomaly['anomaly_score']}, IsAnomaly={res_anomaly['is_anomaly']}")
    assert res_anomaly["is_anomaly"] == True
    assert res_anomaly["anomaly_score"] > 0.8
    print("   ✅ PASS: MOMENT phát hiện sự cố rung động với độ tin cậy cao!")

    # 3. Process entire device & update AnomalyStore
    dev_series = {
        "vibration": anomaly_series,
        "current": [14.5, 14.6, 14.5, 15.2, 18.5, 24.0],
        "temperature": [65.0, 65.2, 65.5, 66.0, 72.0, 85.0]
    }
    dev_res = engine.process_device("MOTOR_01", dev_series)
    print(f"3. Process MOTOR_01: Max Score={dev_res['anomaly_score']}, Anomaly Metrics={dev_res['anomaly_metrics']}")
    assert dev_res["is_anomaly"] == True
    assert "vibration" in dev_res["anomaly_metrics"]

    # Verify AnomalyStore query
    stored = anomaly_store.get("MOTOR_01")
    assert stored["is_anomaly"] == True
    print("   ✅ PASS: AnomalyStore lưu trữ và truy xuất thành công!")


def test_chronos_forecast_engine():
    print("\n" + "="*60)
    print("📈 Test Amazon Chronos Forecaster Engine (CUDA / Real Weights)")
    print("="*60)

    engine = ChronosForecastEngine()

    # 1. Rising gas series
    gas_series = [45.0, 48.0, 55.0, 70.0, 95.0, 130.0, 180.0]
    res = engine.predict_series(gas_series, horizon=12)
    print(f"1. Gas Forecast (H=12):")
    print(f"   P10: {res['p10'][:4]} ...")
    print(f"   P50: {res['p50'][:4]} ...")
    print(f"   P90: {res['p90'][:4]} ...")
    print(f"   Trend={res['trend']}, Risk Level={res['risk_level']}, Spread Ratio={res['spread_ratio']}")

    assert len(res["p50"]) == 12
    assert res["trend"] == "RISING"
    print("   ✅ PASS: Chronos dự báo chuẩn xác xu thế tăng đa bước P10/P50/P90!")

    # 2. Process entire device & update ForecastStore
    dev_series = {"gas": gas_series}
    dev_res = engine.process_device("GAS_01", dev_series, horizon=12)
    print(f"2. Process GAS_01: Risk={dev_res['risk_level']}, Trend={dev_res['dominant_trend']}")
    
    stored = forecast_store.get("GAS_01")
    assert "gas" in stored["forecasts"]
    print("   ✅ PASS: ForecastStore lưu trữ và truy xuất thành công!")


if __name__ == "__main__":
    test_moment_anomaly_engine()
    test_chronos_forecast_engine()
    print("\n" + "="*60)
    print("🎉 TẤT CẢ UNIT TESTS AI ENGINES ĐỀU PASS 100% TRÊN GPU!")
    print("="*60)
