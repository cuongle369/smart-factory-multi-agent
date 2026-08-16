"""
Test kết nối Live MQTT với Broker của BTC theo tài liệu PDF:
Host: mqtt-hackathon.lexatek.vn
Port: 443 (WebSocket Secure WSS)
Topic: hackathon/bridge/test/telemetry
Username: BRIDGE
"""
import sys
import os
import json
import time
import ssl
import logging

import paho.mqtt.client as mqtt

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("live_mqtt_test")

BROKER_HOST = "mqtt-hackathon.lexatek.vn"
BROKER_PORT = 443
USERNAME = "BRIDGE"
TOPIC = "hackathon/bridge/test/telemetry"


def test_connect_with_password(password: str, path: str = "/mqtt"):
    print("\n" + "="*70)
    print(f"🔌 THỬ KẾT NỐI MQTT WSS: {BROKER_HOST}:{BROKER_PORT}")
    print(f"   User: {USERNAME} | Path: {path} | Topic: {TOPIC}")
    print(f"   Password: {password[:10]}... (len={len(password)})")
    print("="*70)

    received_messages = []

    def on_connect(client, userdata, flags, rc, properties=None):
        if rc == 0:
            print(f"   ✅ [SUCCESS] ĐÃ KẾT NỐI THÀNH CÔNG VỚI BROKER BTC! (rc={rc})")
            client.subscribe(TOPIC, qos=1)
            print(f"   📡 [SUBSCRIBE] Đã subscribe topic: {TOPIC}")
        else:
            print(f"   ❌ [FAILED] Kết nối thất bại với mã lỗi rc={rc}")

    def on_message(client, userdata, msg):
        try:
            payload_str = msg.payload.decode("utf-8")
            print(f"\n📩 [NHẬN DATA LIVE TỪ BTC]:")
            print(f"   Topic: {msg.topic}")
            data = json.loads(payload_str)
            print(json.dumps(data, indent=2, ensure_ascii=False))
            received_messages.append(data)
        except Exception as e:
            print(f"   Error parsing msg: {e}")

    def on_disconnect(client, userdata, rc, properties=None):
        print(f"   ℹ️ Disconnected (rc={rc})")

    # Khởi tạo client WebSocket với TLS
    client = mqtt.Client(
        client_id=f"smart-factory-client-{int(time.time())}",
        transport="websockets",
        protocol=mqtt.MQTTv311
    )
    
    # Cấu hình SSL/TLS chuẩn CA Signed
    client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.ws_set_options(path=path)
    client.username_pw_set(USERNAME, password)

    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect

    try:
        client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
        client.loop_start()
        print("⏳ Đang lắng nghe tin nhắn từ BTC trong 10 giây...")
        time.sleep(10)
        client.loop_stop()
        client.disconnect()
        return len(received_messages) > 0, received_messages
    except Exception as e:
        print(f"   ❌ Lỗi kết nối ngoại lệ: {e}")
        return False, []


if __name__ == "__main__":
    pwd = sys.argv[1] if len(sys.argv) > 1 else ""
    if not pwd:
        print("⚠️ Vui lòng cung cấp password hoặc test key làm tham số.")
    else:
        # Thử path /mqtt và path /
        success, msgs = test_connect_with_password(pwd, path="/mqtt")
        if not success:
            print("\nThử lại với path '/'...")
            test_connect_with_password(pwd, path="/")
