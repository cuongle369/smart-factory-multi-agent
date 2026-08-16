"""
Mock Enterprise CMMS (Computerized Maintenance Management System) API.
Hỗ trợ:
- Idempotency Key (chống tạo trùng lặp khi retry)
- Simulated Timeout (cho kiểm thử Kịch bản 3)
- Verification (đọc lại xác thực trạng thái)
- Lịch sử bảo trì mô phỏng
"""
import time
import logging
from typing import Dict, List, Any, Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (CMMS-API) %(message)s")
logger = logging.getLogger("cmms_api")


class CMMSApi:
    """
    Giả lập hệ thống CMMS/ERP doanh nghiệp quản lý Work Orders.
    """
    def __init__(self, simulate_timeout_prob: float = 0.0):
        self.simulate_timeout_prob = simulate_timeout_prob
        self._work_orders: Dict[str, Dict[str, Any]] = {}
        self._idempotency_index: Dict[str, str] = {} # idempotency_key -> work_order_id
        self._counter = 1000
        
        # Tạo sẵn một vài Work Order lịch sử mô phỏng
        self._seed_mock_history()

    def _seed_mock_history(self):
        """Khởi tạo một số Work Order đã hoàn thành trong quá khứ."""
        past_wo = {
            "id": "WO-2026-0980",
            "idempotency_key": "SEED-MOTOR-01-20260810",
            "device_code": "MOTOR_01",
            "title": "Bảo dưỡng định kỳ tháng 8 - Thay dầu bôi trơn",
            "priority": "MEDIUM",
            "status": "COMPLETED",
            "tasks": ["Thay dầu bôi trơn ổ trục", "Kiểm tra siết ốc chân đế"],
            "created_at": "2026-08-10T08:00:00Z",
            "created_by": "Maintenance Agent",
            "completed_at": "2026-08-10T09:30:00Z",
            "verified": True
        }
        self._work_orders[past_wo["id"]] = past_wo
        self._idempotency_index[past_wo["idempotency_key"]] = past_wo["id"]

    def create_work_order(
        self,
        device_code: str,
        title: str,
        priority: str,
        tasks: List[str],
        idempotency_key: str,
        created_by: str = "Maintenance Agent",
        iot_evidence: Optional[Dict[str, Any]] = None,
        force_timeout: bool = False
    ) -> Dict[str, Any]:
        """
        Tạo mới một Work Order trong CMMS.
        Nếu idempotency_key đã tồn tại -> Trả về Work Order cũ kèm cờ 'reused': True.
        """
        # 1. KIỂM TRA IDEMPOTENCY TRƯỚC HẾT
        if idempotency_key in self._idempotency_index:
            existing_id = self._idempotency_index[idempotency_key]
            existing_wo = self._work_orders[existing_id]
            logger.info(f"🔄 [CMMS Idempotency] Key '{idempotency_key}' đã tồn tại -> Tái sử dụng {existing_id}")
            res = dict(existing_wo)
            res["reused"] = True
            res["audit_note"] = f"Idempotency hit: Reused existing {existing_id}"
            return res

        # 2. MÔ PHỎNG TIMEOUT (Nếu được kích hoạt cho Kịch bản 3)
        if force_timeout:
            # Vẫn tạo ngầm trong DB nhưng trả về TimeoutError / Exception cho phía gọi
            self._counter += 1
            wo_id = f"WO-2026-{self._counter}"
            new_wo = {
                "id": wo_id,
                "idempotency_key": idempotency_key,
                "device_code": device_code,
                "title": title,
                "priority": priority,
                "status": "PENDING",
                "tasks": tasks,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "created_by": created_by,
                "iot_evidence": iot_evidence or {},
                "verified": False
            }
            self._work_orders[wo_id] = new_wo
            self._idempotency_index[idempotency_key] = wo_id
            logger.warning(f"⏳ [CMMS Timeout Simulation] Lệnh {wo_id} đã ghi vào DB nhưng mạng bị timeout!")
            raise TimeoutError(f"CMMS Gateway timeout sau 5.0s khi tạo lệnh cho {device_code}")

        # 3. TẠO MỚI BÌNH THƯỜNG
        self._counter += 1
        wo_id = f"WO-2026-{self._counter}"
        new_wo = {
            "id": wo_id,
            "idempotency_key": idempotency_key,
            "device_code": device_code,
            "title": title,
            "priority": priority,
            "status": "PENDING",
            "tasks": tasks,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "created_by": created_by,
            "iot_evidence": iot_evidence or {},
            "verified": False,
            "reused": False,
            "audit_note": f"Tạo mới thành công {wo_id}"
        }
        self._work_orders[wo_id] = new_wo
        self._idempotency_index[idempotency_key] = wo_id
        logger.info(f"✅ [CMMS Created] Tạo mới thành công Work Order: {wo_id} ({title})")
        return new_wo

    def get_work_order(self, work_order_id: str) -> Optional[Dict[str, Any]]:
        """
        Đọc lại Work Order để VERIFY thông tin thực tế trong hệ thống.
        """
        wo = self._work_orders.get(work_order_id)
        if wo:
            # Đánh dấu đã được verify
            wo["verified"] = True
            wo["verified_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return dict(wo)
        return None

    def list_work_orders(self, device_code: Optional[str] = None, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Liệt kê danh sách Work Orders (có thể lọc theo thiết bị).
        """
        all_wos = list(self._work_orders.values())
        if device_code:
            all_wos = [wo for wo in all_wos if wo.get("device_code") == device_code]
        # Sắp xếp mới nhất lên đầu
        all_wos.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return all_wos[:limit]

    def update_work_order_status(self, work_order_id: str, new_status: str) -> Optional[Dict[str, Any]]:
        """Cập nhật trạng thái (PENDING -> IN_PROGRESS -> COMPLETED / CANCELLED)."""
        if work_order_id in self._work_orders:
            self._work_orders[work_order_id]["status"] = new_status
            return dict(self._work_orders[work_order_id])
        return None


# Global singleton instance
cmms_client = CMMSApi()
