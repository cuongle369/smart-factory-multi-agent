"""
Factory Simulator — mô phỏng dữ liệu 6 thiết bị công nghiệp theo kịch bản.
Kịch bản: normal | fault_motor | gas_leak | overload | line_undervoltage
"""
import time
import random
import logging
from typing import Dict, Any, List

from src.common.config import FACTORY_DEVICES

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (Factory-Sim) %(message)s")
logger = logging.getLogger("factory_simulator")

# Danh sách thiết bị
DEVICES = list(FACTORY_DEVICES.keys())  # ["MOTOR_01", "LINE_01", "CONVEYOR_01", "PRESS_01", "GAS_01", "PROBE_01"]


class FactorySimulator:
    """
    Phát luồng telemetry giả lập cho 6 thiết bị nhà máy.
    Hỗ trợ các kịch bản sự cố để BTC thử demo.
    """

    # Baseline trạng thái bình thường
    _BASE_STATE: Dict[str, Dict[str, float]] = {
        "MOTOR_01":    {"current": 14.5, "vibration": 1.8, "temperature": 65.0},
        "LINE_01":     {"voltage": 380.0, "current": 22.0},
        "CONVEYOR_01": {"speed": 1.2, "load": 320.0},
        "PRESS_01":    {"pressure": 6.5},
        "GAS_01":      {"gas": 45.0},
        "PROBE_01":    {"temperature": 820.0},
    }

    def __init__(self, scenario: str = "normal"):
        self.scenario = scenario
        self.step_count = 0
        self.injected: Dict[str, Any] = {}  # manual override

        # Clone base state
        self.state: Dict[str, Dict[str, float]] = {
            dev: dict(vals) for dev, vals in self._BASE_STATE.items()
        }

    def set_scenario(self, scenario: str):
        logger.info(f"⚙️  Scenario → {scenario}")
        self.scenario = scenario

    def inject_fault(self, device_code: str, metric: str, value: float, duration_steps: int = 20):
        """Demo manual fault injection (dùng cho nút Inject Fault trên dashboard)."""
        logger.warning(f"🚨 MANUAL FAULT: {device_code}.{metric} = {value} for {duration_steps} steps")
        self.injected = {
            "device_code": device_code,
            "metric": metric,
            "value": value,
            "expires_step": self.step_count + duration_steps,
        }

    # ------------------------------------------------------------------
    # PRIVATE: generate next value for each device/metric by scenario
    # ------------------------------------------------------------------
    def _next_state(self) -> Dict[str, Dict[str, float]]:
        s = self.scenario
        cur = self.state

        # ── MOTOR_01 ───────────────────────────────────────────────────
        if s == "fault_motor":
            motor_current  = min(32.0, cur["MOTOR_01"]["current"] + random.uniform(0.5, 1.5))
            motor_vibration = min(12.0, cur["MOTOR_01"]["vibration"] + random.uniform(0.3, 0.8))
            motor_temp     = min(110.0, cur["MOTOR_01"]["temperature"] + random.uniform(1.0, 2.5))
        else:
            motor_current  = max(8.0, min(20.0, cur["MOTOR_01"]["current"] + random.uniform(-0.3, 0.3)))
            motor_vibration = max(0.5, min(4.0, cur["MOTOR_01"]["vibration"] + random.uniform(-0.1, 0.1)))
            motor_temp     = max(50.0, min(80.0, cur["MOTOR_01"]["temperature"] + random.uniform(-0.5, 0.5)))

        # ── LINE_01 ────────────────────────────────────────────────────
        if s == "line_undervoltage":
            line_voltage = max(340.0, cur["LINE_01"]["voltage"] - random.uniform(1.0, 3.0))
            line_current = min(35.0, cur["LINE_01"]["current"] + random.uniform(0.2, 0.8))
        else:
            line_voltage = max(370.0, min(400.0, cur["LINE_01"]["voltage"] + random.uniform(-0.5, 0.5)))
            line_current = max(15.0, min(30.0, cur["LINE_01"]["current"] + random.uniform(-0.3, 0.3)))

        # ── CONVEYOR_01 ────────────────────────────────────────────────
        if s == "overload":
            conv_speed = max(0.3, cur["CONVEYOR_01"]["speed"] - random.uniform(0.05, 0.15))
            conv_load  = min(650.0, cur["CONVEYOR_01"]["load"] + random.uniform(10.0, 30.0))
        else:
            conv_speed = max(0.8, min(1.8, cur["CONVEYOR_01"]["speed"] + random.uniform(-0.05, 0.05)))
            conv_load  = max(200.0, min(450.0, cur["CONVEYOR_01"]["load"] + random.uniform(-5.0, 5.0)))

        # ── PRESS_01 ───────────────────────────────────────────────────
        if s == "fault_motor":   # Motor fault → pressure drops
            press_p = max(4.0, cur["PRESS_01"]["pressure"] - random.uniform(0.1, 0.3))
        else:
            press_p = max(5.5, min(8.0, cur["PRESS_01"]["pressure"] + random.uniform(-0.05, 0.05)))

        # ── GAS_01 ────────────────────────────────────────────────────
        if s == "gas_leak":
            gas_ppm = min(500.0, cur["GAS_01"]["gas"] + random.uniform(5.0, 15.0))
        else:
            gas_ppm = max(20.0, min(80.0, cur["GAS_01"]["gas"] + random.uniform(-1.0, 1.0)))

        # ── PROBE_01 ──────────────────────────────────────────────────
        if s in ("overload", "fault_motor"):
            probe_temp = min(950.0, cur["PROBE_01"]["temperature"] + random.uniform(2.0, 5.0))
        else:
            probe_temp = max(780.0, min(870.0, cur["PROBE_01"]["temperature"] + random.uniform(-1.0, 1.0)))

        return {
            "MOTOR_01":    {"current": motor_current,  "vibration": motor_vibration, "temperature": motor_temp},
            "LINE_01":     {"voltage": line_voltage,   "current": line_current},
            "CONVEYOR_01": {"speed": conv_speed,       "load": conv_load},
            "PRESS_01":    {"pressure": press_p},
            "GAS_01":      {"gas": gas_ppm},
            "PROBE_01":    {"temperature": probe_temp},
        }

    # ------------------------------------------------------------------
    # PUBLIC: generate one reading for a device
    # ------------------------------------------------------------------
    def generate_reading(self, device_code: str) -> Dict[str, Any]:
        self.step_count += 1

        # Advance state on first device each round
        if device_code == DEVICES[0]:
            new_state = self._next_state()
            self.state = {dev: {k: round(v, 2) for k, v in vals.items()} for dev, vals in new_state.items()}

        metrics = dict(self.state.get(device_code, {}))

        # Apply manual injection override
        inj = self.injected
        if inj and inj["device_code"] == device_code and self.step_count <= inj["expires_step"]:
            metrics[inj["metric"]] = inj["value"]
        elif inj and self.step_count > inj.get("expires_step", 0):
            self.injected = {}

        return {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "event_time": time.time(),
            "device_id": device_code,
            "device_name": FACTORY_DEVICES[device_code]["name"],
            "criticality": FACTORY_DEVICES[device_code]["criticality"],
            "metrics": metrics,
            "protocol": "SIMULATOR",
        }

    def generate_all(self) -> List[Dict[str, Any]]:
        """Generate readings for all 6 devices at once."""
        # Advance state once
        new_state = self._next_state()
        self.state = {dev: {k: round(v, 2) for k, v in vals.items()} for dev, vals in new_state.items()}
        self.step_count += 1

        readings = []
        for dev_code in DEVICES:
            metrics = dict(self.state[dev_code])
            inj = self.injected
            if inj and inj["device_code"] == dev_code and self.step_count <= inj["expires_step"]:
                metrics[inj["metric"]] = inj["value"]
            readings.append({
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "event_time": time.time(),
                "device_id": dev_code,
                "device_name": FACTORY_DEVICES[dev_code]["name"],
                "criticality": FACTORY_DEVICES[dev_code]["criticality"],
                "metrics": metrics,
                "protocol": "SIMULATOR",
            })
        return readings
