"""
Unit test kiểm thử hệ thống Enterprise Tool Mocks (CMMS, Incident, Approval API).
Chạy: python tests/test_tools.py
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.tools.cmms_api import CMMSApi
from src.tools.incident_api import IncidentApi
from src.tools.approval_api import ApprovalApi


def test_cmms_idempotency_and_verification():
    print("\n" + "="*60)
    print("🛠️ Test CMMS API (Idempotency & Verification)")
    print("="*60)

    cmms = CMMSApi()

    # 1. Tạo Work Order lần 1
    key = "TEST-MOTOR_01-20260816-0900"
    wo1 = cmms.create_work_order(
        device_code="MOTOR_01",
        title="Kiểm tra độ rung và dòng tải",
        priority="HIGH",
        tasks=["Đo độ rung", "Đo dòng tải"],
        idempotency_key=key
    )
    print(f"1. Tạo lần 1: ID={wo1['id']}, Reused={wo1.get('reused', False)}")
    assert wo1["id"].startswith("WO-2026-")
    assert wo1.get("reused") == False

    # 2. Tạo lại với CÙNG idempotency_key (mô phỏng retry mạng)
    wo2 = cmms.create_work_order(
        device_code="MOTOR_01",
        title="Kiểm tra độ rung và dòng tải",
        priority="HIGH",
        tasks=["Đo độ rung", "Đo dòng tải"],
        idempotency_key=key
    )
    print(f"2. Retry lần 2: ID={wo2['id']}, Reused={wo2.get('reused', False)}")
    assert wo2["id"] == wo1["id"], "❌ FAIL: Không tái sử dụng đúng Work Order cũ!"
    assert wo2.get("reused") == True, "❌ FAIL: Cờ reused phải là True!"
    print("   ✅ PASS: Idempotency ngăn chặn tạo trùng lặp thành công!")

    # 3. Verification
    verified_wo = cmms.get_work_order(wo1["id"])
    print(f"3. Verification: ID={verified_wo['id']}, Verified={verified_wo['verified']}")
    assert verified_wo["verified"] == True
    print("   ✅ PASS: Verification đọc lại xác thực thành công!")

    # 4. Mô phỏng Timeout (Kịch bản 3)
    timeout_key = "TIMEOUT-TEST-LINE_01-20260816"
    timeout_caught = False
    try:
        cmms.create_work_order(
            device_code="LINE_01",
            title="Kiểm tra điện áp",
            priority="MEDIUM",
            tasks=["Đo điện áp"],
            idempotency_key=timeout_key,
            force_timeout=True
        )
    except TimeoutError as e:
        timeout_caught = True
        print(f"4. Timeout simulation: Bắt được lỗi kỳ vọng '{e}'")

    assert timeout_caught, "❌ FAIL: Phải bắt được TimeoutError!"
    
    # Kiểm tra recovery sau timeout bằng idempotency
    recovered_wo = cmms.create_work_order(
        device_code="LINE_01",
        title="Kiểm tra điện áp",
        priority="MEDIUM",
        tasks=["Đo điện áp"],
        idempotency_key=timeout_key
    )
    print(f"   Phục hồi sau timeout: ID={recovered_wo['id']}, Reused={recovered_wo['reused']}")
    assert recovered_wo["reused"] == True
    print("   ✅ PASS: Phục hồi sau timeout với Idempotency thành công 100%!")


def test_incident_and_approval():
    print("\n" + "="*60)
    print("🛡️ Test Incident & Human Approval API")
    print("="*60)

    # 1. Incident API
    inc_api = IncidentApi()
    inc = inc_api.create_incident(
        severity="CRITICAL",
        affected_devices=["GAS_01"],
        title="Rò rỉ khí gas vượt ngưỡng",
        reason="Nồng độ gas tăng liên tục",
        mitigation_plan="Giảm tải 50% và bật quạt thông gió",
        idempotency_key="GAS-INC-001"
    )
    print(f"1. Tạo sự cố: ID={inc['id']}, Severity={inc['severity']}")
    assert inc["id"].startswith("INC-2026-")
    print("   ✅ PASS: Incident created successfully!")

    # 2. Approval API
    appr_api = ApprovalApi()
    options = [
        {"option_id": "A", "title": "Tiếp tục chạy", "safety_risk": "MEDIUM"},
        {"option_id": "B", "title": "Giảm 50% công suất", "safety_risk": "LOW"},
        {"option_id": "C", "title": "Dừng ngay lập tức", "safety_risk": "NONE"}
    ]
    req = appr_api.request_approval(
        action_type="SAFETY_ACTION",
        title="Phương án xử lý khí gas GAS_01",
        summary="Cần quyết định giữa an toàn và đơn hàng gấp",
        options=options,
        urgency="CRITICAL",
        idempotency_key="GAS-APPR-001"
    )
    print(f"2. Gửi duyệt: ID={req['id']}, Status={req['status']}")
    assert req["status"] == "PENDING"
    
    # Lấy danh sách pending
    pending = appr_api.get_pending_approvals()
    assert len(pending) >= 1
    
    # Quản lý ca phê duyệt Option B
    resolved = appr_api.resolve_approval(
        approval_id=req["id"],
        decision="APPROVED",
        selected_option="B",
        resolved_by="Trần Văn Quản Lý (Ca A)",
        note="Đồng ý giảm công suất để đảm bảo an toàn"
    )
    print(f"3. Quản lý duyệt: Status={resolved['status']}, Option={resolved['selected_option']}, By={resolved['resolved_by']}")
    assert resolved["status"] == "APPROVED"
    assert resolved["selected_option"] == "B"
    print("   ✅ PASS: Human Approval flow hoạt động chuẩn xác!")


if __name__ == "__main__":
    test_cmms_idempotency_and_verification()
    test_incident_and_approval()
    print("\n" + "="*60)
    print("🎉 TẤT CẢ UNIT TESTS TOOLS & SCHEMAS ĐỀU PASS 100%!")
    print("="*60)
