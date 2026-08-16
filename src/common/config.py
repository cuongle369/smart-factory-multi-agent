import os
from typing import Dict
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

# ==============================================================================
# FACTORY DEVICE SPECIFICATION
# Cập nhật đây sau khi BTC công bố schema MQTT chính thức
# ==============================================================================
FACTORY_DEVICES: Dict[str, Dict] = {
    "MOTOR_01": {
        "name": "Động cơ băng chuyền 1",
        "criticality": "HIGH",
        "metrics": {
            "current":     {"unit": "A",     "display": "Dòng điện"},
            "vibration":   {"unit": "mm/s",  "display": "Độ rung"},
            "temperature": {"unit": "°C",    "display": "Nhiệt độ"},
        },
    },
    "LINE_01": {
        "name": "Đường dây chính",
        "criticality": "HIGH",
        "metrics": {
            "voltage": {"unit": "V", "display": "Điện áp"},
            "current": {"unit": "A", "display": "Dòng điện"},
        },
    },
    "CONVEYOR_01": {
        "name": "Băng chuyền 1",
        "criticality": "MEDIUM",
        "metrics": {
            "speed": {"unit": "m/s", "display": "Tốc độ"},
            "load":  {"unit": "kg",  "display": "Tải trọng"},
        },
    },
    "PRESS_01": {
        "name": "Cảm biến áp suất lò",
        "criticality": "HIGH",
        "metrics": {
            "pressure": {"unit": "bar", "display": "Áp suất"},
        },
    },
    "GAS_01": {
        "name": "Cảm biến khí xưởng",
        "criticality": "CRITICAL",
        "metrics": {
            "gas": {"unit": "ppm", "display": "Nồng độ khí"},
        },
    },
    "PROBE_01": {
        "name": "Đầu dò nhiệt lò",
        "criticality": "MEDIUM",
        "metrics": {
            "temperature": {"unit": "°C", "display": "Nhiệt độ lò"},
        },
    },
}

# Flat field→metric mapping (cho normalize_payload)
FIELD_MAPPING: Dict[str, str] = {}
for dev_code, dev_spec in FACTORY_DEVICES.items():
    for metric_key in dev_spec["metrics"]:
        # e.g. "MOTOR_01.current" → "MOTOR_01.current"  (device-scoped)
        FIELD_MAPPING[metric_key] = metric_key


class Settings(BaseModel):
    # MQTT Broker (BTC cấp ngày thi)
    MQTT_BROKER_HOST: str = os.getenv("MQTT_BROKER_HOST", "localhost")
    MQTT_BROKER_PORT: int = int(os.getenv("MQTT_BROKER_PORT", "1883"))
    MQTT_USERNAME: str = os.getenv("MQTT_USERNAME", "")
    MQTT_PASSWORD: str = os.getenv("MQTT_PASSWORD", "")
    MQTT_TOPIC: str = os.getenv("MQTT_TOPIC", "factory/#")

    # Dev/Mock Mode
    MOCK_MQTT: bool = os.getenv("MOCK_MQTT", "true").lower() in ("true", "1", "yes")
    SIMULATOR_INTERVAL_SEC: float = float(os.getenv("SIMULATOR_INTERVAL_SEC", "2.0"))
    SIMULATOR_SCENARIO: str = os.getenv("SIMULATOR_SCENARIO", "normal")  # normal | fault_motor | gas_leak | overload

    # Buffer & Windowing
    WINDOW_SIZE_RECORDS: int = int(os.getenv("WINDOW_SIZE_RECORDS", "100"))
    TUMBLING_WINDOW_SEC: int = int(os.getenv("TUMBLING_WINDOW_SEC", "10"))
    WATERMARK_DELAY_SEC: float = float(os.getenv("WATERMARK_DELAY_SEC", "5.0"))
    # Dữ liệu cũ hơn X giây → báo STALE (cho IoT Agent verify)
    DATA_FRESHNESS_SEC: float = float(os.getenv("DATA_FRESHNESS_SEC", "30.0"))

    # LLM Settings
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "gemini")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    AI_MODEL_NAME: str = os.getenv("AI_MODEL_NAME", "gemini-2.0-flash")
    LLM_TIMEOUT_SEC: float = float(os.getenv("LLM_TIMEOUT_SEC", "8.0"))

    # Domain
    DOMAIN_CONTEXT: str = "Smart Factory — Hệ thống điều hành & bảo trì nhà máy thông minh"

    # Agent Config
    AGENT_MAX_STEPS: int = int(os.getenv("AGENT_MAX_STEPS", "10"))

    # Tool/API Mock Config
    CMMS_SIMULATED_TIMEOUT_PROB: float = float(os.getenv("CMMS_SIMULATED_TIMEOUT_PROB", "0.0"))  # 0.0–1.0

    # Factory Devices Reference
    FACTORY_DEVICES: Dict = FACTORY_DEVICES
    FIELD_MAPPING: Dict[str, str] = FIELD_MAPPING


settings = Settings()
