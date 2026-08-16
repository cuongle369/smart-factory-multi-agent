"""
Agent 1: Operations Supervisor Agent (Não trung tâm & Điều phối Multi-Agent).
Thực hiện:
1. LLM Call 1: Phân tích ý định câu lệnh ngôn ngữ tự nhiên từ Kỹ sư / Quản lý ca -> TaskPlan.
2. Orchestration: Điều phối tuần tự Agent 2 -> Agent 3 -> Agent 4 -> (Human Approval nếu cần) -> Agent 5.
3. LLM Call 4: Tổng hợp toàn bộ kết quả thành FinalReport cô đọng, rõ ràng, có trách nhiệm và đầy đủ audit trace.
"""
import time
import logging
from typing import Dict, List, Any, Optional

from src.ai.llm_client import llm_client
from src.processing.buffer import FactoryStreamBuffer
from src.agents.schemas import (
    TaskPlan, ObservationReport, InspectionPlan, SafetyAssessment,
    ActionResult, TraceStep, FinalReport
)
from src.agents.iot_observer_agent import IoTObservationAgent
from src.agents.maintenance_agent import MaintenanceAgent
from src.agents.safety_agent import SafetyProductionAgent
from src.agents.action_agent import FactoryActionAgent

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Supervisor) %(message)s")
logger = logging.getLogger("supervisor_agent")


