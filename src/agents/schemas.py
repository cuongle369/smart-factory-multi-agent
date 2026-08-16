"""
Data Schemas & Contracts cho 5 Agent trong hệ thống Smart Factory Multi-Agent.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
import time


# ==============================================================================
# AGENT 2 (IoT Observer) SCHEMAS
# ==============================================================================
@dataclass
class DeviceObservation:
    device_id: str
    device_name: str
    criticality: str
    latest_metrics: Dict[str, float]
    z_scores: Dict[str, float]
    anomaly_score: float = 0.0          # Từ MOMENT-1-small (0.0 -> 1.0)
    is_anomaly: bool = False            # True nếu MOMENT hoặc zscore phát hiện
    anomaly_metrics: List[str] = field(default_factory=list)
    forecast_p50: Dict[str, List[float]] = field(default_factory=dict) # Từ Chronos
    trend: str = "STABLE"               # RISING | FALLING | STABLE
    is_stale: bool = False              # True nếu dữ liệu cũ quá DATA_FRESHNESS_SEC
    staleness_sec: float = 0.0
    freshness_note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "criticality": self.criticality,
            "latest_metrics": self.latest_metrics,
            "z_scores": self.z_scores,
            "anomaly_score": round(self.anomaly_score, 3),
            "is_anomaly": self.is_anomaly,
            "anomaly_metrics": self.anomaly_metrics,
            "forecast_p50": self.forecast_p50,
            "trend": self.trend,
            "is_stale": self.is_stale,
            "staleness_sec": round(self.staleness_sec, 1),
            "freshness_note": self.freshness_note
        }


@dataclass
class ObservationReport:
    devices: Dict[str, DeviceObservation]
    captured_at: float = field(default_factory=time.time)
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "captured_at": self.captured_at,
            "summary": self.summary,
            "devices": {k: v.to_dict() for k, v in self.devices.items()}
        }


# ==============================================================================
# AGENT 1 (Supervisor) TASK PLAN SCHEMA
# ==============================================================================
@dataclass
class TaskPlan:
    scenario_type: str                  # MAINTENANCE_PREP | SAFETY_CONFLICT | TOOL_FAULT
    target_devices: List[str]           # e.g. ["MOTOR_01", "CONVEYOR_01", "LINE_01"]
    intent_summary: str                 # Tóm tắt ý định người dùng
    urgency: str = "NORMAL"             # NORMAL | HIGH | CRITICAL
    requires_safety_check: bool = True
    context_notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_type": self.scenario_type,
            "target_devices": self.target_devices,
            "intent_summary": self.intent_summary,
            "urgency": self.urgency,
            "requires_safety_check": self.requires_safety_check,
            "context_notes": self.context_notes
        }


# ==============================================================================
# AGENT 3 (Maintenance) INSPECTION PLAN SCHEMA
# ==============================================================================
@dataclass
class InspectionPlan:
    device_code: str
    device_name: str
    priority: str                       # LOW | MEDIUM | HIGH | URGENT
    tasks: List[str]                    # Danh sách các hạng mục kiểm tra do LLM sinh
    estimated_minutes: int              # Thời gian ước tính thực hiện
    urgency_minutes: Optional[int] = None # Số phút còn lại trước khi chạm ngưỡng nguy hiểm
    recommended_time: str = ""          # Khuyến nghị thời điểm làm (trước ca, trong ca...)
    iot_evidence: Dict[str, Any] = field(default_factory=dict) # Bằng chứng số liệu
    last_wo_summary: str = ""           # Lịch sử bảo trì gần nhất
    notes: str = ""                     # Ghi chú đặc biệt (ví dụ dữ liệu cũ)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_code": self.device_code,
            "device_name": self.device_name,
            "priority": self.priority,
            "tasks": self.tasks,
            "estimated_minutes": self.estimated_minutes,
            "urgency_minutes": self.urgency_minutes,
            "recommended_time": self.recommended_time,
            "iot_evidence": self.iot_evidence,
            "last_wo_summary": self.last_wo_summary,
            "notes": self.notes
        }


# ==============================================================================
# AGENT 4 (Safety & Production) ASSESSMENT SCHEMA
# ==============================================================================
@dataclass
class SafetyOption:
    option_id: str                      # "A", "B", "C"
    title: str
    action_description: str
    production_impact: str              # e.g. "Không ảnh hưởng đơn hàng", "Trễ 2h"
    safety_risk: str                    # NONE | LOW | MEDIUM | HIGH
    recommended: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "option_id": self.option_id,
            "title": self.title,
            "action_description": self.action_description,
            "production_impact": self.production_impact,
            "safety_risk": self.safety_risk,
            "recommended": self.recommended
        }


@dataclass
class SafetyAssessment:
    risk_level: str                     # SAFE | MONITOR | ALERT | CRITICAL
    affected_devices: List[str]
    production_impact_summary: str
    requires_approval: bool             # True nếu cần Quản lý ca phê duyệt
    options: List[SafetyOption] = field(default_factory=list) # Các phương án khi có xung đột
    time_to_critical: str = ""          # Thời gian dự kiến nguy hiểm từ Chronos
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "risk_level": self.risk_level,
            "affected_devices": self.affected_devices,
            "production_impact_summary": self.production_impact_summary,
            "requires_approval": self.requires_approval,
            "options": [opt.to_dict() for opt in self.options],
            "time_to_critical": self.time_to_critical,
            "rationale": self.rationale
        }


# ==============================================================================
# AGENT 5 (Action & Audit) ACTION SCHEMAS
# ==============================================================================
@dataclass
class ActionRecord:
    action_type: str                    # WORK_ORDER | INCIDENT | APPROVAL_REQUEST
    record_id: str                      # e.g. WO-2026-0001, INC-2026-0001
    idempotency_key: str
    status: str                         # CREATED | REUSED | PENDING | FAILED
    verified: bool                      # Đã được đọc lại và xác thực qua API
    verified_at: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    audit_note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_type": self.action_type,
            "record_id": self.record_id,
            "idempotency_key": self.idempotency_key,
            "status": self.status,
            "verified": self.verified,
            "verified_at": self.verified_at,
            "details": self.details,
            "audit_note": self.audit_note
        }


@dataclass
class TraceStep:
    step_num: int
    agent_name: str                     # e.g. "👑 Supervisor", "📡 IoT Observer"
    action_title: str
    details: str
    status: str = "SUCCESS"             # SUCCESS | WARNING | ERROR | PENDING_APPROVAL
    timestamp: str = field(default_factory=lambda: time.strftime("%H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_num": self.step_num,
            "agent_name": self.agent_name,
            "action_title": self.action_title,
            "details": self.details,
            "status": self.status,
            "timestamp": self.timestamp
        }


@dataclass
class ActionResult:
    work_orders: List[ActionRecord] = field(default_factory=list)
    incidents: List[ActionRecord] = field(default_factory=list)
    approval_requests: List[Dict[str, Any]] = field(default_factory=list)
    audit_trail: List[str] = field(default_factory=list)
    success: bool = True
    error_message: str = ""


# ==============================================================================
# FINAL CONSOLIDATED REPORT
# ==============================================================================
@dataclass
class FinalReport:
    summary: str
    scenario_type: str
    work_orders: List[ActionRecord] = field(default_factory=list)
    incidents: List[ActionRecord] = field(default_factory=list)
    pending_approvals: List[Dict[str, Any]] = field(default_factory=list)
    trace_steps: List[TraceStep] = field(default_factory=list)
    status: str = "COMPLETED"           # COMPLETED | PENDING_APPROVAL | PARTIAL | FAILED
    total_execution_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "summary": self.summary,
            "scenario_type": self.scenario_type,
            "work_orders": [wo.to_dict() for wo in self.work_orders],
            "incidents": [inc.to_dict() for inc in self.incidents],
            "pending_approvals": self.pending_approvals,
            "trace_steps": [t.to_dict() for t in self.trace_steps],
            "status": self.status,
            "total_execution_ms": round(self.total_execution_ms, 2)
        }
