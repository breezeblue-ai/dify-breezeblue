# BreezeBlue TTS Model Provider for Dify

The installable plugin lives in [breezeblue](breezeblue/README.md). See the [Chinese guide](breezeblue/readme/README_zh_Hans.md) and [privacy policy](breezeblue/PRIVACY.md).

## Local development

Use Python 3.12 and the Dify plugin CLI. Run these commands from the repository root.

```sh
uv venv --python 3.12
uv pip install -r breezeblue/requirements.txt pytest ruff
.venv/bin/ruff check breezeblue tests
.venv/bin/ruff format --check breezeblue tests
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q
dify plugin package ./breezeblue -o breezeblue-0.0.1.difypkg
```

The tests use an in-memory HTTP transport. They require no credentials. When testing with a real account, install the archive in an isolated Dify development workspace, save the Breeze API key in the provider form and choose the default TTS model. Test the app's voice selector and preview endpoint. Verify that FFmpeg emits no decoding errors when the text exceeds 1,000 characters. Confirm the last sentence is audible. Live tests consume synthesis credits.
