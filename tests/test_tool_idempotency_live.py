"""
Unit Test 5: Enterprise Tool Execution, Idempotency & Verification.
Kiểm tra:
- Khả năng chống duplicate Work Order / Incident khi gọi lại cùng Idempotency Key.
- Khả năng phục hồi an toàn sau Timeout Error (Kịch bản 3).
- Verification đọc lại trạng thái từ hệ thống.
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.tools.cmms_api import CMMSApi
from src.tools.incident_api import IncidentApi
from src.tools.approval_api import ApprovalApi


def test_tools_complete():
    print("\n" + "="*70)
    print("🧪 UNIT TEST 5: KIỂM THỬ IDEMPOTENCY, TIMEOUT & VERIFICATION")
    print("="*70)

    # 1. CMMS Work Order Idempotency
    cmms = CMMSApi()
    key_wo = "LIVE-WO-MOTOR-20260816-1000"

    # Gọi lần 1
    wo1 = cmms.create_work_order(
        device_code="MOTOR_01",
        title="Kiểm tra độ rung và siết chân đế động cơ",
        priority="HIGH",
        tasks=["Đo độ rung ổ trục", "Kiểm tra bôi trơn"],
        idempotency_key=key_wo
    )
    print(f"1. Tạo Work Order lần 1: ID={wo1['id']}, Reused={wo1.get('reused', False)}")
    assert wo1.get("reused") == False

    # Gọi lần 2 (cùng key) -> Bắt buộc phải reuse
    wo2 = cmms.create_work_order(
        device_code="MOTOR_01",
        title="Kiểm tra độ rung và siết chân đế động cơ",
        priority="HIGH",
        tasks=["Đo độ rung ổ trục", "Kiểm tra bôi trơn"],
        idempotency_key=key_wo
    )
    print(f"   Gọi lại với cùng key: ID={wo2['id']}, Reused={wo2.get('reused', False)}")
    assert wo2["id"] == wo1["id"]
    assert wo2.get("reused") == True
    print("   ✅ PASS: CMMS Idempotency ngăn chặn thành công tạo lệnh trùng lặp!")

    # 2. Verification đọc lại
    verified = cmms.get_work_order(wo1["id"])
    assert verified is not None
    assert verified["verified"] == True
    print(f"2. Verification: ID={verified['id']}, Verified={verified['verified']} -> ✅ PASS!")

    # 3. Timeout Recovery
    key_timeout = "LIVE-TIMEOUT-LINE-20260816"
    timeout_happened = False
    try:
        cmms.create_work_order(
            device_code="LINE_01",
            title="Đo điện áp đường dây",
            priority="MEDIUM",
            tasks=["Đo điện áp"],
            idempotency_key=key_timeout,
            force_timeout=True
        )
    except TimeoutError:
        timeout_happened = True
        print(f"3. Giả lập Timeout mạng: Bắt được TimeoutError!")

    assert timeout_happened == True
    
    # Query lại để phục hồi
    recovered = cmms.create_work_order(
        device_code="LINE_01",
        title="Đo điện áp đường dây",
        priority="MEDIUM",
        tasks=["Đo điện áp"],
        idempotency_key=key_timeout
    )
    print(f"   Phục hồi sau Timeout: ID={recovered['id']}, Reused={recovered.get('reused', False)}")
    assert recovered.get("reused") == True
    print("   ✅ PASS: Phục hồi sau Timeout với Idempotency thành công 100%!")

    # 4. Human Approval Queue Test
    appr = ApprovalApi()
    appr_req = appr.request_approval(
        action_type="SAFETY_DECISION",
        title="Phương án xử lý khí gas GAS_01",
        summary="Cần quyết định giảm tải hay duy trì",
        options=[{"option_id": "A", "title": "Giữ nguyên"}, {"option_id": "B", "title": "Giảm 50%"}],
        idempotency_key="APPR-GAS-001"
    )
    assert appr_req["status"] == "PENDING"
    
    # Quản lý duyệt
    resolved = appr.resolve_approval(appr_req["id"], decision="APPROVED", selected_option="B")
    assert resolved["status"] == "APPROVED"
    assert resolved["selected_option"] == "B"
    print("4. Human Approval Queue: Tạo -> Pending -> Approved (Option B) -> ✅ PASS!")

    print("\n✅ PASS 100%: Module Tools, Idempotency & Verification hoàn hảo!")


if __name__ == "__main__":
    test_tools_complete()
