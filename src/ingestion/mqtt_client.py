"""
MQTT Ingestion Service cho Smart Factory.
- MOCK mode: dùng FactorySimulator phát 6 thiết bị mỗi 2s
- LIVE mode: kết nối MQTT Broker BTC, subscribe topic factory/#
"""
import json
import logging
import queue
import threading
import time
from typing import Dict, Any, Optional

import paho.mqtt.client as mqtt

from src.common.config import settings, FACTORY_DEVICES
from src.ingestion.factory_simulator import FactorySimulator, DEVICES

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (MQTT-Factory) %(message)s")
logger = logging.getLogger("mqtt_factory")


class FactoryMQTTIngestionService:
    """
    Nhận dữ liệu MQTT từ 6 thiết bị công nghiệp, chuẩn hóa schema
    và đưa vào raw_queue để StreamBuffer xử lý tiếp.
    """

    def __init__(self, raw_queue: Optional[queue.Queue] = None):
        self.raw_queue = raw_queue or queue.Queue()
        self.is_running = False
        self.simulator = FactorySimulator(scenario=settings.SIMULATOR_SCENARIO)
        self.mqtt_client: Optional[mqtt.Client] = None
        self._worker_thread: Optional[threading.Thread] = None

        # Stats
        self.stats: Dict[str, int] = {dev: 0 for dev in DEVICES}
        self.total_messages = 0

    # =========================================================================
    # NORMALIZE — ánh xạ schema BTC → schema nội bộ
    # =========================================================================
    def normalize_payload(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        """
        Chuyển đổi raw MQTT payload (từ BTC hoặc simulator) sang record chuẩn.
        Hỗ trợ cả dạng flat {'current': 14.5, ...} và nested {'metrics': {...}}
        """
        device_id = raw.get("device_id", raw.get("device_code", "UNKNOWN"))

        # Lấy metrics — BTC có thể dùng flat hoặc nested
        if "metrics" in raw and isinstance(raw["metrics"], dict):
            metrics = dict(raw["metrics"])
        else:
            # Flat format: lọc ra các key không phải metadata
            meta_keys = {"timestamp", "event_time", "device_id", "device_code",
                         "device_name", "station_id", "criticality", "protocol", "status"}
            metrics = {k: v for k, v in raw.items() if k not in meta_keys and isinstance(v, (int, float))}

        return {
            "device_id":   device_id,
            "device_name": raw.get("device_name", FACTORY_DEVICES.get(device_id, {}).get("name", device_id)),
            "criticality": raw.get("criticality", FACTORY_DEVICES.get(device_id, {}).get("criticality", "MEDIUM")),
            "event_time":  float(raw.get("event_time", time.time())),
            "ingest_time": time.time(),
            "protocol":    raw.get("protocol", "MQTT"),
            "metrics":     metrics,
            "raw_payload": raw,
        }

    # =========================================================================
    # REAL MQTT HANDLERS
    # =========================================================================
    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            logger.info(f"✅ Connected to MQTT Broker ({settings.MQTT_BROKER_HOST}:{settings.MQTT_BROKER_PORT})")
            client.subscribe(settings.MQTT_TOPIC)
            logger.info(f"📡 Subscribed to topic: {settings.MQTT_TOPIC}")
        else:
            logger.error(f"❌ MQTT connection failed: rc={rc}")

    def _on_message(self, client, userdata, msg):
        try:
            payload_str = msg.payload.decode("utf-8")
            raw = json.loads(payload_str)

            # 1. HỖ TRỢ SCHEMA CHÍNH THỨC CỦA BTC (Mảng "devices": [...])
            if "devices" in raw and isinstance(raw["devices"], list):
                for dev_entry in raw["devices"]:
                    dev_code = dev_entry.get("deviceCode", dev_entry.get("device_id", "UNKNOWN"))
                    metrics = dict(dev_entry.get("metrics", {}))

                    # A. Áp dụng Scenario overrides (fault_motor, gas_leak, overload, line_undervoltage)
                    sc = self.simulator.scenario
                    if sc == "fault_motor":
                        if dev_code == "MOTOR_01":
                            metrics["vibration"] = round(float(metrics.get("vibration", 4.0)) * 2.2 + 4.5, 2)  # Vọt lên ~12.5 mm/s
                            metrics["current"] = round(float(metrics.get("current", 20.0)) * 1.5 + 5.0, 2)      # Vọt lên ~35 A
                            metrics["temperature"] = round(float(metrics.get("temperature", 60.0)) + 20.0, 2)   # Vọt lên ~80°C
                        elif dev_code == "PRESS_01":
                            metrics["pressure"] = 2.8
                        elif dev_code == "CONVEYOR_01":
                            metrics["load"] = 350.0
                    elif sc == "gas_leak":
                        if dev_code == "GAS_01":
                            metrics["gas"] = round(float(metrics.get("gas", 200.0)) * 2.0 + 120.0, 2)         # Vọt lên ~480 ppm
                    elif sc == "overload":
                        if dev_code == "LINE_01":
                            metrics["current"] = round(float(metrics.get("current", 40.0)) * 1.8 + 20.0, 2)
                        elif dev_code == "MOTOR_01":
                            metrics["current"] = 32.5
                            metrics["temperature"] = 82.0
                    elif sc == "line_undervoltage":
                        if dev_code == "LINE_01":
                            metrics["voltage"] = 330.0
                    elif sc == "vibration_spike":
                        if dev_code == "MOTOR_01":
                            metrics["vibration"] = 9.85
                            metrics["temperature"] = 85.0
                    elif sc == "fan_overheat":
                        if dev_code == "FAN_01":
                            metrics["temperature"] = 88.0
                            metrics["rpm"] = 850.0

                    # B. Áp dụng Manual Fault Injection (nếu người dùng bấm nút inject)
                    inj = self.simulator.injected
                    if inj and inj.get("device_code") == dev_code:
                        if self.total_messages <= inj.get("expires_step", float("inf")):
                            metrics[inj["metric"]] = inj["value"]
                        elif self.total_messages > inj.get("expires_step", 0):
                            self.simulator.injected = {}

                    record = {
                        "device_id":   dev_code,
                        "device_name": FACTORY_DEVICES.get(dev_code, {}).get("name", dev_code),
                        "criticality": FACTORY_DEVICES.get(dev_code, {}).get("criticality", "MEDIUM"),
                        "event_time":  time.time(),
                        "ingest_time": time.time(),
                        "protocol":    "MQTT_LIVE",
                        "metrics":     metrics,
                        "raw_payload": dev_entry,
                    }
                    self.raw_queue.put(record)
                    self.stats[dev_code] = self.stats.get(dev_code, 0) + 1
                    self.total_messages += 1
                    try:
                        from src.processing.historian import historian_service
                        historian_service.log_device_metrics(dev_code, metrics, timestamp=record["event_time"])
                    except Exception:
                        pass
            else:
                # 2. Dạng đơn chiếc hoặc flat
                record = self.normalize_payload(raw)
                dev_code = record["device_id"]
                inj = self.simulator.injected
                if inj and inj.get("device_code") == dev_code:
                    record["metrics"][inj["metric"]] = inj["value"]

                self.raw_queue.put(record)
                self.stats[dev_code] = self.stats.get(dev_code, 0) + 1
                self.total_messages += 1
                try:
                    from src.processing.historian import historian_service
                    historian_service.log_device_metrics(dev_code, record["metrics"], timestamp=record["event_time"])
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"Failed to parse MQTT message: {e}")

    def _on_disconnect(self, client, userdata, rc, properties=None):
        if rc != 0:
            logger.warning(f"⚠️  MQTT disconnected (rc={rc}), will auto-reconnect...")

    # =========================================================================
    # MOCK SIMULATOR LOOP
    # =========================================================================
    def _run_simulator_loop(self):
        logger.info(f"🚀 MOCK mode — FactorySimulator (scenario={self.simulator.scenario}), interval={settings.SIMULATOR_INTERVAL_SEC}s")
        while self.is_running:
            readings = self.simulator.generate_all()
            for raw in readings:
                record = self.normalize_payload(raw)
                self.raw_queue.put(record)
                dev = record["device_id"]
                self.stats[dev] = self.stats.get(dev, 0) + 1
                self.total_messages += 1
                try:
                    from src.processing.historian import historian_service
                    historian_service.log_device_metrics(dev, record["metrics"], timestamp=record["event_time"])
                except Exception:
                    pass
            time.sleep(settings.SIMULATOR_INTERVAL_SEC)

    # =========================================================================
    # REAL MQTT LOOP (Hỗ trợ cả TCP thường và WebSocket WSS TLS 443)
    # =========================================================================
    def _run_mqtt_loop(self):
        import ssl
        is_wss = (settings.MQTT_BROKER_PORT == 443) or ("lexatek.vn" in settings.MQTT_BROKER_HOST)
        transport = "websockets" if is_wss else "tcp"

        logger.info(f"Connecting to live MQTT Broker {settings.MQTT_BROKER_HOST}:{settings.MQTT_BROKER_PORT} (Transport: {transport})...")
        self.mqtt_client = mqtt.Client(
            client_id=f"smartfactory-agent-{int(time.time())}",
            transport=transport,
            protocol=mqtt.MQTTv311,
        )
        
        if is_wss or settings.MQTT_BROKER_PORT in [443, 8883]:
            self.mqtt_client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
            if is_wss:
                self.mqtt_client.ws_set_options(path="/mqtt")

        if settings.MQTT_USERNAME:
            self.mqtt_client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

        self.mqtt_client.on_connect    = self._on_connect
        self.mqtt_client.on_message    = self._on_message
        self.mqtt_client.on_disconnect = self._on_disconnect

        while self.is_running:
            try:
                self.mqtt_client.connect(settings.MQTT_BROKER_HOST, settings.MQTT_BROKER_PORT, keepalive=60)
                self.mqtt_client.loop_forever()
            except Exception as e:
                logger.warning(f"MQTT error: {e} — retry in 3s...")
                time.sleep(3)

    # =========================================================================
    # SERVICE LIFECYCLE
    # =========================================================================
    def start(self):
        self.is_running = True
        target = self._run_simulator_loop if settings.MOCK_MQTT else self._run_mqtt_loop
        self._worker_thread = threading.Thread(target=target, daemon=True, name="mqtt-ingestion")
        self._worker_thread.start()
        logger.info(f"✅ Ingestion service started ({'MOCK' if settings.MOCK_MQTT else 'LIVE MQTT'})")

    def stop(self):
        self.is_running = False
        if self.mqtt_client:
            self.mqtt_client.disconnect()
        logger.info("🛑 Ingestion service stopped.")

    # =========================================================================
    # DEMO CONTROLS
    # =========================================================================
    def set_scenario(self, scenario: str):
        self.simulator.set_scenario(scenario)

    def change_topic(self, new_topic: str):
        """Thay đổi topic MQTT thời gian thực (Judge Topic của BTC)."""
        if not new_topic or not new_topic.strip():
            return
        old_topic = settings.MQTT_TOPIC
        clean_top = new_topic.strip()
        settings.MQTT_TOPIC = clean_top
        logger.info(f"🔄 Setting MQTT Topic to: {clean_top}")
        if self.mqtt_client:
            try:
                self.mqtt_client.unsubscribe(old_topic)
                self.mqtt_client.subscribe(clean_top, qos=0)
                logger.info(f"✅ Successfully subscribed to new Judge Topic: {clean_top}")
            except Exception as e:
                logger.error(f"Failed to dynamic resubscribe: {e}")

    def inject_fault(self, device_code: str, metric: str, value: float, duration_steps: int = 15):
        self.simulator.inject_fault(device_code, metric, value, duration_steps)

    def get_stats(self) -> Dict[str, Any]:
        return {
            "total_messages": self.total_messages,
            "per_device": dict(self.stats),
            "mode": "MOCK" if settings.MOCK_MQTT else "LIVE",
        }
