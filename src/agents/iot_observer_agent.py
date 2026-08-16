"""
Agent 2: IoT Observation Agent (Pure Python / Zero LLM calls).
Thu thập toàn bộ bằng chứng kỹ thuật:
- Đọc telemetry mới nhất & statistical features từ FactoryStreamBuffer
- Đọc Anomaly Score từ MOMENT-1-small AnomalyStore
- Đọc Dự báo phân phối P10/P50/P90 từ Chronos ForecastStore
- Kiểm tra Data Freshness (Watermark)
- Tổng hợp thành ObservationReport cho Maintenance & Safety Agent.
"""
import time
import logging
from typing import Dict, List, Any, Optional

from src.common.config import FACTORY_DEVICES
from src.processing.buffer import FactoryStreamBuffer
from src.ai.moment_engine import anomaly_store
from src.ai.chronos_engine import forecast_store
from src.agents.schemas import DeviceObservation, ObservationReport

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (IoT-Agent) %(message)s")
logger = logging.getLogger("iot_observer_agent")


class IoTObservationAgent:
    """
    Agent 2: Mắt và tai của hệ thống nhà máy thông minh.
    """
    def __init__(self, buffer: Optional[FactoryStreamBuffer] = None):
        self.buffer = buffer

    def observe_devices(self, target_devices: Optional[List[str]] = None) -> ObservationReport:
        """
        Đọc và tổng hợp trạng thái thực tế của danh sách thiết bị.
        Nếu target_devices = None -> Quan sát toàn bộ 6 thiết bị.
        """
        start_t = time.time()
        if not target_devices:
            target_devices = list(FACTORY_DEVICES.keys())

        device_observations: Dict[str, DeviceObservation] = {}
        anomalies_detected = []
        stale_devices = []

        for dev_code in target_devices:
            dev_spec = FACTORY_DEVICES.get(dev_code, {"name": dev_code, "criticality": "MEDIUM"})
            dev_name = dev_spec["name"]
            criticality = dev_spec["criticality"]

            # 1. Đọc từ Stream Buffer
            latest_metrics = {}
            z_scores = {}
            is_stale = False
            staleness_sec = 0.0

            if self.buffer is not None:
                snap = self.buffer.get_snapshot(dev_code)
                if snap:
                    latest_metrics = snap.latest_metrics
                    is_stale = snap.is_stale
                    staleness_sec = snap.staleness_sec
                    for k, v in snap.features.items():
                        if k.endswith("_zscore"):
                            m_key = k.replace("_zscore", "")
                            z_scores[m_key] = v

            # Fallback nếu buffer chưa có
            if not latest_metrics:
                latest_metrics = {m: 0.0 for m in dev_spec.get("metrics", {})}
                z_scores = {m: 0.0 for m in dev_spec.get("metrics", {})}

            # 2. Đọc từ MOMENT AnomalyStore
            anom_data = anomaly_store.get(dev_code)
            anomaly_score = anom_data.get("anomaly_score", 0.05)
            is_anomaly = anom_data.get("is_anomaly", False)
            anomaly_metrics = anom_data.get("anomaly_metrics", [])

            # Nếu zscore quá cao (|z| > 2.5) cũng bổ sung vào anomaly_metrics
            for m_k, z_val in z_scores.items():
                if abs(z_val) >= 2.5 and m_k not in anomaly_metrics:
                    anomaly_metrics.append(m_k)
                    is_anomaly = True

            # 3. Đọc từ Chronos ForecastStore
            f_data = forecast_store.get(dev_code)
            forecasts = f_data.get("forecasts", {})
            dominant_trend = f_data.get("dominant_trend", "STABLE")
            
            p50_dict = {}
            for m_k, f_res in forecasts.items():
                if "p50" in f_res:
                    p50_dict[m_k] = f_res["p50"]

            # 4. Tạo freshness note
            if is_stale:
                freshness_note = f"⚠️ DỮ LIỆU CŨ ({staleness_sec:.0f}s trước, vượt ngưỡng)"
                stale_devices.append(dev_code)
            else:
                freshness_note = f"✅ Dữ liệu mới ({staleness_sec:.1f}s trước)"

            if is_anomaly:
                anomalies_detected.append(f"{dev_code} ({', '.join(anomaly_metrics)})")

            obs = DeviceObservation(
                device_id=dev_code,
                device_name=dev_name,
                criticality=criticality,
                latest_metrics=latest_metrics,
                z_scores=z_scores,
                anomaly_score=anomaly_score,
                is_anomaly=is_anomaly,
                anomaly_metrics=anomaly_metrics,
                forecast_p50=p50_dict,
                trend=dominant_trend,
                is_stale=is_stale,
                staleness_sec=staleness_sec,
                freshness_note=freshness_note
            )
            device_observations[dev_code] = obs

        # Tổng hợp summary báo cáo
        summary_parts = []
        if anomalies_detected:
            summary_parts.append(f"🚨 Phát hiện bất thường tại: {', '.join(anomalies_detected)}")
        else:
            summary_parts.append("✅ Tất cả thiết bị quan sát trong phân phối bình thường")

        if stale_devices:
            summary_parts.append(f"⚠️ Cảnh báo dữ liệu cũ tại: {', '.join(stale_devices)}")

        elapsed_ms = (time.time() - start_t) * 1000
        logger.info(f"📡 [IoT Observer] Đã quan sát {len(target_devices)} thiết bị ({elapsed_ms:.1f}ms). Summary: {' | '.join(summary_parts)}")

        return ObservationReport(
            devices=device_observations,
            summary=" | ".join(summary_parts)
        )
