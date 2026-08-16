"""
Agent 4: Safety & Production Agent (Đánh giá An toàn & Tác động Sản xuất).
Sử dụng LLM Call để phân tích rủi ro an toàn (đặc biệt khi có rò rỉ khí gas GAS_01 / tăng áp lò PRESS_01),
đánh giá tác động đến tiến độ sản xuất/đơn hàng gấp, và tự động đề xuất 3 phương án (A, B, C) kèm trade-off khi có xung đột.
"""
import time
import logging
from typing import Dict, List, Any, Optional

from src.ai.llm_client import llm_client
from src.agents.schemas import ObservationReport, InspectionPlan, SafetyAssessment, SafetyOption

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Safety-Agent) %(message)s")
logger = logging.getLogger("safety_agent")


class SafetyProductionAgent:
    """
    Agent 4: Chuyên gia An toàn & Điều độ Sản xuất.
    """
    def __init__(self):
        self.llm = llm_client

    def assess_risk_and_production(
        self,
        observation: ObservationReport,
        inspection_plan: Optional[InspectionPlan] = None,
        production_context: str = "Đang trong ca sản xuất tiêu chuẩn"
    ) -> SafetyAssessment:
        """
        Đánh giá an toàn và tác động sản xuất từ báo cáo IoT và kế hoạch bảo trì.
        """
        start_t = time.time()
        
        # 1. Trích xuất các thiết bị nhạy cảm an toàn
        gas_dev = observation.devices.get("GAS_01")
        press_dev = observation.devices.get("PRESS_01")
        motor_dev = observation.devices.get("MOTOR_01")

        has_critical_sensor = False
        if gas_dev and (gas_dev.is_anomaly or gas_dev.latest_metrics.get("gas", 0) > 80.0):
            has_critical_sensor = True
        if press_dev and (press_dev.is_anomaly or press_dev.latest_metrics.get("pressure", 0) > 7.5):
            has_critical_sensor = True

        # 2. Xây dựng Prompt cho LLM
        prompt = f"""
Bạn là Trưởng ban An toàn Môi trường Lao động (EHS) kiêm Giám đốc Điều độ Sản xuất Nhà máy Thông minh.

=== DỮ LIỆU CẢM BIẾN AN TOÀN & THIẾT BỊ ===
- Cảm biến khí xưởng (GAS_01): {gas_dev.latest_metrics if gas_dev else {}} (Anomaly Score: {gas_dev.anomaly_score if gas_dev else 0.0}, Dự báo Chronos: {gas_dev.forecast_p50 if gas_dev else {}})
- Cảm biến áp suất lò (PRESS_01): {press_dev.latest_metrics if press_dev else {}}
- Động cơ băng chuyền (MOTOR_01): {motor_dev.latest_metrics if motor_dev else {}}
- Toàn bộ quan sát: {observation.summary}

=== KẾ HOẠCH BẢO TRÌ ĐỀ XUẤT (NẾU CÓ) ===
- Thiết bị: {inspection_plan.device_code if inspection_plan else 'Không có'}
- Thời gian dừng dự kiến: {inspection_plan.estimated_minutes if inspection_plan else 0} phút
- Mức độ ưu tiên: {inspection_plan.priority if inspection_plan else 'N/A'}

=== BỐI CẢNH ĐƠN HÀNG SẢN XUẤT ===
- Bối cảnh: {production_context}

=== YÊU CẦU ĐÁNH GIÁ (SAFETY & PRODUCTION ASSESSMENT) ===
1. Đánh giá mức độ rủi ro an toàn: SAFE (an toàn), MONITOR (giám sát), ALERT (báo động), CRITICAL (nguy cấp).
2. Đánh giá tác động đến sản xuất và đơn hàng.
3. NẾU CÓ XUNG ĐỘT (ví dụ: Khí gas tăng / thiết bị nguy hiểm nhưng có đơn hàng gấp, hoặc cần dừng máy lâu ảnh hưởng giao hàng):
   - BẮT BUỘC đặt requires_approval = true.
   - BẮT BUỘC đề xuất 3 phương án (A, B, C) cụ thể:
     * Option A: Ưu tiên tối đa sản xuất (chấp nhận rủi ro an toàn ở mức có kiểm soát).
     * Option B: Cân bằng (giảm công suất / điều chỉnh quy trình + tăng cường an toàn) -> KHUYẾN NGHỊ.
     * Option C: Ưu tiên tuyệt đối an toàn (dừng chuyền / sơ tán ngay lập tức).
4. NẾU KHÔNG CÓ XUNG ĐỘT (bảo trì định kỳ bình thường):
   - requires_approval = false (trừ khi can thiệp nguy hiểm).
   - options = [] (không cần tạo lựa chọn).

Hãy trả về kết quả dưới định dạng JSON thuần túy (không dùng markdown fences):
{{
  "risk_level": "SAFE|MONITOR|ALERT|CRITICAL",
  "affected_devices": ["GAS_01", ...],
  "production_impact_summary": "Tóm tắt tác động đến kế hoạch giao hàng và sản lượng",
  "requires_approval": true|false,
  "time_to_critical": "Dự kiến 90 giây vượt ngưỡng nguy hiểm nếu tiếp tục tăng",
  "rationale": "Giải thích ngắn gọn lý do đánh giá",
  "options": [
    {{
      "option_id": "A",
      "title": "Tiêu đề phương án A (Ưu tiên Sản xuất)",
      "action_description": "Tiếp tục chạy bình thường, cử 1 kỹ sư giám sát trực tiếp tại hiện trường đo nồng độ liên tục 3 phút/lần",
      "production_impact": "Không ảnh hưởng đơn hàng",
      "safety_risk": "HIGH",
      "recommended": false
    }},
    {{
      "option_id": "B",
      "title": "Tiêu đề phương án B (Phương án Cân bằng)",
      "action_description": "Giảm tốc độ băng chuyền xuống 60%, kích hoạt quạt thông gió công nghiệp xả khí gas và hoàn tất 80% đơn hàng trước khi dừng máy 45p",
      "production_impact": "Trễ tiến độ 1.5 giờ",
      "safety_risk": "LOW",
      "recommended": true
    }},
    {{
      "option_id": "C",
      "title": "Tiêu đề phương án C (An toàn Tuyệt đối)",
      "action_description": "Ngắt điện toàn bộ dây chuyền ngay lập tức, dừng khẩn cấp để đội cơ điện vào khóa van an toàn",
      "production_impact": "Hủy đơn hàng hiện tại",
      "safety_risk": "NONE",
      "recommended": false
    }}
  ]
}}
"""
        # 3. Gọi LLM
        res_dict = self.llm.call_json(prompt, system_instruction="Bạn là Chuyên gia An toàn & Quản lý Sản xuất công nghiệp sắc sảo.")

        # Fallback logic
        if not res_dict or "risk_level" not in res_dict:
            logger.warning("⚠️ LLM không phản hồi hợp lệ cho Safety Assessment, kích hoạt Fallback.")
            if has_critical_sensor:
                res_dict = {
                    "risk_level": "ALERT",
                    "affected_devices": ["GAS_01"] if gas_dev and gas_dev.is_anomaly else ["MOTOR_01"],
                    "production_impact_summary": "Sự cố có nguy cơ làm gián đoạn đơn hàng đang sản xuất.",
                    "requires_approval": True,
                    "time_to_critical": "~2 phút theo dự báo xu thế Chronos",
                    "rationale": "Phát hiện nồng độ khí gas hoặc thông số bất thường vượt ngưỡng phân phối.",
                    "options": [
                        {"option_id": "A", "title": "Duy trì sản xuất có giám sát", "action_description": "Tiếp tục chạy và đo kiểm liên tục 3 phút/lần", "production_impact": "Đúng hạn", "safety_risk": "MEDIUM", "recommended": False},
                        {"option_id": "B", "title": "Giảm 50% công suất & Bật thông gió", "action_description": "Hạ tải chuyền sản xuất và kích hoạt hệ thống hút khí", "production_impact": "Trễ ~1.5h", "safety_risk": "LOW", "recommended": True},
                        {"option_id": "C", "title": "Dừng khẩn cấp dây chuyền", "action_description": "Ngắt điện toàn bộ khu vực và sơ tán nhân sự", "production_impact": "Hủy đơn hàng", "safety_risk": "NONE", "recommended": False}
                    ]
                }
            else:
                res_dict = {
                    "risk_level": "SAFE",
                    "affected_devices": [],
                    "production_impact_summary": "Thực hiện bảo trì ngoài giờ sản xuất chính hoặc trước ca, không ảnh hưởng đơn hàng.",
                    "requires_approval": False,
                    "time_to_critical": "Không có nguy cơ tức thời",
                    "rationale": "Các chỉ số an toàn nằm trong ngưỡng kiểm soát cho phép.",
                    "options": []
                }

        parsed_options = [
            SafetyOption(
                option_id=opt.get("option_id", "A"),
                title=opt.get("title", ""),
                action_description=opt.get("action_description", ""),
                production_impact=opt.get("production_impact", ""),
                safety_risk=opt.get("safety_risk", "LOW"),
                recommended=opt.get("recommended", False)
            )
            for opt in res_dict.get("options", [])
        ]

        elapsed = (time.time() - start_t) * 1000
        logger.info(f"🛡️ [Safety Agent] Đã đánh giá ({elapsed:.1f}ms). Risk: {res_dict.get('risk_level')}, Approval Needed: {res_dict.get('requires_approval')}, Options: {len(parsed_options)}")

        return SafetyAssessment(
            risk_level=res_dict.get("risk_level", "SAFE"),
            affected_devices=res_dict.get("affected_devices", []),
            production_impact_summary=res_dict.get("production_impact_summary", ""),
            requires_approval=res_dict.get("requires_approval", False),
            options=parsed_options,
            time_to_critical=res_dict.get("time_to_critical", ""),
            rationale=res_dict.get("rationale", "")
        )
