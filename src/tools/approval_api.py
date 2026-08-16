"""
Mock Enterprise Approval Queue API (Human-in-the-loop).
Quản lý các yêu cầu phê duyệt gửi tới Quản lý ca (Shift Manager).
"""
import time
import logging
from typing import Dict, List, Any, Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Approval-API) %(message)s")
logger = logging.getLogger("approval_api")


class ApprovalApi:
    """
    Hệ thống hàng đợi phê duyệt hành động quan trọng (Human-in-the-loop).
    """
    def __init__(self):
        self._requests: Dict[str, Dict[str, Any]] = {}
        self._idempotency_index: Dict[str, str] = {}
        self._counter = 500

    def request_approval(
        self,
        action_type: str,                   # e.g. "SAFETY_ACTION", "LINE_STOP", "SCHEDULE_CHANGE"
        title: str,
        summary: str,
        options: List[Dict[str, Any]],      # Danh sách phương án [A, B, C]
        urgency: str = "HIGH",              # NORMAL | HIGH | CRITICAL
        requested_by: str = "Safety Agent",
        idempotency_key: str = "",
        auto_approve_option: Optional[str] = None # Dùng cho test tự động nếu cần
    ) -> Dict[str, Any]:
        """
        Tạo yêu cầu phê duyệt mới đưa vào hàng đợi.
        """
        if idempotency_key and idempotency_key in self._idempotency_index:
            req_id = self._idempotency_index[idempotency_key]
            logger.info(f"🔄 [Approval Idempotency] Key '{idempotency_key}' đã có -> Reused {req_id}")
            res = dict(self._requests[req_id])
            res["reused"] = True
            return res

        self._counter += 1
        req_id = f"APPR-2026-{self._counter}"
        
        status = "PENDING"
        selected_option = None
        resolved_at = None
        
        if auto_approve_option:
            status = "APPROVED"
            selected_option = auto_approve_option
            resolved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        new_req = {
            "id": req_id,
            "idempotency_key": idempotency_key,
            "action_type": action_type,
            "title": title,
            "summary": summary,
            "options": options,
            "urgency": urgency,
            "status": status,               # PENDING | APPROVED | REJECTED
            "selected_option": selected_option,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "requested_by": requested_by,
            "resolved_at": resolved_at,
            "resolved_by": "Shift Manager" if auto_approve_option else None,
            "reused": False
        }
        self._requests[req_id] = new_req
        if idempotency_key:
            self._idempotency_index[idempotency_key] = req_id
            
        logger.info(f"📋 [Approval Requested] {req_id} ({urgency}) - {title} [Status: {status}]")
        return new_req

    def get_approval(self, approval_id: str) -> Optional[Dict[str, Any]]:
        """Lấy chi tiết yêu cầu phê duyệt."""
        return self._requests.get(approval_id)

    def get_pending_approvals(self) -> List[Dict[str, Any]]:
        """Lấy danh sách các yêu cầu đang chờ phê duyệt."""
        pending = [r for r in self._requests.values() if r.get("status") == "PENDING"]
        pending.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return pending

    def resolve_approval(
        self,
        approval_id: str,
        decision: str,                      # "APPROVED" | "REJECTED"
        selected_option: Optional[str] = None, # "A" | "B" | "C"
        resolved_by: str = "Shift Manager",
        note: str = ""
    ) -> Optional[Dict[str, Any]]:
        """
        Quản lý ca phê duyệt hoặc từ chối hành động trên UI.
        """
        if approval_id in self._requests:
            req = self._requests[approval_id]
            req["status"] = decision.upper()
            req["selected_option"] = selected_option
            req["resolved_by"] = resolved_by
            req["resolved_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            req["resolution_note"] = note
            logger.info(f"✍️ [Approval Resolved] {approval_id} -> {decision} (Option: {selected_option}) by {resolved_by}")
            return dict(req)
        return None


# Global singleton instance
approval_client = ApprovalApi()
