"""
Mock Enterprise Incident Management API.
Quản lý sự cố an toàn, ghi nhận mức độ nghiêm trọng và phương án ứng phó.
"""
import time
import logging
from typing import Dict, List, Any, Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Incident-API) %(message)s")
logger = logging.getLogger("incident_api")


class IncidentApi:
    """
    Giả lập hệ thống Quản lý Sự cố Nhà máy (EHS / Safety Incident System).
    """
    def __init__(self):
        self._incidents: Dict[str, Dict[str, Any]] = {}
        self._idempotency_index: Dict[str, str] = {}
        self._counter = 100

    def create_incident(
        self,
        severity: str,                      # LOW | MEDIUM | HIGH | CRITICAL
        affected_devices: List[str],
        title: str,
        reason: str,
        mitigation_plan: str,
        idempotency_key: str,
        created_by: str = "Safety Agent",
        approved_by: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Tạo báo cáo sự cố an toàn chính thức.
        """
        if idempotency_key in self._idempotency_index:
            inc_id = self._idempotency_index[idempotency_key]
            logger.info(f"🔄 [Incident Idempotency] Key '{idempotency_key}' đã có -> Trả về {inc_id}")
            res = dict(self._incidents[inc_id])
            res["reused"] = True
            return res

        self._counter += 1
        inc_id = f"INC-2026-{self._counter:04d}"
        new_incident = {
            "id": inc_id,
            "idempotency_key": idempotency_key,
            "severity": severity,
            "affected_devices": affected_devices,
            "title": title,
            "reason": reason,
            "mitigation_plan": mitigation_plan,
            "status": "OPEN",
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "created_by": created_by,
            "approved_by": approved_by,
            "verified": False,
            "reused": False
        }
        self._incidents[inc_id] = new_incident
        self._idempotency_index[idempotency_key] = inc_id
        logger.warning(f"🚨 [Incident Created] {inc_id} ({severity}) - {title}")
        return new_incident

    def get_incident(self, incident_id: str) -> Optional[Dict[str, Any]]:
        """Đọc lại để verify sự cố."""
        inc = self._incidents.get(incident_id)
        if inc:
            inc["verified"] = True
            inc["verified_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return dict(inc)
        return None

    def list_incidents(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Lấy danh sách các sự cố gần nhất."""
        all_incs = list(self._incidents.values())
        all_incs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return all_incs[:limit]

    def resolve_incident(self, incident_id: str, resolution_note: str) -> Optional[Dict[str, Any]]:
        """Đóng sự cố sau khi đã xử lý xong."""
        if incident_id in self._incidents:
            self._incidents[incident_id]["status"] = "RESOLVED"
            self._incidents[incident_id]["resolution_note"] = resolution_note
            self._incidents[incident_id]["resolved_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return dict(self._incidents[incident_id])
        return None


# Global singleton instance
incident_client = IncidentApi()
