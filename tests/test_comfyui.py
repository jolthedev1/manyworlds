import base64
import json

import pytest

from studio.providers import comfyui as cf
from studio.providers.base import ProviderNotConfigured


class FakeServer:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/prompt":
            self.pid = body["prompt_id"]
            return json.dumps({"prompt_id": self.pid, "node_errors": {}}).encode()
        if path.startswith("/history/"):
            if self.fail:
                return json.dumps({self.pid: {"status": {"status_str": "error", "messages": ["oom"]}}}).encode()
            return json.dumps({self.pid: {"status": {"status_str": "success"},
                                          "outputs": {"11": {"images": [{"filename": "a.png", "type": "output"}]}}}}).encode()
        if path.startswith("/view?"):
            return b"PNGDATA"
        raise AssertionError(path)


def test_shipped_workflow_loads_and_patches_slots():
    m, g = cf.load_workflow("qwen2512-t2i")
    p = cf.patch(g, m, {"prompt": "a lighthouse", "seed": 7, "width": 1280, "height": 720,
                        "lora": "ink_v1.safetensors", "lora_strength": 0.8, "negative": None})
    assert p["6"]["inputs"]["text"] == "a lighthouse" and p["9"]["inputs"]["seed"] == 7
    assert p["4"]["inputs"]["lora_name"] == "ink_v1.safetensors" and g["6"]["inputs"]["text"] == ""  # original untouched
    assert m.custom_nodes == []


def test_provider_runs_direct_server_and_records_workflow_version(tmp_path):
    srv = FakeServer()
    prov = cf.ComfyImageProvider("qwen2512-t2i", transport=cf.DirectComfy("http://127.0.0.1:8188", http=srv, poll_s=0))
    res = prov.generate("harbour at dawn", tmp_path / "x.png", width=1664, height=928, seed=3)
    assert (tmp_path / "x.png").read_bytes() == b"PNGDATA"
    assert res.generation.model == "qwen2512-t2i@0.1.0" and "Apache-2.0" in res.generation.params["models"][0]
    sent = srv.calls[0][2]
    assert sent["prompt_id"] and sent["prompt"]["6"]["inputs"]["text"] == "harbour at dawn"


def test_failed_job_raises():
    t = cf.DirectComfy("http://x", http=FakeServer(fail=True), poll_s=0)
    with pytest.raises(RuntimeError, match="oom"):
        t.run({"1": {}}, "11")


def test_runpod_transport_decodes_base64():
    t = cf.RunPodComfy("ep", http=lambda body: {"status": "COMPLETED", "output": {"images": [
        {"type": "base64", "data": base64.b64encode(b"IMG").decode()}]}})
    assert t.run({"1": {}}, "11") == [b"IMG"]
    bad = cf.RunPodComfy("ep", http=lambda body: {"status": "FAILED", "error": "x"})
    with pytest.raises(RuntimeError):
        bad.run({}, "11")


def test_licence_gate_refuses_non_commercial_models(tmp_path):
    d = tmp_path / "w"
    d.mkdir()
    (d / "workflow_api.json").write_text(json.dumps({"1": {"inputs": {}}}))
    (d / "manifest.json").write_text(json.dumps({"name": "w", "version": "1", "inputs": {"prompt": "1.inputs.text"},
                                                 "output_node": "1", "models": [
            {"file": "qwen-image-2.1.safetensors", "licence": "research only", "commercial_ok": False}]}))
    with pytest.raises(ProviderNotConfigured, match="commercial"):
        cf.load_workflow("w", tmp_path)


def test_env_selection(monkeypatch):
    monkeypatch.delenv("COMFYUI_URL", raising=False)
    monkeypatch.delenv("RUNPOD_COMFY_ENDPOINT", raising=False)
    with pytest.raises(ProviderNotConfigured):
        cf.transport_from_env()
    monkeypatch.setenv("RUNPOD_COMFY_ENDPOINT", "abc")
    assert isinstance(cf.transport_from_env(), cf.RunPodComfy)
    from studio.providers import image_provider
    monkeypatch.setenv("STUDIO_IMAGE", "comfyui:qwen2512-t2i")
    assert image_provider().name == "comfyui:qwen2512-t2i@0.1.0"
