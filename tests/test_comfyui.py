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


def test_wan22_i2v_workflow_is_core_nodes_and_apache_licensed():
    m, g = cf.load_workflow("wan22-ti2v")
    assert m.custom_nodes == [] and all(x.commercial_ok and x.licence == "Apache-2.0" for x in m.models)
    assert g[m.output_node]["class_type"] == "SaveVideo"
    assert {"image", "prompt", "frames", "seed"} <= set(m.inputs)


def test_frames_are_4n_plus_1():
    for s in (1, 2.5, 3, 5):
        n = cf.ComfyVideoProvider.frames_for(s)
        assert (n - 1) % 4 == 0 and abs(n / 24 - s) < 0.2


def test_video_provider_sends_start_image_and_writes_clip(tmp_path):
    from PIL import Image
    seen = {}

    def runpod(body):
        seen.update(body["input"])
        return {"status": "COMPLETED", "output": {"images": [
            {"filename": "wan22_00001.mp4", "type": "base64", "data": base64.b64encode(b"MP4DATA").decode()}]}}

    img = tmp_path / "still.png"
    Image.new("RGB", (2048, 1152), (10, 20, 30)).save(img)
    prov = cf.ComfyVideoProvider("wan22-ti2v", transport=cf.RunPodComfy("ep", http=runpod), usd_per_second=0.02)
    res = prov.image_to_video(img, "slow push-in", tmp_path / "clip.mp4", seconds=3, seed=9)
    assert (tmp_path / "clip.mp4").read_bytes() == b"MP4DATA"
    wf, sent = seen["workflow"], seen["images"][0]
    assert wf["7"]["inputs"]["image"] == sent["name"] and wf["8"]["inputs"]["length"] == 73
    assert wf["9"]["inputs"]["seed"] == 9 and wf["5"]["inputs"]["text"] == "slow push-in"
    with Image.open(__import__("io").BytesIO(base64.b64decode(sent["image"]))) as im:
        assert im.size == (1280, 704)
    assert res.generation.params["frames"] == 73 and abs(res.cost_usd - 0.02 * 73 / 24) < 1e-9


def test_registry_builds_comfy_video_provider(monkeypatch):
    from studio.providers import video_provider
    monkeypatch.setenv("STUDIO_VIDEO", "comfyui:wan22-ti2v")
    monkeypatch.setenv("RUNPOD_COMFY_ENDPOINT", "ep")
    assert isinstance(video_provider(), cf.ComfyVideoProvider)


def test_runpod_polls_until_a_slow_job_completes():
    states = iter([{"id": "j1", "status": "IN_PROGRESS"},
                   {"id": "j1", "status": "COMPLETED", "output": {"images": [
                       {"type": "base64", "data": base64.b64encode(b"VID").decode()}]}}])
    t = cf.RunPodComfy("ep", http=lambda body: {"id": "j1", "status": "IN_QUEUE"}, poll=lambda j: next(states), poll_s=0)
    assert t.run({}, "12") == [b"VID"]


def test_runpod_failure_after_polling_raises():
    t = cf.RunPodComfy("ep", http=lambda body: {"id": "j2", "status": "IN_QUEUE"},
                       poll=lambda j: {"id": "j2", "status": "FAILED", "error": "oom"}, poll_s=0)
    with pytest.raises(RuntimeError, match="oom"):
        t.run({}, "12")
