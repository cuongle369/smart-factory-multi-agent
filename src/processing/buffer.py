"""
Factory Stream Buffer — sliding window cho 6 thiết bị công nghiệp.
Tích hợp Data Freshness Check cho IoT Agent (Kịch bản 3: Dữ liệu cũ).
"""
import logging
import queue
import threading
import time
from collections import deque
from typing import Dict, List, Any, Optional

import numpy as np

from src.common.config import settings, FACTORY_DEVICES
from src.processing.watermark import WatermarkManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Factory-Buffer) %(message)s")
logger = logging.getLogger("factory_buffer")


class DeviceSnapshot:
    """
    Trạng thái snapshot tại một thời điểm của một thiết bị.
    Được IoT Agent dùng để phân tích và đưa bằng chứng cho các Agent khác.
    """
    def __init__(self, device_id: str, features: Dict[str, Any], latest_metrics: Dict[str, float],
                 n_records: int, last_event_time: float, is_stale: bool, staleness_sec: float):
        self.device_id = device_id
        self.device_name = FACTORY_DEVICES.get(device_id, {}).get("name", device_id)
        self.criticality = FACTORY_DEVICES.get(device_id, {}).get("criticality", "MEDIUM")
        self.features = features                  # Statistical features (mean, std, zscore...)
        self.latest_metrics = latest_metrics      # Giá trị mới nhất mỗi metric
        self.n_records = n_records
        self.last_event_time = last_event_time
        self.is_stale = is_stale                  # True nếu dữ liệu cũ hơn DATA_FRESHNESS_SEC
        self.staleness_sec = staleness_sec        # Số giây kể từ record cuối cùng
        self.captured_at = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id":      self.device_id,
            "device_name":    self.device_name,
            "criticality":    self.criticality,
            "features":       self.features,
            "latest_metrics": self.latest_metrics,
            "n_records":      self.n_records,
            "last_event_time": self.last_event_time,
            "is_stale":       self.is_stale,
            "staleness_sec":  round(self.staleness_sec, 1),
            "captured_at":    self.captured_at,
        }

    def freshness_summary(self) -> str:
        if self.is_stale:
            return f"⚠️ DỮ LIỆU CŨ ({self.staleness_sec:.0f}s trước, ngưỡng {settings.DATA_FRESHNESS_SEC:.0f}s)"
        return f"✅ Dữ liệu mới ({self.staleness_sec:.1f}s trước)"


