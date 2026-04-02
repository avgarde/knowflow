# FlowScope

FlowScope discovers reachable behavior in web and Android applications and
exports replayable, evidence-backed user flows.

## Runtime

Install dependencies in the project venv, then run FlowScope with a JSON target
config:

```bash
./scripts/setup.sh
. .venv/bin/activate
flowscope examples/targets/web_demo.json --workspace .
```

The runtime will:

- create runtime metadata under `runtime/`
- write screenshots and captured artifacts under `artifacts/`
- write the final export bundle under `exports/`

## Example Configs

Sample target configs are in [`examples/targets`](./examples/targets):

- [`examples/targets/web_demo.json`](./examples/targets/web_demo.json)
- [`examples/targets/android_demo.json`](./examples/targets/android_demo.json)

Run the web example:

```bash
./scripts/setup.sh
. .venv/bin/activate
flowscope examples/targets/web_demo.json --workspace .
```

Run the Android example:

```bash
WITH_ANDROID=1 WITH_WEB=0 ./scripts/setup.sh
. .venv/bin/activate
flowscope examples/targets/android_demo.json --workspace .
```

## Clone And Setup

On a different machine, clone the repo and bootstrap a fresh virtual
environment. The local venv and runtime outputs are intentionally ignored by
git and are not meant to be copied between machines.

```bash
git clone <your-remote-url>
cd knowflow
./scripts/setup.sh
source .venv/bin/activate
```

Useful variants:

```bash
WITH_ANDROID=1 WITH_WEB=0 ./scripts/setup.sh
WITH_ANDROID=0 WITH_WEB=1 ./scripts/setup.sh
WITH_ANDROID=1 WITH_WEB=1 ./scripts/setup.sh
```

Discover Android targets without manual `adb` grepping:

```bash
./bin/flowscope android list
./bin/flowscope android inspect com.google.android.youtube --device emulator-5554
./bin/flowscope android capture-current --device emulator-5554 --app-id youtube-current --output examples/targets/youtube_current.json
./bin/flowscope android init com.google.android.youtube --device emulator-5554 --app-id youtube-android --output examples/targets/youtube_android.json
```

## Auth Policy

Targets can now express whether login is required, optional, or should be
avoided. In `optional` mode, FlowScope prefers guest and skip paths before login
branches. In `avoid` mode, login and account-creation actions are suppressed by
policy unless you reconfigure the target.

Example:

```json
{
  "app_id": "youtube-android",
  "platform": "android",
  "app_package": "com.google.android.youtube",
  "app_activity": ".app.honeycomb.Shell$HomeActivity",
  "device_name": "emulator-5554",
  "os_version": "14",
  "auth": {
    "mode": "optional",
    "credential_source": "env",
    "credentials_ref": "YOUTUBE_ANDROID_ACCOUNT",
    "prefer_guest_path": true
  }
}
```

## Prerequisites

Web runs:

- install Playwright in the environment
- install browser binaries with Playwright

Android runs:

- start an Appium server with UIAutomator2 available
- provide a connected device or emulator
- update the Android sample config to match the real package, activity, device,
  and platform version

System dependencies that are not installed by `pip`:

- Python 3.11+
- for web: browser binaries installed by Playwright
- for Android: Node.js, Appium, Appium UIAutomator2 driver, Android Studio/SDK,
  emulator or device, and `adb`
- optional enrichment: Ollama or another Ollama-compatible model endpoint

## Notes

- The included sample configs are templates for local experimentation.
- The current runtime is synchronous and in-process.
- The bundled tests use fakes and smoke fixtures; they do not launch a real
  browser or Android device.

## Optional App-Model Enrichment

FlowScope can optionally enrich inferred screen labels and screen archetypes
through an Ollama-compatible `/api/chat` endpoint. This is useful when the
deterministic local heuristics are too shallow for unfamiliar apps.

Example target config block:

```json
{
  "app_id": "chrome-google-explore",
  "platform": "android",
  "app_package": "com.android.chrome",
  "app_activity": "com.google.android.apps.chrome.Main",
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
}
```

FlowScope stays fully local and deterministic if this block is omitted or
`enabled` is `false`.

### Ollama-Compatible Setup

1. Install Ollama on the host that will serve the model.
2. Start the server:

```bash
ollama serve
```

3. Pull a vision-capable model. A practical first option is:

```bash
ollama pull qwen2.5vl:7b
```

4. Sanity-check the endpoint:

```bash
curl http://127.0.0.1:11434/api/chat -d '{
  "model": "qwen2.5vl:7b",
  "messages": [{"role": "user", "content": "Describe this UI briefly."}],
  "stream": false
}'
```

5. Point `app_model_enrichment.base_url` at that endpoint. For a remote server,
   use the remote host, for example `http://10.0.0.8:11434/api`.

6. Run FlowScope normally:

```bash
./bin/flowscope examples/targets/android_demo.json --workspace . --run-prefix enriched
```

7. Inspect the inferred model:

```bash
./bin/flowscope model exports/<run>.json
```

### Operating Guidance

- Start with a smaller `max_screens` like `3` or `4`.
- Only enrich low-confidence screens at first.
- Keep the deterministic layer enabled as the baseline; the external model is
  an enrichment layer, not the primary source of truth.
- For a remote/self-hosted endpoint, FlowScope only assumes Ollama-compatible
  `/api/chat` behavior. The serving stack behind that URL can be local or
  remote as long as it supports the same request/response shape.
