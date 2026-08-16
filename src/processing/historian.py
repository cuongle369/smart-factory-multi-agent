"""
Telemetry Historian Service — Lưu trữ dữ liệu cảm biến thời gian thực trong 48 giờ (SQLite).
Hỗ trợ:
- Async batch append (Không block luồng Ingestion).
- Auto-retention rolling window (Xóa dữ liệu cũ hơn 48 giờ).
- Query chuỗi thời gian lịch sử dài hạn cho Chronos & MOMENT.
- Export toàn bộ lịch sử ra CSV cho kiểm toán / báo cáo ban giám khảo.
"""
import os
import time
import sqlite3
import datetime
import threading
import queue
import logging
from typing import List, Dict, Any, Optional

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Historian) %(message)s")
logger = logging.getLogger("historian")

DB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data"))
DB_PATH = os.path.join(DB_DIR, "telemetry_history.db")


class TelemetryHistorian:
    """Quản lý cơ sở dữ liệu lịch sử cảm biến 48 giờ."""
    def __init__(self, db_path: str = DB_PATH, retention_hours: int = 48):
        self.db_path = db_path
        self.retention_hours = retention_hours
        self._write_queue = queue.Queue(maxsize=50000)
        self._is_running = False
        self._worker_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Tạo thư mục data nếu chưa có
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Khởi tạo cấu trúc bảng SQLite và Index tối ưu tốc độ đọc/ghi."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS telemetry_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    time_str TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    metric_name TEXT NOT NULL,
                    metric_value REAL NOT NULL,
                    is_anomaly INTEGER DEFAULT 0,
                    anomaly_score REAL DEFAULT 0.05
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_dev_metric_time ON telemetry_records(device_id, metric_name, timestamp)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON telemetry_records(timestamp)")
            conn.commit()
        logger.info(f"✅ Telemetry Historian Database ready at: {self.db_path}")

    def log_record(self, device_id: str, metric_name: str, metric_value: float,
                   timestamp: Optional[float] = None, is_anomaly: bool = False, anomaly_score: float = 0.05):
        """Đưa bản ghi vào hàng đợi ghi bất đồng bộ (Non-blocking)."""
        ts = timestamp or time.time()
        time_str = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
        record = (ts, time_str, device_id, metric_name, float(metric_value), 1 if is_anomaly else 0, float(anomaly_score))
        try:
            self._write_queue.put_nowait(record)
        except queue.Full:
            pass

    def log_device_metrics(self, device_id: str, metrics: Dict[str, float], timestamp: Optional[float] = None,
                           is_anomaly: bool = False, anomaly_score: float = 0.05):
        """Đưa toàn bộ metric của 1 thiết bị vào hàng đợi."""
        ts = timestamp or time.time()
        for m_k, m_v in metrics.items():
            if isinstance(m_v, (int, float)):
                self.log_record(device_id, m_k, float(m_v), timestamp=ts, is_anomaly=is_anomaly, anomaly_score=anomaly_score)

    def _worker_loop(self):
        """Vòng lặp gom batch và ghi vào SQLite định kỳ mỗi 2 giây."""
        logger.info("🚀 Historian background batch writer loop started.")
        last_clean = time.time()

        while self._is_running:
            batch = []
            while len(batch) < 1000:
                try:
                    item = self._write_queue.get_nowait()
                    batch.append(item)
                except queue.Empty:
                    break

            if batch:
                try:
                    with sqlite3.connect(self.db_path, timeout=10.0) as conn:
                        cursor = conn.cursor()
                        cursor.executemany("""
                            INSERT INTO telemetry_records 
                            (timestamp, time_str, device_id, metric_name, metric_value, is_anomaly, anomaly_score)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, batch)
                        conn.commit()
                except Exception as e:
                    logger.error(f"Historian batch write error: {e}")

            # Tự động dọn dẹp bản ghi cũ hơn 48 giờ mỗi 10 phút
            now = time.time()
            if now - last_clean > 600:
                self.clean_old_records()
                last_clean = now

            time.sleep(1.0)

    def clean_old_records(self):
        """Xóa dữ liệu cũ hơn retention_hours (48 giờ)."""
        cutoff = time.time() - (self.retention_hours * 3600)
        try:
            with sqlite3.connect(self.db_path, timeout=10.0) as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM telemetry_records WHERE timestamp < ?", (cutoff,))
                deleted = cursor.rowcount
                conn.commit()
                if deleted > 0:
                    logger.info(f"🧹 Cleaned up {deleted} old records (> {self.retention_hours}h)")
        except Exception as e:
            logger.error(f"Historian cleanup error: {e}")

    def query_history(self, device_id: Optional[str] = None, metric_name: Optional[str] = None,
                      hours: float = 48.0, limit: int = 5000) -> pd.DataFrame:
        """Truy vấn dữ liệu lịch sử gần nhất."""
        cutoff = time.time() - (hours * 3600)
        query = "SELECT timestamp, time_str, device_id, metric_name, metric_value, is_anomaly, anomaly_score FROM telemetry_records WHERE timestamp >= ?"
        params = [cutoff]

        if device_id:
            query += " AND device_id = ?"
            params.append(device_id)
        if metric_name:
            query += " AND metric_name = ?"
            params.append(metric_name)

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(query, conn, params=params)
        return df

    def get_stats(self) -> Dict[str, Any]:
        """Lấy thông tin tổng hợp của cơ sở dữ liệu lịch sử."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*), MIN(timestamp), MAX(timestamp) FROM telemetry_records")
                row = cursor.fetchone()
                total_records = row[0] if row else 0
                min_ts = row[1] if row and row[1] else time.time()
                max_ts = row[2] if row and row[2] else time.time()

            file_size_mb = 0.0
            if os.path.exists(self.db_path):
                file_size_mb = round(os.path.getsize(self.db_path) / (1024 * 1024), 2)

            span_hours = round((max_ts - min_ts) / 3600.0, 2) if total_records > 0 else 0.0

            return {
                "total_records": total_records,
                "file_size_mb": file_size_mb,
                "span_hours": span_hours,
                "retention_hours": self.retention_hours,
                "db_path": self.db_path
            }
        except Exception as e:
            return {"total_records": 0, "file_size_mb": 0.0, "span_hours": 0.0, "error": str(e)}

    def export_csv_data(self, hours: float = 48.0) -> str:
        """Xuất toàn bộ dữ liệu lịch sử ra chuỗi CSV."""
        df = self.query_history(hours=hours, limit=50000)
        return df.to_csv(index=False)

    def start(self):
        """Khởi động background writer thread."""
        self._is_running = True
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True, name="historian-writer")
        self._worker_thread.start()
        logger.info("✅ Telemetry Historian Service started.")

    def stop(self):
        """Dừng service an toàn."""
        self._is_running = False
        if self._worker_thread:
            self._worker_thread.join(timeout=2.0)
        logger.info("🛑 Telemetry Historian Service stopped.")


# Global singleton instance
historian_service = TelemetryHistorian()