class FactoryStreamBuffer:
    """
    Stream Buffer quản lý sliding window cho tất cả thiết bị nhà máy.
    Cung cấp DeviceSnapshot cho các Agent truy vấn.
    """

    def __init__(self, raw_queue: queue.Queue, feature_queue: Optional[queue.Queue] = None):
        self.raw_queue = raw_queue
        self.feature_queue = feature_queue or queue.Queue()
        self.is_running = False

        # Per-device sliding window: {device_id: deque(maxlen=100)}
        self.device_windows: Dict[str, deque] = {}
        self.last_event_time: Dict[str, float] = {}
        self.last_emission_time: Dict[str, float] = {}

        # Latest snapshot cache (for dashboard + agents)
        self.latest_snapshots: Dict[str, DeviceSnapshot] = {}

        # Watermark
        self.watermark_mgr = WatermarkManager(max_out_of_orderness_sec=settings.WATERMARK_DELAY_SEC)

        self._worker_thread: Optional[threading.Thread] = None

    # =========================================================================
    # FEATURE EXTRACTION
    # =========================================================================
    def _extract_features(self, device_id: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Tính statistical features trên sliding window mỗi metric.
        Bao gồm mean, std, min, max, delta, latest, zscore.
        """
        if not records:
            return {}

        # Lấy tất cả metric keys từ records
        all_metrics = set()
        for r in records:
            all_metrics.update(r.get("metrics", {}).keys())

        features = {}
        for m_key in all_metrics:
            vals = [
                r["metrics"][m_key] for r in records
                if "metrics" in r and m_key in r["metrics"]
                and r["metrics"][m_key] is not None
            ]
            if not vals:
                continue

            arr = np.array(vals, dtype=np.float32)
            mean_v  = float(np.mean(arr))
            std_v   = float(np.std(arr)) if len(arr) > 1 else 0.001
            latest  = float(vals[-1])
            zscore  = float((latest - mean_v) / max(std_v, 1e-4))
            delta   = float(vals[-1] - vals[0]) if len(vals) >= 2 else 0.0

            features[f"{m_key}_mean"]   = round(mean_v, 3)
            features[f"{m_key}_std"]    = round(std_v, 4)
            features[f"{m_key}_min"]    = round(float(np.min(arr)), 3)
            features[f"{m_key}_max"]    = round(float(np.max(arr)), 3)
            features[f"{m_key}_latest"] = round(latest, 3)
            features[f"{m_key}_delta"]  = round(delta, 3)
            features[f"{m_key}_zscore"] = round(zscore, 3)

        return features

    def _build_snapshot(self, device_id: str) -> DeviceSnapshot:
        """Tạo DeviceSnapshot từ window hiện tại."""
        records = list(self.device_windows.get(device_id, []))
        features = self._extract_features(device_id, records)

        # Latest metrics (giá trị mới nhất mỗi metric)
        latest_metrics: Dict[str, float] = {}
        if records:
            for k, v in records[-1].get("metrics", {}).items():
                latest_metrics[k] = v

        # Data freshness check
        last_et = self.last_event_time.get(device_id, 0.0)
        staleness_sec = time.time() - last_et if last_et > 0 else float("inf")
        is_stale = staleness_sec > settings.DATA_FRESHNESS_SEC

        return DeviceSnapshot(
            device_id=device_id,
            features=features,
            latest_metrics=latest_metrics,
            n_records=len(records),
            last_event_time=last_et,
            is_stale=is_stale,
            staleness_sec=staleness_sec,
        )

    # =========================================================================
    # RECORD PROCESSING
    # =========================================================================
    def process_record(self, record: Dict[str, Any]):
        device_id = record.get("device_id", "UNKNOWN")
        is_on_time, event_time, _ = self.watermark_mgr.process_event(record)

        if device_id not in self.device_windows:
            self.device_windows[device_id] = deque(maxlen=settings.WINDOW_SIZE_RECORDS)
            self.last_emission_time[device_id] = 0.0

        if is_on_time:
            self.device_windows[device_id].append(record)
            self.last_event_time[device_id] = event_time
        else:
            logger.debug(f"Late event dropped: {device_id}")
            return

        # Emit feature snapshot every 3s per device
        now = time.time()
        if now - self.last_emission_time.get(device_id, 0.0) >= 3.0:
            if len(self.device_windows[device_id]) >= 3:
                snapshot = self._build_snapshot(device_id)
                self.latest_snapshots[device_id] = snapshot
                self.feature_queue.put(snapshot)
                self.last_emission_time[device_id] = now

    def _run_loop(self):
        logger.info("✅ Factory Stream Buffer started.")
        while self.is_running:
            try:
                record = self.raw_queue.get(timeout=0.5)
                self.process_record(record)
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Buffer processing error: {e}", exc_info=True)

    def start(self):
        self.is_running = True
        self._worker_thread = threading.Thread(target=self._run_loop, daemon=True, name="factory-buffer")
        self._worker_thread.start()

    def stop(self):
        self.is_running = False
        logger.info("🛑 Factory Stream Buffer stopped.")

    # =========================================================================
    # PUBLIC API — cho Agents truy vấn
    # =========================================================================
    def get_snapshot(self, device_id: str) -> Optional[DeviceSnapshot]:
        """Lấy snapshot mới nhất của một thiết bị. Dùng bởi IoT Agent."""
        if device_id in self.latest_snapshots:
            snap = self.latest_snapshots[device_id]
            last_et = self.last_event_time.get(device_id, snap.last_event_time)
            staleness = time.time() - last_et if last_et > 0 else float("inf")
            snap.staleness_sec = staleness
            snap.is_stale = staleness > settings.DATA_FRESHNESS_SEC
            return snap
        # Build on-demand nếu chưa có
        if device_id in self.device_windows and len(self.device_windows[device_id]) >= 1:
            snap = self._build_snapshot(device_id)
            self.latest_snapshots[device_id] = snap
            return snap
        return None

    def get_all_snapshots(self) -> Dict[str, DeviceSnapshot]:
        """Lấy snapshot tất cả thiết bị. Dùng bởi IoT Agent observe_all()."""
        result = {}
        for dev_id in FACTORY_DEVICES:
            snap = self.get_snapshot(dev_id)
            if snap:
                result[dev_id] = snap
        return result

    def get_watermark_stats(self) -> Dict[str, Any]:
        return self.watermark_mgr.get_stats()

    def get_device_count(self) -> int:
        """Số thiết bị đang có dữ liệu trong buffer."""
        return len(self.device_windows)
