# Smart Factory Multi-Agent Operations

**SEAL Hackathon Summer 2026, Track C: Smart Factory. Encouragement Prize (top 4 of 40 teams).**

A multi-agent LLM system that turns live MQTT telemetry from six factory devices into maintenance work orders and incident reports. Two time-series foundation models run on GPU for real-time anomaly detection and forecasting. When safety conflicts with a production deadline, a shift manager approves the action (human-in-the-loop).

## Architecture

```
Live MQTT stream (WSS/TLS, every 500 ms, 6 devices)
        │
        ▼
Stream buffer: sliding window (N = 100), watermark, freshness check (< 30 s)
        │
        ├── MOMENT-1-small (CUDA): masked reconstruction → anomaly score,
        │   adaptive IQR threshold, golden-baseline freeze during long incidents
        └── Chronos-T5 (CUDA): Monte-Carlo forecast (20 samples, 12 steps) → P10 / P50 / P90
        │
        ▼
5 agents
  1. Operations Supervisor   LLM: intent extraction, hands off to the other agents, writes the final audit summary
  2. IoT Observer            Python: reads the buffer and the anomaly / forecast stores (< 5 ms, no LLM call)
  3. Maintenance Planner     LLM: inspection checklist from sensor state and CMMS history
  4. Safety & Production     LLM: weighs safety against urgent orders, proposes options A / B / C
        │                    └── needs approval? → approval queue (shift manager)
  5. Action & Audit          Python: CMMS / incident tool calls with idempotency keys and read-back verification
        │
        ▼
Streamlit control room (4 zones): device grid, forecast fan chart and waveform reconstruction,
agent hand-off trace, pending approvals, work orders and incident reports
```

## Highlights

- **Foundation models on live data.** `AutonLab/MOMENT-1-small` reconstructs masked windows; the reconstruction error drives the anomaly score. The golden baseline freezes during a long incident, so the threshold does not drift and treat the fault as the new normal. `amazon/chronos-t5-tiny` produces probabilistic forecasts with monotone P10 ≤ P50 ≤ P90 bands and a LOW / MEDIUM / HIGH uncertainty level.
- **Reliable tool calls.** Every CMMS or incident write carries an idempotency key. A retry after a gateway timeout reuses the existing work order instead of creating a duplicate. Each write is then read back to verify it.
- **Human-in-the-loop.** Safety-versus-production trade-offs go to an approval queue rather than being executed automatically.
- **LLM provider switch.** OpenAI (`gpt-4o-mini`) or Gemini, chosen in `.env`. Agent I/O is validated with Pydantic schemas.
- **Tests.** 8 automated suites (5 unit, 3 end-to-end scenarios) run with one command.

## Scenarios

1. **MOTOR_01 vibration rises.** MOMENT flags an anomaly; the Maintenance Planner writes a bearing inspection checklist; the Action agent creates a verified work order.
2. **GAS_01 rises during an urgent export order.** The Safety agent detects the conflict and proposes options A / B / C; the shift manager approves one; an incident report is filed.
3. **LINE_01 data goes stale (> 30 s) and the CMMS gateway times out.** The system handles the stale data safely and recovers the work order through the idempotency cache, with no duplicate.

The dashboard can also inject faults (overload, undervoltage, vibration spike, fan overheat) and switch the MQTT topic at runtime.

## Run

Requires Python 3.10+. An NVIDIA GPU with CUDA 12.x is recommended; the models fall back to CPU.

```bash
pip install -r requirements.txt
cp .env.example .env        # fill in MQTT credentials and an LLM API key
                            # set MOCK_MQTT=true to use the built-in simulator instead of a live broker
python tests/run_all_tests.py
streamlit run src/dashboard/app.py --server.port 8503
```

## Layout

```
src/
├── common/config.py           settings (pydantic-settings), device specifications
├── ingestion/                 MQTT WebSocket client, telemetry simulator, scenario overrides
├── processing/                sliding-window buffer, watermark, telemetry historian (SQLite)
├── ai/                        MOMENT and Chronos engines, LLM client (OpenAI / Gemini)
├── agents/                    the 5 agents and their Pydantic schemas
├── tools/                     CMMS work-order API, incident API, approval queue
└── dashboard/app.py           Streamlit control room
tests/                         unit and end-to-end tests, run_all_tests.py
```

## Tech stack

Python, PyTorch, MOMENT, Chronos, OpenAI / Gemini APIs, Pydantic, paho-mqtt, Streamlit, Plotly, SQLite.