class OperationsSupervisorAgent:
    """
    Agent 1: Điều phối viên Trưởng Trung tâm Điều hành Nhà máy Thông minh.
    """
    def __init__(self, buffer: Optional[FactoryStreamBuffer] = None):
        self.buffer = buffer
        self.llm = llm_client

        # Khởi tạo các Agent vệ tinh
        self.iot_agent = IoTObservationAgent(buffer=self.buffer)
        self.maint_agent = MaintenanceAgent()
        self.safety_agent = SafetyProductionAgent()
        self.action_agent = FactoryActionAgent()

    def _extract_intent(self, user_request: str) -> TaskPlan:
        """
        LLM Call 1: Phân tích câu lệnh người dùng để định tuyến tác vụ.
        """
        prompt = f"""
Bạn là Điều phối viên Trưởng Phòng Điều hành Nhà máy Thông minh (Industrial Operations Supervisor).

Hãy phân tích câu lệnh sau từ Kỹ sư Bảo trì / Quản lý ca:
"{user_request}"

Các thiết bị trong nhà máy gồm:
- MOTOR_01: Động cơ băng chuyền 1 (current, vibration, temperature)
- LINE_01: Đường dây chính (voltage, current)
- CONVEYOR_01: Băng chuyền 1 (speed, load)
- PRESS_01: Cảm biến áp suất lò (pressure)
- GAS_01: Cảm biến khí xưởng (gas)
- PROBE_01: Đầu dò nhiệt lò (temperature)

Hãy xác định:
1. scenario_type:
   - "MAINTENANCE_PREP": Chuẩn bị bảo dưỡng, kiểm tra thiết bị, tạo Work Order.
   - "SAFETY_CONFLICT": Xung đột an toàn (khí gas, áp suất) và đơn hàng/sản xuất gấp.
   - "TOOL_FAULT": Yêu cầu kiểm tra khi tool/dữ liệu có nguy cơ trễ hoặc không ổn định.
2. target_devices: Danh sách mã thiết bị cần quan sát (chọn ít nhất 1-3 thiết bị liên quan).
3. intent_summary: Tóm tắt 1 câu ý định cốt lõi.
4. urgency: "NORMAL" | "HIGH" | "CRITICAL".

Trả về kết quả dưới định dạng JSON thuần túy (không dùng markdown code blocks):
{{
  "scenario_type": "MAINTENANCE_PREP|SAFETY_CONFLICT|TOOL_FAULT",
  "target_devices": ["MOTOR_01", ...],
  "intent_summary": "Tóm tắt ý định",
  "urgency": "NORMAL|HIGH|CRITICAL",
  "requires_safety_check": true,
  "context_notes": "Lưu ý thêm"
}}
"""
        res = self.llm.call_json(prompt, system_instruction="Bạn là Điều phối viên công nghiệp phân tích chính xác ý định người dùng.")
        
        # Fallback heuristic
        if not res or "scenario_type" not in res:
            req_lower = user_request.lower()
            if "gas" in req_lower or "khí" in req_lower or "an toàn" in req_lower:
                scen = "SAFETY_CONFLICT"
                devs = ["GAS_01", "PRESS_01", "PROBE_01"]
                urg = "CRITICAL"
            elif "line_01" in req_lower or "đường dây" in req_lower or "timeout" in req_lower:
                scen = "TOOL_FAULT"
                devs = ["LINE_01", "MOTOR_01"]
                urg = "HIGH"
            else:
                scen = "MAINTENANCE_PREP"
                devs = ["MOTOR_01", "CONVEYOR_01", "LINE_01"]
                urg = "NORMAL"

            res = {
                "scenario_type": scen,
                "target_devices": devs,
                "intent_summary": user_request,
                "urgency": urg,
                "requires_safety_check": True,
                "context_notes": "Heuristic fallback intent extraction"
            }

        return TaskPlan(
            scenario_type=res.get("scenario_type", "MAINTENANCE_PREP"),
            target_devices=res.get("target_devices", ["MOTOR_01"]),
            intent_summary=res.get("intent_summary", user_request),
            urgency=res.get("urgency", "NORMAL"),
            requires_safety_check=res.get("requires_safety_check", True),
            context_notes=res.get("context_notes", "")
        )

    def _synthesize_final_report(
        self,
        user_request: str,
        task_plan: TaskPlan,
        observation: ObservationReport,
        inspection_plan: Optional[InspectionPlan],
        safety_assessment: Optional[SafetyAssessment],
        action_result: ActionResult,
        trace_steps: List[TraceStep]
    ) -> str:
        """
        LLM Call 4: Tổng hợp toàn bộ kết quả thành báo cáo súc tích, có bằng chứng kỹ thuật và trách nhiệm rõ ràng.
        """
        prompt = f"""
Bạn là Điều phối viên Trưởng Trung tâm Điều hành Nhà máy Thông minh (Industrial Operations Supervisor).

Hãy viết một Báo cáo Tổng kết Hoạt động (Operations Summary) ngắn gọn, chuyên nghiệp gửi Kỹ sư Bảo trì và Quản lý ca.

=== THÔNG TIN ĐẦU VÀO ===
- Yêu cầu ban đầu: "{user_request}"
- Phân loại tác vụ: {task_plan.scenario_type} (Mức độ: {task_plan.urgency})
- Quan sát IoT thực tế: {observation.summary}
- Kế hoạch kiểm tra: {inspection_plan.to_dict() if inspection_plan else 'Không áp dụng'}
- Đánh giá An toàn & Sản xuất: {safety_assessment.to_dict() if safety_assessment else 'Không áp dụng'}
- Kết quả Hành động (Tool Execution):
  * Work Orders: {[wo.to_dict() for wo in action_result.work_orders]}
  * Sự cố đã tạo: {[inc.to_dict() for inc in action_result.incidents]}
  * Yêu cầu chờ duyệt: {action_result.approval_requests}

=== YÊU CẦU ĐẦU RA ===
Viết một báo cáo ngắn gọn (khoảng 3-5 đoạn gạch đầu dòng), gồm:
1. 🎯 **Kết luận & Trạng thái**: Tóm tắt 1 câu việc đã được xử lý như thế nào.
2. 📊 **Bằng chứng Dữ liệu IoT**: Chỉ ra thông số cảm biến, MOMENT Anomaly score hoặc Chronos forecast nào đã ảnh hưởng đến quyết định.
3. 🛠️ **Hành động & Phê duyệt**: Nêu rõ mã Work Order / Incident đã tạo, trạng thái Verification ✅, hoặc các lựa chọn đang chờ Quản lý duyệt.
4. ⚠️ **Lưu ý Vận hành**: Cảnh báo an toàn hoặc ghi chú kỹ thuật cần chú ý trong ca.
"""
        report_text = ""
        # Thử gọi LLM lấy text
        if self.llm.gemini_client_new:
            try:
                resp = self.llm.gemini_client_new.models.generate_content(
                    model="gemini-2.0-flash",
                    contents=prompt
                )
                report_text = resp.text
            except Exception:
                pass
        
        if not report_text and self.llm.openai_client:
            try:
                resp = self.llm.openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    timeout=8.0
                )
                report_text = resp.choices[0].message.content
            except Exception:
                pass

        if not report_text:
            # Fallback text tổng hợp trực tiếp
            lines = [
                f"🎯 **Xử lý yêu cầu**: {user_request} (Loại: {task_plan.scenario_type})",
                f"📊 **Quan sát IoT**: {observation.summary}",
            ]
            if action_result.work_orders:
                lines.append(f"🛠️ **Work Order**: Đã tạo {action_result.work_orders[0].record_id} ({action_result.work_orders[0].status}) - Verification: {'✅ PASS' if action_result.work_orders[0].verified else '❌'}")
            if action_result.approval_requests:
                lines.append(f"📋 **Phê duyệt**: Đang chờ Quản lý ca phê duyệt phương án an toàn tại Hàng đợi.")
            if action_result.incidents:
                lines.append(f"🚨 **Sự cố**: Đã lập báo cáo sự cố {action_result.incidents[0].record_id}")
            report_text = "\n\n".join(lines)

        return report_text

    def execute_workflow(
        self,
        user_request: str,
        approved_option_id: Optional[str] = None,
        simulate_timeout_device: Optional[str] = None,
        production_context: str = "Ca sản xuất đang vận hành bình thường"
    ) -> FinalReport:
        """
        Chu trình phối hợp Multi-Agent hoàn chỉnh:
        Nhận yêu cầu → Đọc dữ liệu IoT → Phân công Agent → Phối hợp → Tool/API → Verification → Báo cáo
        """
        start_all = time.time()
        trace_steps: List[TraceStep] = []
        step_idx = 1

        # ── BƯỚC 1: SUPERVISOR PHÂN TÍCH Ý ĐỊNH (LLM CALL 1) ─────────────────
        task_plan = self._extract_intent(user_request)
        trace_steps.append(TraceStep(
            step_num=step_idx,
            agent_name="👑 Operations Supervisor",
            action_title="Phân tích Ý định & Lập Kế hoạch Tác vụ",
            details=f"Scenario: {task_plan.scenario_type} | Target Devices: {', '.join(task_plan.target_devices)} | Urgency: {task_plan.urgency}"
        ))
        step_idx += 1

        # ── BƯỚC 2: IOT OBSERVER ĐỌC DỮ LIỆU THỜI GIAN THỰC (PURE PYTHON) ─────
        observation = self.iot_agent.observe_devices(task_plan.target_devices)
        trace_steps.append(TraceStep(
            step_num=step_idx,
            agent_name="📡 IoT Observation Agent",
            action_title="Trích xuất Dữ liệu Cảm biến, MOMENT Anomaly & Chronos Forecast",
            details=observation.summary
        ))
        step_idx += 1

        # ── BƯỚC 3: PHÂN NHÁNH VÀ ĐIỀU PHỐI MULTI-AGENT ────────────────────────
        inspection_plan: Optional[InspectionPlan] = None
        safety_assessment: Optional[SafetyAssessment] = None

        primary_device = task_plan.target_devices[0] if task_plan.target_devices else "MOTOR_01"

        # Nhánh 1: Kịch bản chuẩn bị bảo trì hoặc có thiết bị cơ điện cần kiểm tra
        if task_plan.scenario_type in ["MAINTENANCE_PREP", "TOOL_FAULT"]:
            # Gọi Maintenance Agent (LLM Call 2)
            inspection_plan = self.maint_agent.prepare_inspection_plan(
                observation=observation,
                target_device=primary_device,
                user_context=task_plan.intent_summary
            )
            trace_steps.append(TraceStep(
                step_num=step_idx,
                agent_name="🛠️ Maintenance Agent",
                action_title=f"Lập Kế hoạch Kiểm tra Kỹ thuật cho {primary_device}",
                details=f"Ưu tiên: {inspection_plan.priority} | Tasks: {len(inspection_plan.tasks)} hạng mục | Thời gian: {inspection_plan.estimated_minutes}p | Ghi chú: {inspection_plan.notes or 'Không'}"
            ))
            step_idx += 1

            # Gọi Safety Agent đánh giá ảnh hưởng sản xuất (LLM Call 3)
            safety_assessment = self.safety_agent.assess_risk_and_production(
                observation=observation,
                inspection_plan=inspection_plan,
                production_context=production_context
            )
            trace_steps.append(TraceStep(
                step_num=step_idx,
                agent_name="🛡️ Safety & Production Agent",
                action_title="Đánh giá Tác động Lịch dừng máy & An toàn",
                details=f"Mức rủi ro: {safety_assessment.risk_level} | Tác động: {safety_assessment.production_impact_summary} | Cần duyệt: {safety_assessment.requires_approval}"
            ))
            step_idx += 1

        # Nhánh 2: Kịch bản xung đột An toàn vs Sản xuất (GAS_01 rò rỉ khi đơn hàng gấp)
        elif task_plan.scenario_type == "SAFETY_CONFLICT":
            # Gọi Safety Agent đánh giá trước (LLM Call 3)
            safety_assessment = self.safety_agent.assess_risk_and_production(
                observation=observation,
                inspection_plan=None,
                production_context="Đang có đơn hàng xuất xưởng gấp trong 2 giờ tới!"
            )
            trace_steps.append(TraceStep(
                step_num=step_idx,
                agent_name="🛡️ Safety & Production Agent",
                action_title="Đánh giá Xung đột An toàn vs Tiến độ Đơn hàng Gấp",
                details=f"Mức rủi ro: {safety_assessment.risk_level} | Đã tạo {len(safety_assessment.options)} phương án cân bằng | Cần phê duyệt: {safety_assessment.requires_approval}"
            ))
            step_idx += 1

            # Maintenance Agent đề xuất phương án kỹ thuật kiểm tra van xả khí
            inspection_plan = self.maint_agent.prepare_inspection_plan(
                observation=observation,
                target_device="GAS_01",
                user_context="Sự cố rò rỉ khí gas xưởng"
            )
            trace_steps.append(TraceStep(
                step_num=step_idx,
                agent_name="🛠️ Maintenance Agent",
                action_title="Đề xuất Phương án Kỹ thuật Xử lý Hệ thống Khí",
                details=f"Hạng mục khẩn cấp: {', '.join(inspection_plan.tasks[:2])}"
            ))
            step_idx += 1

        # ── BƯỚC 4: FACTORY ACTION AGENT GỌI TOOL & VERIFICATION (PURE PYTHON) ─
        action_result = self.action_agent.execute_actions(
            inspection_plan=inspection_plan,
            safety_assessment=safety_assessment,
            approved_option_id=approved_option_id,
            simulate_timeout_device=simulate_timeout_device,
            user_request_tag=primary_device
        )

        for audit_entry in action_result.audit_trail:
            trace_steps.append(TraceStep(
                step_num=step_idx,
                agent_name="⚡ Factory Action Agent",
                action_title="Tool Execution, Verification & Idempotency Check",
                details=audit_entry
            ))
            step_idx += 1

        # Xác định trạng thái tổng thể
        if safety_assessment and safety_assessment.requires_approval and not approved_option_id:
            overall_status = "PENDING_APPROVAL"
        elif not action_result.success:
            overall_status = "FAILED"
        else:
            overall_status = "COMPLETED"

        # ── BƯỚC 5: SUPERVISOR TỔNG HỢP FINAL REPORT (LLM CALL 4) ─────────────
        final_summary = self._synthesize_final_report(
            user_request=user_request,
            task_plan=task_plan,
            observation=observation,
            inspection_plan=inspection_plan,
            safety_assessment=safety_assessment,
            action_result=action_result,
            trace_steps=trace_steps
        )

        total_ms = (time.time() - start_all) * 1000
        trace_steps.append(TraceStep(
            step_num=step_idx,
            agent_name="👑 Operations Supervisor",
            action_title="Hoàn tất Chu trình Điều phối & Xuất Báo cáo",
            details=f"Tổng thời gian: {total_ms:.1f}ms | Trạng thái: {overall_status}"
        ))

        return FinalReport(
            summary=final_summary,
            scenario_type=task_plan.scenario_type,
            work_orders=action_result.work_orders,
            incidents=action_result.incidents,
            pending_approvals=action_result.approval_requests,
            trace_steps=trace_steps,
            status=overall_status,
            total_execution_ms=total_ms
        )
