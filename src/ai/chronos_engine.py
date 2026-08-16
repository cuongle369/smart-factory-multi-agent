"""
Amazon Chronos Background Engine cho Smart Factory (amazon/chronos-t5-tiny).
Thực hiện Probabilistic Forecasting đa bước (H=12 ~ 2 phút) trên GPU CUDA.
Tính toán P10, P50, P90, Epistemic Uncertainty Spread Ratio và Normalized Drift Slope.
Cung cấp ForecastStore in-memory để Maintenance & Safety Agent truy vấn tức thì.
"""
import logging
import threading
import time
from typing import Dict, List, Any, Optional

import numpy as np
import torch

from src.common.config import FACTORY_DEVICES

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Chronos-Engine) %(message)s")
logger = logging.getLogger("chronos_engine")

CHRONOS_MODEL_ID = "amazon/chronos-t5-tiny"


class ForecastStore:
    """Kho lưu trữ kết quả dự báo P10, P50, P90 mới nhất của 6 thiết bị."""
    def __init__(self):
        self._lock = threading.Lock()
        # {device_id: {"forecasts": {metric: {"p10": [], "p50": [], "p90": [], "trend": str}}, "risk_level": str}}
        self._store: Dict[str, Dict[str, Any]] = {}

    def update(self, device_id: str, data: Dict[str, Any]):
        with self._lock:
            self._store[device_id] = {
                **data,
                "updated_at": time.time()
            }

    def get(self, device_id: str) -> Dict[str, Any]:
        with self._lock:
            return dict(self._store.get(device_id, {
                "forecasts": {},
                "risk_level": "LOW",
                "trend_summary": "Dữ liệu ổn định",
                "updated_at": 0.0
            }))

    def get_all(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self._store.items()}


# Global singleton store
forecast_store = ForecastStore()


