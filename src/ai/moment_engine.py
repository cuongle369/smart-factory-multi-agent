"""
MOMENT-1-small Background Engine cho Smart Factory (ICML 2024 Foundation Model).
Thực hiện Masked Signal Reconstruction Loss trên GPU CUDA.
Sử dụng Dynamic Non-parametric Quantile / IQR Adaptive Thresholding (Sàn 2.5σ).
Cung cấp AnomalyStore in-memory để IoT Observer Agent đọc ngay lập tức (<1ms).
"""
import logging
import threading
import time
from typing import Dict, List, Any, Optional

import numpy as np
import torch

from src.common.config import FACTORY_DEVICES

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (MOMENT-Engine) %(message)s")
logger = logging.getLogger("moment_engine")

import datetime
from dataclasses import dataclass

MOMENT_MODEL_ID = "AutonLab/MOMENT-1-small"
MOMENT_SEQ_LEN = 512


@dataclass
class AnomalyIncident:
    incident_id: str
    device_id: str
    metric_name: str
    peak_val: float
    golden_mean: float
    golden_std: float
    first_detected_at: float
    last_detected_at: float
    duration_sec: float = 0.0
    status: str = "ACTIVE"  # "ACTIVE" | "RESOLVED"
    peak_anomaly_score: float = 0.95
    resolved_at: Optional[float] = None


class AnomalyIncidentLogger:
    """Quản lý và lưu trữ nhật ký các sự cố bất thường liên tục thời gian thực."""
    def __init__(self, max_history: int = 50):
        self._lock = threading.Lock()
        self._active_incidents: Dict[str, AnomalyIncident] = {}
        self._history: List[Dict[str, Any]] = []
        self._max_history = max_history

    def record_observation(self, device_id: str, metric: str, current_val: float,
                           is_anomaly: bool, anomaly_score: float,
                           golden_mean: float, golden_std: float):
        key = f"{device_id}_{metric}"
        now = time.time()
        with self._lock:
            if is_anomaly:
                if key in self._active_incidents:
                    inc = self._active_incidents[key]
                    inc.last_detected_at = now
                    inc.duration_sec = round(now - inc.first_detected_at, 1)
                    if current_val > inc.peak_val:
                        inc.peak_val = round(current_val, 2)
                    if anomaly_score > inc.peak_anomaly_score:
                        inc.peak_anomaly_score = round(anomaly_score, 3)
                else:
                    inc_id = f"INC-{device_id}-{metric.upper()[:3]}-{int(now) % 10000}"
                    inc = AnomalyIncident(
                        incident_id=inc_id,
                        device_id=device_id,
                        metric_name=metric,
                        peak_val=round(current_val, 2),
                        golden_mean=round(golden_mean, 2),
                        golden_std=round(golden_std, 2),
                        first_detected_at=now,
                        last_detected_at=now,
                        duration_sec=0.0,
                        status="ACTIVE",
                        peak_anomaly_score=round(anomaly_score, 3)
                    )
                    self._active_incidents[key] = inc
            else:
                if key in self._active_incidents:
                    inc = self._active_incidents.pop(key)
                    inc.status = "RESOLVED"
                    inc.resolved_at = now
                    inc.duration_sec = round(now - inc.first_detected_at, 1)
                    self._history.insert(0, {
                        "incident_id": inc.incident_id,
                        "device_id": inc.device_id,
                        "metric": inc.metric_name,
                        "peak_val": inc.peak_val,
                        "golden_mean": inc.golden_mean,
                        "duration_sec": inc.duration_sec,
                        "status": "RESOLVED",
                        "anomaly_score": inc.peak_anomaly_score,
                        "started_at": datetime.datetime.fromtimestamp(inc.first_detected_at).strftime("%H:%M:%S"),
                        "resolved_at": datetime.datetime.fromtimestamp(now).strftime("%H:%M:%S"),
                    })
                    if len(self._history) > self._max_history:
                        self._history = self._history[:self._max_history]

    def get_all_incidents(self) -> List[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            actives = []
            for inc in self._active_incidents.values():
                actives.append({
                    "incident_id": inc.incident_id,
                    "device_id": inc.device_id,
                    "metric": inc.metric_name,
                    "peak_val": inc.peak_val,
                    "golden_mean": inc.golden_mean,
                    "duration_sec": round(now - inc.first_detected_at, 1),
                    "status": "ACTIVE",
                    "anomaly_score": inc.peak_anomaly_score,
                    "started_at": datetime.datetime.fromtimestamp(inc.first_detected_at).strftime("%H:%M:%S"),
                    "resolved_at": "⚡ Đang diễn ra",
                })
            return actives + list(self._history)


class AnomalyStore:
    """Kho lưu trữ kết quả Anomaly Detection mới nhất của 6 thiết bị."""
    def __init__(self):
        self._lock = threading.Lock()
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
                "anomaly_score": 0.05,
                "is_anomaly": False,
                "anomaly_metrics": [],
                "details": {},
                "updated_at": 0.0
            }))

    def get_all(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self._store.items()}


