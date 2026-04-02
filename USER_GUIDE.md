# FlowScope User Guide

## Clone And Install

Clone the repository on the target machine, then bootstrap a fresh virtual
environment. Do not copy a venv between machines.

```bash
git clone <your-remote-url>
cd knowflow
./scripts/setup.sh
source .venv/bin/activate
```

The repository intentionally does not stage:

- `bin/`
- `include/`
- `lib/`
- `pyvenv.cfg`
- `.venv/`
- `venv/`
- runtime output directories such as `artifacts/`, `runtime/`, and `exports/`

## Install

From the repo root:

```bash
./scripts/setup.sh
```

Optional runtime dependencies:

```bash
WITH_ANDROID=1 WITH_WEB=0 ./scripts/setup.sh
WITH_ANDROID=0 WITH_WEB=1 ./scripts/setup.sh
WITH_ANDROID=1 WITH_WEB=1 ./scripts/setup.sh
```

The setup script creates a fresh `.venv`, installs FlowScope in editable mode,
and optionally installs Playwright and Appium Python dependencies.

## Run a Web Target

```bash
source .venv/bin/activate
flowscope examples/targets/web_demo.json --workspace . --run-prefix webdemo
```

## Run an Android Target

Start an emulator/device and Appium, then:

```bash
source .venv/bin/activate
flowscope examples/targets/android_demo.json --workspace . --run-prefix androiddemo
```

## Discover Android Targets

```bash
./bin/flowscope android list
./bin/flowscope android inspect <package> --device <serial>
./bin/flowscope android init <package> --device <serial> --app-id <id> --output examples/targets/app.json
./bin/flowscope android capture-current --device <serial> --app-id <id> --output examples/targets/current.json
```

## Reports

Coverage:

```bash
./bin/flowscope report exports/<run>.json
```

Flows:

```bash
./bin/flowscope flows exports/<run>.json
./bin/flowscope flows exports/<run>.json --format dot > flow.dot
```

App model:

```bash
./bin/flowscope model exports/<run>.json
```

## Auth and Inputs

Use `auth` to control login behavior:

- `required`
- `optional`
- `avoid`

Use `exploration_inputs` for overrides, and `input_mode` for automatic or
provided-only input generation.

## Optional External Enrichment

Add this to a target config:

```json
"app_model_enrichment": {
  "enabled": true,
  "provider": "ollama",
  "base_url": "http://127.0.0.1:11434/api",
  "model": "qwen2.5vl:7b",
  "timeout_seconds": 30.0,
  "keep_alive": "5m",
  "enrich_with_images": true,
  "max_screens": 4,
  "min_confidence_for_skip": 0.85
}
```

Serve the model:

```bash
ollama serve
ollama pull qwen2.5vl:7b
```

Then run FlowScope normally.

## Non-Python Dependencies

Depending on what you want to run, you may also need:

- Python 3.11+
- Playwright browser binaries for web targets
- Node.js
- Appium
- Appium UIAutomator2 driver
- Android SDK tools and emulator or a physical device
- Ollama for optional external enrichment
