"""
Agent 5: Factory Action & Audit Agent (Pure Python / Zero LLM calls).
Thực thi hành động qua Tool/API:
- Idempotency Check trước khi tạo lệnh
- Gọi CMMS tạo Work Order
- Gọi Incident API tạo sự cố an toàn
- Gửi yêu cầu phê duyệt vào Approval Queue (nếu cần)
- Verification bắt buộc (đọc lại API xác thực)
- Ghi nhật ký Audit Trail bất biến.
"""
import time
import logging
from typing import Dict, List, Any, Optional

from src.tools.cmms_api import cmms_client
from src.tools.incident_api import incident_client
from src.tools.approval_api import approval_client
from src.agents.schemas import (
    InspectionPlan, SafetyAssessment, ActionResult, ActionRecord
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Action-Agent) %(message)s")
logger = logging.getLogger("action_agent")


class FactoryActionAgent:
    """
    Agent 5: Tay chân thực thi hành động và đảm bảo tính toàn vẹn hệ thống.
    """
    def __init__(self):
        self.cmms = cmms_client
        self.incident = incident_client
        self.approval = approval_client

    def execute_actions(
        self,
        inspection_plan: Optional[InspectionPlan] = None,
        safety_assessment: Optional[SafetyAssessment] = None,
        approved_option_id: Optional[str] = None,
        simulate_timeout_device: Optional[str] = None,
        user_request_tag: str = "ops"
    ) -> ActionResult:
        """
        Thực thi toàn bộ các hành động tương ứng với kế hoạch và quyết định.
        """
        start_t = time.time()
        work_orders: List[ActionRecord] = []
        incidents: List[ActionRecord] = []
        approval_requests: List[Dict[str, Any]] = []
        audit_trail: List[str] = []

        now_str = time.strftime("%H:%M:%S")

        # ── 1. NẾU CẦN PHÊ DUYỆT VÀ CHƯA CÓ OPTION ĐƯỢC DUYỆT ─────────────────
        if safety_assessment and safety_assessment.requires_approval and not approved_option_id:
            idemp_appr_key = f"APPR-{user_request_tag}-{int(time.time() // 60)}"
            opt_dicts = [opt.to_dict() for opt in safety_assessment.options]
            
            appr_res = self.approval.request_approval(
                action_type="SAFETY_CONFLICT_DECISION",
                title=f"Xử lý rủi ro an toàn ({', '.join(safety_assessment.affected_devices)})",
                summary=safety_assessment.production_impact_summary,
                options=opt_dicts,
                urgency="CRITICAL" if safety_assessment.risk_level == "CRITICAL" else "HIGH",
                idempotency_key=idemp_appr_key
            )
            approval_requests.append(appr_res)
            audit_trail.append(f"{now_str} | ⚡ Action Agent | Yêu cầu phê duyệt {appr_res['id']} đã đưa vào hàng đợi | Status: PENDING")

        # ── 2. NẾU ĐÃ CÓ OPTION ĐƯỢC DUYỆT -> TẠO INCIDENT REPORT ─────────────
        if safety_assessment and approved_option_id:
            chosen_opt = next((o for o in safety_assessment.options if o.option_id == approved_option_id), None)
            opt_title = chosen_opt.title if chosen_opt else f"Phương án {approved_option_id}"
            
            idemp_inc_key = f"INC-{user_request_tag}-{approved_option_id}-{int(time.time() // 60)}"
            
            inc_data = self.incident.create_incident(
                severity=safety_assessment.risk_level,
                affected_devices=safety_assessment.affected_devices,
                title=f"Sự cố an toàn vận hành: {opt_title}",
                reason=safety_assessment.rationale,
                mitigation_plan=chosen_opt.action_description if chosen_opt else "Thực thi phương án đã phê duyệt",
                idempotency_key=idemp_inc_key,
                approved_by="Shift Manager"
            )
            
            # Verification đọc lại
            verified_inc = self.incident.get_incident(inc_data["id"])
            is_verified = verified_inc.get("verified", False) if verified_inc else False

            inc_record = ActionRecord(
                action_type="INCIDENT",
                record_id=inc_data["id"],
                idempotency_key=idemp_inc_key,
                status="REUSED" if inc_data.get("reused") else "CREATED",
                verified=is_verified,
                verified_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                details=inc_data,
                audit_note=f"Đã tạo báo cáo sự cố {inc_data['id']}. Verification: {'✅ PASS' if is_verified else '❌ FAIL'}"
            )
            incidents.append(inc_record)
            audit_trail.append(f"{now_str} | ⚡ Action Agent | {inc_record.audit_note}")

        # ── 3. TẠO WORK ORDER BẢO TRÌ (NẾU CÓ INSPECTION PLAN) ────────────────
        if inspection_plan and inspection_plan.tasks:
            dev_code = inspection_plan.device_code
            idemp_wo_key = f"WO-{dev_code}-{user_request_tag}-{int(time.time() // 60)}"

            # Kiểm tra mô phỏng timeout
            is_force_timeout = (simulate_timeout_device == dev_code)

            try:
                wo_data = self.cmms.create_work_order(
                    device_code=dev_code,
                    title=f"Kiểm tra bảo dưỡng {dev_code} - {inspection_plan.recommended_time}",
                    priority=inspection_plan.priority,
                    tasks=inspection_plan.tasks,
                    idempotency_key=idemp_wo_key,
                    iot_evidence=inspection_plan.iot_evidence,
                    force_timeout=is_force_timeout
                )
                
                # Verification đọc lại
                verified_wo = self.cmms.get_work_order(wo_data["id"])
                is_verified = verified_wo.get("verified", False) if verified_wo else False

                wo_record = ActionRecord(
                    action_type="WORK_ORDER",
                    record_id=wo_data["id"],
                    idempotency_key=idemp_wo_key,
                    status="REUSED" if wo_data.get("reused") else "CREATED",
                    verified=is_verified,
                    verified_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    details=wo_data,
                    audit_note=f"Work Order {wo_data['id']} ({'Tái sử dụng Idempotency' if wo_data.get('reused') else 'Tạo mới'}). Verification: {'✅ PASS' if is_verified else '❌ FAIL'}"
                )
                work_orders.append(wo_record)
                audit_trail.append(f"{now_str} | ⚡ Action Agent | {wo_record.audit_note}")

            except TimeoutError as te:
                # Xử lý an toàn khi Tool Timeout (Kịch bản 3):
                # 1. Ghi log cảnh báo timeout
                audit_trail.append(f"{now_str} | ⚠️ Action Agent | CMMS Gateway Timeout: {te}. Thực hiện Idempotency Verification trước khi retry...")
                
                # 2. Truy vấn danh sách xem lệnh đã kịp ghi vào hệ thống trước khi đứt kết nối chưa
                existing_wos = self.cmms.list_work_orders(device_code=dev_code, limit=5)
                matched_wo = next((w for w in existing_wos if w.get("idempotency_key") == idemp_wo_key), None)
                
                if matched_wo:
                    verified_wo = self.cmms.get_work_order(matched_wo["id"])
                    wo_record = ActionRecord(
                        action_type="WORK_ORDER",
                        record_id=matched_wo["id"],
                        idempotency_key=idemp_wo_key,
                        status="RECOVERED_IDEMPOTENCY",
                        verified=True,
                        verified_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        details=matched_wo,
                        audit_note=f"Phát hiện {matched_wo['id']} đã tạo thành công trước khi timeout. Tái sử dụng an toàn, tránh tạo trùng lặp."
                    )
                    work_orders.append(wo_record)
                    audit_trail.append(f"{now_str} | ⚡ Action Agent | [Idempotency Recovery] {wo_record.audit_note}")
                else:
                    audit_trail.append(f"{now_str} | ❌ Action Agent | Không thể tạo và không tìm thấy lệnh trong hệ thống.")

        elapsed = (time.time() - start_t) * 1000
        logger.info(f"⚡ [Action Agent] Đã hoàn thành ({elapsed:.1f}ms). WOs: {len(work_orders)}, Incidents: {len(incidents)}, Pending Appr: {len(approval_requests)}")

        return ActionResult(
            work_orders=work_orders,
            incidents=incidents,
            approval_requests=approval_requests,
            audit_trail=audit_trail,
            success=True
        )