class ChronosForecastEngine:
    """
    Background Foundation Forecaster Worker: Chạy Chronos-T5 trên CUDA định kỳ.
    """
    def __init__(self, buffer_service=None, interval_sec: float = 15.0):
        self.buffer = buffer_service
        self.interval_sec = interval_sec
        self.is_running = False
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.pipeline = None
        self._worker_thread: Optional[threading.Thread] = None

        self._load_pipeline()

    def _load_pipeline(self):
        """Khởi tạo Chronos Pipeline từ HuggingFace."""
        logger.info(f"⏳ Loading Chronos Foundation Forecaster [{CHRONOS_MODEL_ID}] on {self.device.upper()}...")
        try:
            from chronos import ChronosPipeline
            self.pipeline = ChronosPipeline.from_pretrained(
                CHRONOS_MODEL_ID,
                device_map=self.device,
                torch_dtype=torch.float32
            )
            logger.info(f"✅ Chronos Pipeline ready on {self.device.upper()}!")
        except Exception as e:
            logger.warning(f"⚠️ Không thể load Chronos pipeline: {e}. Sử dụng Statistical Auto-Regressive Fallback.")
            self.pipeline = None

    def predict_series(self, context: List[float], horizon: int = 12, num_samples: int = 20) -> Dict[str, Any]:
        """
        Dự báo một chuỗi số liệu bằng Chronos Foundation Forecaster.
        """
        if len(context) < 3:
            val = context[-1] if context else 0.0
            return {
                "p10": [val] * horizon,
                "p50": [val] * horizon,
                "p90": [val] * horizon,
                "trend": "STABLE",
                "spread_ratio": 0.5,
                "risk_level": "LOW"
            }

        context_arr = np.array(context, dtype=np.float32)
        ctx_std = float(np.std(context_arr)) if len(context_arr) > 1 else 1.0
        ctx_std = max(ctx_std, 0.05)

        if self.pipeline is not None:
            try:
                context_tensor = torch.tensor(context, dtype=np.float32)
                forecast = self.pipeline.predict(
                    context=context_tensor,
                    prediction_length=horizon,
                    num_samples=num_samples,
                    limit_prediction_length=False
                )
                samples = forecast[0].numpy()
                p10_raw = [round(float(v), 2) for v in np.quantile(samples, 0.1, axis=0)]
                p50_raw = [round(float(v), 2) for v in np.quantile(samples, 0.5, axis=0)]
                p90_raw = [round(float(v), 2) for v in np.quantile(samples, 0.9, axis=0)]
                
                # Đảm bảo tính đơn điệu P10 <= P50 <= P90
                p10_arr = [min(p10_raw[i], p50_raw[i]) for i in range(len(p50_raw))]
                p50_arr = p50_raw
                p90_arr = [max(p90_raw[i], p50_raw[i]) for i in range(len(p50_raw))]
            except Exception as e:
                logger.debug(f"Chronos inference error: {e}")
                # Fallback: statistical drift
                drift = (context_arr[-1] - context_arr[0]) / max(len(context_arr), 1)
                p50_arr = [round(float(context_arr[-1] + drift * (i + 1)), 2) for i in range(horizon)]
                p10_arr = [round(v - 1.64 * ctx_std, 2) for v in p50_arr]
                p90_arr = [round(v + 1.64 * ctx_std, 2) for v in p50_arr]
        else:
            drift = (context_arr[-1] - context_arr[0]) / max(len(context_arr), 1)
            p50_arr = [round(float(context_arr[-1] + drift * (i + 1)), 2) for i in range(horizon)]
            p10_arr = [round(v - 1.64 * ctx_std, 2) for v in p50_arr]
            p90_arr = [round(v + 1.64 * ctx_std, 2) for v in p50_arr]

        # Epistemic Uncertainty Spread Ratio
        avg_spread = float(np.mean(np.array(p90_arr) - np.array(p10_arr)))
        spread_ratio = avg_spread / ctx_std
        risk_level = "HIGH" if spread_ratio >= 4.0 else "MEDIUM" if spread_ratio >= 2.5 else "LOW"

        # Normalized Drift Slope & Trend
        last_val = max(abs(float(context_arr[-1])), 1.0)
        rel_drift = (p50_arr[-1] - p50_arr[0]) / last_val
        p50_drift = float(p50_arr[-1] - p50_arr[0])
        drift_ratio = p50_drift / ctx_std

        if (rel_drift > 0.03 and drift_ratio > 0.8) or (p50_drift > 1.5 and drift_ratio > 1.0):
            trend = "RISING"
        elif (rel_drift < -0.03 and drift_ratio < -0.8) or (p50_drift < -1.5 and drift_ratio < -1.0):
            trend = "FALLING"
        else:
            trend = "STABLE"

        return {
            "p10": p10_arr,
            "p50": p50_arr,
            "p90": p90_arr,
            "trend": trend,
            "spread_ratio": round(spread_ratio, 2),
            "risk_level": risk_level,
            "history": [round(float(v), 2) for v in context[-30:]]
        }

    def process_device(self, device_id: str, raw_series_dict: Dict[str, List[float]], horizon: int = 12) -> Dict[str, Any]:
        """Dự báo toàn bộ metric của thiết bị và cập nhật vào ForecastStore."""
        metrics_forecast = {}
        dominant_risk = "LOW"
        dominant_trend = "STABLE"

        for m_name, s_vals in raw_series_dict.items():
            res = self.predict_series(s_vals, horizon=horizon)
            metrics_forecast[m_name] = res

            if res["risk_level"] == "HIGH":
                dominant_risk = "HIGH"
            elif res["risk_level"] == "MEDIUM" and dominant_risk != "HIGH":
                dominant_risk = "MEDIUM"

            if res["trend"] != "STABLE":
                dominant_trend = res["trend"]

        device_res = {
            "device_id": device_id,
            "forecasts": metrics_forecast,
            "risk_level": dominant_risk,
            "dominant_trend": dominant_trend,
            "horizon_steps": horizon
        }
        forecast_store.update(device_id, device_res)
        return device_res

    def _run_loop(self):
        logger.info("🚀 Chronos Background Forecaster Worker loop started.")
        while self.is_running:
            if self.buffer is not None:
                try:
                    for dev_id in FACTORY_DEVICES:
                        if dev_id in self.buffer.device_windows:
                            records = list(self.buffer.device_windows[dev_id])
                            if len(records) >= 5:
                                raw_series = {}
                                for m_key in FACTORY_DEVICES[dev_id]["metrics"]:
                                    vals = [r["metrics"][m_key] for r in records if "metrics" in r and m_key in r["metrics"]]
                                    if vals:
                                        raw_series[m_key] = vals
                                self.process_device(dev_id, raw_series)
                except Exception as e:
                    logger.error(f"Error in Chronos worker loop: {e}")
            time.sleep(self.interval_sec)

    def start(self):
        self.is_running = True
        self._worker_thread = threading.Thread(target=self._run_loop, daemon=True, name="chronos-engine")
        self._worker_thread.start()

    def stop(self):
        self.is_running = False
        logger.info("🛑 Chronos Background Forecaster stopped.")
