"""
Agent 3: Maintenance Agent (Kỹ sư bảo trì AI).
Sử dụng LLM Call để phân tích bối cảnh dữ liệu IoT thực tế (telemetry, MOMENT anomaly, Chronos forecast, data freshness)
và sinh ra kế hoạch kiểm tra (InspectionPlan) sát thực tế, không dùng template cứng nhắc.
"""
import time
import logging
from typing import Dict, List, Any, Optional

from src.ai.llm_client import llm_client
from src.tools.cmms_api import cmms_client
from src.agents.schemas import ObservationReport, InspectionPlan

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Maint-Agent) %(message)s")
logger = logging.getLogger("maintenance_agent")


class MaintenanceAgent:
    """
    Agent 3: Kỹ sư Bảo trì AI (Lập kế hoạch và tạo nội dung kiểm tra).
    """
    def __init__(self):
        self.cmms = cmms_client
        self.llm = llm_client

    def prepare_inspection_plan(
        self,
        observation: ObservationReport,
        target_device: str,
        user_context: str = ""
    ) -> InspectionPlan:
        """
        Nhận báo cáo quan sát từ IoT Agent và lập kế hoạch kiểm tra kỹ thuật.
        """
        start_t = time.time()
        obs_dev = observation.devices.get(target_device)
        dev_name = obs_dev.device_name if obs_dev else target_device
        
        # 1. Đọc lịch sử bảo trì gần nhất từ CMMS
        recent_wos = self.cmms.list_work_orders(device_code=target_device, limit=3)
        history_summary = "Chưa có lịch sử bảo trì gần đây"
        if recent_wos:
            last_wo = recent_wos[0]
            history_summary = f"Lệnh gần nhất: {last_wo['id']} ({last_wo['title']}) lúc {last_wo.get('created_at', '')} - Trạng thái: {last_wo['status']}"

        # 2. Xây dựng Prompt ngữ cảnh cho LLM
        prompt = f"""
Bạn là Kỹ sư Trưởng Bảo trì Cơ điện Nhà máy Thông minh (Chief Industrial Maintenance Engineer).

=== THÔNG TIN THIẾT BỊ VÀ QUAN SÁT IOT THỜI GIAN THỰC ===
- Mã thiết bị: {target_device} ({dev_name})
- Yêu cầu từ Quản lý: {user_context}
- Dữ liệu cảm biến mới nhất: {obs_dev.latest_metrics if obs_dev else {}}
- Chỉ số Z-Score độ lệch chuẩn: {obs_dev.z_scores if obs_dev else {}}
- Phát hiện bất thường (MOMENT AI Anomaly Score): {obs_dev.anomaly_score if obs_dev else 0.0}/1.0 (Trạng thái: {'🚨 BẤT THƯỜNG' if obs_dev and obs_dev.is_anomaly else '✅ BÌNH THƯỜNG'})
- Các chỉ số bất thường: {obs_dev.anomaly_metrics if obs_dev else []}
- Dự báo xu hướng tương lai (Chronos Foundation Forecaster): {obs_dev.forecast_p50 if obs_dev else {}} (Xu hướng: {obs_dev.trend if obs_dev else 'STABLE'})
- Trạng thái độ tươi dữ liệu (Data Freshness): {obs_dev.freshness_note if obs_dev else 'Không rõ'} (Cũ: {obs_dev.is_stale if obs_dev else False})
- Lịch sử bảo trì trong CMMS: {history_summary}

=== YÊU CẦU LẬP KẾ HOẠCH BẢO TRÌ (INSPECTION PLAN) ===
Dựa vào tình trạng thực tế của thiết bị ở trên, hãy lập kế hoạch kiểm tra chuyên sâu phù hợp:
1. Nếu dữ liệu có độ rung cao / nhiệt độ cao -> Tập trung vào ổ trục, vòng bi, bôi trơn, siết chân đế.
2. Nếu dữ liệu bị cũ (is_stale = True) -> BẮT BUỘC có bước đo thực tế tại hiện trường trước khi thao tác.
3. Nếu dự báo Chronos cho thấy xu thế tăng nguy hiểm -> Nâng mức ưu tiên (URGENT / HIGH) và ước tính số phút cần can thiệp.

Hãy trả về kết quả dưới định dạng JSON thuần túy (không dùng markdown fences):
{{
  "device_code": "{target_device}",
  "device_name": "{dev_name}",
  "priority": "LOW|MEDIUM|HIGH|URGENT",
  "tasks": [
    "Hạng mục kiểm tra cụ thể 1 (nêu rõ thông số cần đo dựa trên dữ liệu IoT)",
    "Hạng mục kiểm tra 2",
    "Hạng mục kiểm tra 3"
  ],
  "estimated_minutes": 45,
  "urgency_minutes": 20,
  "recommended_time": "Thời điểm thực hiện khuyến nghị (ví dụ: Trước ca sản xuất tiếp theo lúc 06:00)",
  "notes": "Ghi chú an toàn hoặc lưu ý về độ tin cậy của dữ liệu IoT"
}}
"""
        # 3. Gọi LLM
        plan_dict = self.llm.call_json(prompt, system_instruction="Bạn là Kỹ sư bảo trì công nghiệp chính xác và bám sát dữ liệu IoT.")
        
        # Fallback an toàn nếu LLM gặp sự cố
        if not plan_dict or "tasks" not in plan_dict:
            logger.warning("⚠️ LLM không phản hồi hợp lệ cho Maintenance Plan, kích hoạt Fallback Plan.")
            is_stale_flag = obs_dev.is_stale if obs_dev else False
            tasks_fallback = [
                f"Đo đạc kiểm tra thông số vận hành thực tế của {target_device}",
                "Kiểm tra cơ khí, dây dẫn và các điểm đấu nối",
                "Kiểm tra hệ thống bôi trơn và làm mát"
            ]
            if is_stale_flag:
                tasks_fallback.insert(0, "⚠️ Đo kiểm thực tế bằng thiết bị cầm tay do dữ liệu MQTT bị trễ")

            plan_dict = {
                "device_code": target_device,
                "device_name": dev_name,
                "priority": "HIGH" if (obs_dev and obs_dev.is_anomaly) else "MEDIUM",
                "tasks": tasks_fallback,
                "estimated_minutes": 45,
                "urgency_minutes": 30 if (obs_dev and obs_dev.is_anomaly) else None,
                "recommended_time": "Trước ca sản xuất tiếp theo",
                "notes": "Dữ liệu được tạo bằng quy trình dự phòng kỹ thuật."
            }

        elapsed = (time.time() - start_t) * 1000
        logger.info(f"🛠️ [Maintenance Agent] Đã lập kế hoạch cho {target_device} ({elapsed:.1f}ms). Priority: {plan_dict.get('priority')}, Tasks: {len(plan_dict.get('tasks', []))}")

        return InspectionPlan(
            device_code=target_device,
            device_name=dev_name,
            priority=plan_dict.get("priority", "MEDIUM"),
            tasks=plan_dict.get("tasks", []),
            estimated_minutes=int(plan_dict.get("estimated_minutes", 45)),
            urgency_minutes=plan_dict.get("urgency_minutes"),
            recommended_time=plan_dict.get("recommended_time", "Trước ca sản xuất tiếp theo"),
            iot_evidence=obs_dev.latest_metrics if obs_dev else {},
            last_wo_summary=history_summary,
            notes=plan_dict.get("notes", "")
        )