# Global singleton stores
anomaly_store = AnomalyStore()
incident_logger = AnomalyIncidentLogger()


class MOMENTAnomalyEngine:
    """
    Background Foundation AI Worker: Chạy MOMENT-1-small trên CUDA định kỳ
    kèm cơ chế Smart Golden Baseline Freeze & Anomaly Incident Logger.
    """
    def __init__(self, buffer_service=None, interval_sec: float = 3.0):
        self.buffer = buffer_service
        self.interval_sec = interval_sec
        self.is_running = False
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = None
        self._baseline_errors: Dict[str, List[float]] = {}
        self._golden_baselines: Dict[str, Dict[str, Any]] = {}
        self._worker_thread: Optional[threading.Thread] = None

        self._load_model()

    def recalibrate_baseline(self, device_id: Optional[str] = None):
        """Mở đóng băng và hiệu chuẩn lại Golden Baseline sau bảo trì / thay đổi ca sản xuất."""
        if device_id:
            for k in list(self._golden_baselines.keys()):
                if k.startswith(f"{device_id}_"):
                    del self._golden_baselines[k]
            logger.info(f"🔄 Re-calibrated Golden Baseline for device {device_id}")
        else:
            self._golden_baselines.clear()
            logger.info("🔄 Re-calibrated Golden Baseline for all devices")

    def get_golden_baselines(self) -> Dict[str, Dict[str, Any]]:
        """Lấy toàn bộ trạng thái Golden Baseline hiện tại của 6 thiết bị."""
        return {k: dict(v) for k, v in self._golden_baselines.items()}

    def _load_model(self):
        """Khởi tạo MOMENT Foundation Model."""
        logger.info(f"⏳ Loading MOMENT Foundation Model [{MOMENT_MODEL_ID}] on {self.device.upper()}...")
        try:
            from momentfm import MOMENTPipeline
            self.model = MOMENTPipeline.from_pretrained(
                MOMENT_MODEL_ID,
                model_kwargs={
                    "task_name": "reconstruction",
                    "n_channels": 1,
                    "seq_len": MOMENT_SEQ_LEN
                }
            )
            self.model.init()
            self.model.to(self.device)
            self.model.eval()
            logger.info(f"✅ MOMENT Foundation Model ready on {self.device.upper()}!")
        except Exception as e:
            logger.warning(f"⚠️ Không thể load MOMENT pipeline: {e}. Sử dụng Fast Statistical Fallback Engine.")
            self.model = None

    def analyze_series(self, series: List[float], metric_name: str = "metric") -> Dict[str, Any]:
        """
        Phân tích chuỗi số liệu bằng MOMENT Masked Reconstruction kết hợp Smart Golden Baseline Freeze.
        """
        if len(series) < 5:
            return {"anomaly_score": 0.05, "is_anomaly": False, "norm_error": 0.0, "threshold": 1.8}

        raw_arr = np.array(series, dtype=np.float32)
        n = len(raw_arr)
        current_val = float(raw_arr[-1])

        # 1. Dual-Window & Smart Golden Baseline
        if n >= 10:
            split_idx = max(5, int(n * 0.7))
            base_part = raw_arr[:split_idx]
            recent_part = raw_arr[split_idx:]
        else:
            base_part = raw_arr[:-1]
            recent_part = raw_arr[-1:]

        calc_mean = float(np.mean(base_part))
        calc_std = max(float(np.std(base_part)), 0.1)

        # Quản lý Golden Baseline (Freeze khi phát hiện lỗi kéo dài)
        g_data = self._golden_baselines.get(metric_name)
        if g_data is None:
            # Khởi tạo Golden Baseline ban đầu
            g_data = {"mean": calc_mean, "std": calc_std, "is_frozen": False, "samples": len(base_part)}
            self._golden_baselines[metric_name] = g_data
        
        # Nếu đang bị đóng băng (đang có sự cố kéo dài), dùng Golden Mean cũ để so sánh
        if g_data.get("is_frozen", False):
            base_mean = g_data["mean"]
            base_std = g_data["std"]
        else:
            base_mean = calc_mean
            base_std = calc_std

        # Drift Z-score so với Golden Baseline
        z_drift = abs(current_val - base_mean) / base_std

        # Short-term Velocity (Độ dốc thay đổi 5 điểm gần nhất)
        if len(recent_part) >= 3:
            recent_delta = abs(float(recent_part[-1] - recent_part[0]))
            recent_slope_ratio = recent_delta / base_std
        else:
            recent_slope_ratio = 0.0

        # 2. MOMENT Foundation Model Reconstruction
        mean_v = float(np.mean(raw_arr))
        std_v = max(float(np.std(raw_arr)), 1e-4)
        z_series = (raw_arr - mean_v) / std_v
        norm_actual = float(z_series[-1])

        reconstructed_val = current_val
        norm_recon = norm_actual

        if self.model is not None:
            try:
                inp_len = len(z_series)
                if inp_len < MOMENT_SEQ_LEN:
                    # Tile/wrap chuỗi để tạo tín hiệu tự nhiên không bị giật cạnh
                    repeats = (MOMENT_SEQ_LEN // inp_len) + 1
                    tiled = np.tile(z_series, repeats)[-MOMENT_SEQ_LEN:]
                    padded = tiled
                else:
                    padded = z_series[-MOMENT_SEQ_LEN:]

                tensor_x = torch.tensor(padded, dtype=torch.float32).unsqueeze(0).unsqueeze(0).to(self.device)
                with torch.no_grad():
                    output = self.model(x_enc=tensor_x)
                    recon_tensor = output.reconstruction.squeeze().cpu().numpy()
                    norm_recon = float(recon_tensor[-1])
                    reconstructed_val = norm_recon * std_v + mean_v
            except Exception as e:
                logger.debug(f"MOMENT inference error: {e}")
                norm_recon = norm_actual

        norm_recon_error = abs(norm_actual - norm_recon)
        point_error = abs(current_val - reconstructed_val)

        # 3. Dynamic Non-parametric Quantile / IQR Adaptive Thresholding
        err_history = self._baseline_errors.setdefault(metric_name, [])
        if len(err_history) >= 8:
            err_arr = np.array(err_history, dtype=np.float32)
            q25 = float(np.percentile(err_arr, 25))
            q75 = float(np.percentile(err_arr, 75))
            iqr = max(q75 - q25, 0.1)
            adaptive_threshold = max(q75 + 2.0 * iqr, 2.5)
        else:
            adaptive_threshold = 2.5

        # 4. Tổng hợp Anomaly Composite Score
        # Bất thường thực sự cần có: Drift Z-score rõ rệt (> 2.0) HOẶC Reconstruction error lớn (> 2.5) kèm point_error
        composite_error = max(norm_recon_error * 0.7, z_drift, recent_slope_ratio * 0.7)

        # Sigmoid Anomaly Score 0.0 -> 1.0
        ratio = composite_error / max(adaptive_threshold, 1e-4)
        anomaly_score = float(1.0 / (1.0 + np.exp(-4.0 * (ratio - 1.0))))
        anomaly_score = max(0.02, min(0.995, anomaly_score))

        # Phán đoán bất thường: Kích hoạt khi composite_error vượt ngưỡng và z_drift > 2.0
        is_anomaly = (composite_error >= adaptive_threshold) and (z_drift >= 2.0 or norm_recon_error >= 2.8)

        # Chỉ lưu vào baseline history khi tín hiệu bình thường để tránh nhiễm bẩn ngưỡng
        if not is_anomaly or len(err_history) < 8:
            err_history.append(norm_recon_error)
            if len(err_history) > 100:
                self._baseline_errors[metric_name] = err_history[-100:]

        return {
            "anomaly_score": round(anomaly_score, 3),
            "is_anomaly": is_anomaly,
            "norm_error": round(composite_error, 2),
            "threshold": round(adaptive_threshold, 2),
            "z_drift": round(z_drift, 2),
            "actual_val": round(current_val, 2),
            "recon_val": round(reconstructed_val, 2),
            "history": [round(float(v), 2) for v in raw_arr[-30:]]
        }

    def process_device(self, device_id: str, raw_series_dict: Dict[str, List[float]]) -> Dict[str, Any]:
        """Phân tích toàn bộ các metric của một thiết bị và cập nhật vào AnomalyStore."""
        max_score = 0.05
        has_anomaly = False
        anomaly_metrics = []
        metric_details = {}

        for m_name, s_vals in raw_series_dict.items():
            metric_key = f"{device_id}_{m_name}"
            res = self.analyze_series(s_vals, metric_name=metric_key)
            metric_details[m_name] = res

            # Cập nhật trạng thái Golden Baseline & Ghi nhận vào Incident Logger
            g_item = self._golden_baselines.get(metric_key, {})
            if res["is_anomaly"]:
                # ĐÓNG BĂNG Golden Baseline để không bị trôi ngưỡng khi sự cố kéo dài
                if metric_key in self._golden_baselines:
                    self._golden_baselines[metric_key]["is_frozen"] = True
            else:
                # Cập nhật EMA mượt mà khi thiết bị khỏe mạnh
                if metric_key in self._golden_baselines:
                    self._golden_baselines[metric_key]["is_frozen"] = False
                    self._golden_baselines[metric_key]["mean"] = round(0.92 * self._golden_baselines[metric_key]["mean"] + 0.08 * res["actual_val"], 2)

            incident_logger.record_observation(
                device_id=device_id,
                metric=m_name,
                current_val=res["actual_val"],
                is_anomaly=res["is_anomaly"],
                anomaly_score=res["anomaly_score"],
                golden_mean=g_item.get("mean", res["actual_val"]),
                golden_std=g_item.get("std", 1.0)
            )

            if res["anomaly_score"] > max_score:
                max_score = res["anomaly_score"]
            if res["is_anomaly"]:
                has_anomaly = True
                anomaly_metrics.append(m_name)

        device_res = {
            "device_id": device_id,
            "anomaly_score": max_score,
            "is_anomaly": has_anomaly,
            "anomaly_metrics": anomaly_metrics,
            "details": metric_details
        }
        anomaly_store.update(device_id, device_res)
        return device_res

    def _run_loop(self):
        logger.info("🚀 MOMENT Background Worker loop started.")
        while self.is_running:
            if self.buffer is not None:
                try:
                    for dev_id in FACTORY_DEVICES:
                        if dev_id in self.buffer.device_windows:
                            records = list(self.buffer.device_windows[dev_id])
                            if len(records) >= 5:
                                # Trích xuất raw series
                                raw_series = {}
                                for m_key in FACTORY_DEVICES[dev_id]["metrics"]:
                                    vals = [r["metrics"][m_key] for r in records if "metrics" in r and m_key in r["metrics"]]
                                    if vals:
                                        raw_series[m_key] = vals
                                self.process_device(dev_id, raw_series)
                except Exception as e:
                    logger.error(f"Error in MOMENT worker loop: {e}")
            time.sleep(self.interval_sec)

    def start(self):
        self.is_running = True
        self._worker_thread = threading.Thread(target=self._run_loop, daemon=True, name="moment-engine")
        self._worker_thread.start()

    def stop(self):
        self.is_running = False
        logger.info("🛑 MOMENT Background Worker stopped.")
