"""
Watermark Manager — tái dùng từ Hackathon_SS2 (không thay đổi logic).
Bounded-Out-Of-Orderness watermarking cho IoT stream.
"""
import time
import logging
from typing import Tuple, Dict, Any

logger = logging.getLogger("watermark_engine")


class WatermarkManager:
    """
    Watermark = max(event_time) − max_out_of_orderness
    Event đến muộn hơn watermark → bị drop (late event).
    """

    def __init__(self, max_out_of_orderness_sec: float = 5.0):
        self.max_out_of_orderness = max_out_of_orderness_sec
        self.max_event_time = 0.0
        self.current_watermark = 0.0
        self.total_events = 0
        self.late_events_count = 0
        self.on_time_events_count = 0

    def process_event(self, record: Dict[str, Any]) -> Tuple[bool, float, float]:
        """Returns (is_on_time, event_time, current_watermark)."""
        self.total_events += 1
        event_time = float(record.get("event_time", time.time()))

        if event_time > self.max_event_time:
            self.max_event_time = event_time
            self.current_watermark = max(0.0, self.max_event_time - self.max_out_of_orderness)

        is_on_time = event_time >= self.current_watermark
        if is_on_time:
            self.on_time_events_count += 1
        else:
            self.late_events_count += 1

        return is_on_time, event_time, self.current_watermark

    def get_stats(self) -> Dict[str, Any]:
        return {
            "max_event_time": self.max_event_time,
            "current_watermark": self.current_watermark,
            "total_events": self.total_events,
            "on_time_events": self.on_time_events_count,
            "late_events": self.late_events_count,
        }
