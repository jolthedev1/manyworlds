# Self-hosted media generation: ComfyUI as an execution backend, and LoRA training on RunPod

Researched: 2026-12-13. Companion to `GENERATION_MODELS.md` (fal endpoints and prices) and `LORA_TRAINING.md` (licences, fal trainers). This report covers the self-hosted path: ComfyUI as a media execution backend behind Manyworlds, and LoRA training on rented GPUs.

> **How this was verified (read first).**
> - **Reachable:** GitHub and raw.githubusercontent.com. Primary sources were read directly from these repos: ComfyUI `master` (`server.py`, `comfy/cli_args.py`, `nodes.py`, `execution.py`, README; latest tag **v0.48.2**), **Comfy-Org/docs**, which is the source of docs.comfy.org (commit of 2026-12-12), ComfyUI-Manager, comfy-cli, `runpod-workers/worker-comfyui` (latest tag **5.11.0**), **runpod/docs**, which is the source of docs.runpod.io (commit of 2026-12-11), ostris/ai-toolkit (commit of 2026-12-11), musubi-tuner, sd-scripts, SimpleTuner, DiffSynth-Studio, OneTrainer, and the model repos' LICENSE/README files (Qwen-Image, Qwen-Image-2.1, LTX-2, HunyuanVideo-1.5, SAM 3, Depth Anything 2/3, BiRefNet, Depth Pro).
> - **Blocked in this session (DNS/proxy):** `ostris.com`, `www.runpod.io` (so the live GPU price grid could not be read), `docs.comfy.org` (its GitHub source was used instead), `huggingface.co`, `censys.com`. Facts from those hosts come from search extracts only.
> - **Tags:** **[primary]** = vendor/licensor repo or docs source. **[secondary]** = search extract, blog, aggregator. **[memory]** = background knowledge, not re-verified. **[est]** = my calculation from the cited inputs. **[conflict]** = sources disagree.
> - This is not legal advice. Have counsel read the actual licence text before the studio depends on any weights.

---

## 0. TL;DR

1. **Yes, use ComfyUI as a modular execution backend, but treat it as a "graph runtime", not a product surface.** It adds things that are expensive to rebuild yourself: day-0 native support for nearly every open model (Qwen-Image-2512/Edit-2511, FLUX.2/Klein, Z-Image, Wan 2.2, LTX-2.x, HunyuanVideo 1.5), plus native SAM 3.1, BiRefNet, Depth Anything 3, SeedVR2 upscaling, ControlNets/model patches, LoRA stacking, memory offloading and a queue/HTTP/WebSocket API [primary]. Manyworlds keeps orchestration, prompts, QC and the asset registry. ComfyUI only executes versioned API-format graphs.
2. **Self-hosting barely saves money at the studio's current volume.** Per image, self-hosted Qwen-Image-2512 costs **~$0.008-0.016 at full steps** and **~$0.003-0.005 with a 4-8-step Lightning LoRA** on RunPod serverless, against fal's **$0.02/MP**. Per 5 s 720p Wan 2.2 clip it costs **~$0.07-0.10 at 4 steps** against fal's **$0.10 turbo / $0.50 LoRA** [est]. A network volume costs **$7/month per 100 GB**, and cold starts add $0.03-0.20 per burst. Under about 1,000 images a month, self-hosting is cost-neutral or worse. The real reasons to self-host are **portable LoRAs, ControlNet/compositing graphs, Lightning-speed drafts, and no per-endpoint lock-in**.
3. **Licence traps found this pass:**
   - **Qwen-Image-2.1 (Sep 2026) is under the Qwen *Research* licence and is non-commercial** [primary LICENSE]. Stay on **Qwen-Image-2512 / Edit-2511 (Apache-2.0)**.
   - **LTX-2.x needs a paid licence at ≥$10M revenue** [primary]. SimpleTuner's table calls it Apache [conflict].
   - **HunyuanVideo 1.5 excludes the EU, UK and South Korea** [primary].
   - **Wan 2.5/2.6 never shipped open weights** [secondary].
   - Depth Anything V2/3: only the Small/Base sizes are Apache; Large/Giant are CC-BY-NC [primary].
4. **Security is the main operational risk.** ComfyUI has **no authentication**. In 2026, over 1,000 internet-exposed instances were hijacked via ComfyUI-Manager (CVE-2025-67303, fixed in Manager 3.38) [secondary]. Run it **only on a private network behind the gateway**, with `--disable-all-custom-nodes --whitelist-custom-nodes …`, no Manager in production, safetensors only, and egress blocked.
5. **LoRA training: use ostris ai-toolkit on a RunPod Pod (not serverless).** A Qwen-Image-2512 style LoRA (20 images, 1024 px, about 1,250 steps) costs **~$2-3 of GPU time on a 48 GB L40S, or ~$3-4 on an H100**, including model download and caching [est]. Z-Image Base and FLUX.2 Klein 4B LoRAs cost **~$0.5-1** [est]. A full **$3-5 first experiment** (Qwen-2512 LoRA, Z-Image comparator, and a ComfyUI eval against Qwen-Edit-2511 multi-reference) is designed in §C.4.

---

## A. ComfyUI as a backend

### A.1 Programmatic execution API [primary: `server.py`, `execution.py`, `script_examples/websockets_api_example.py`, v0.48.x]

| Route | Purpose / notes |
|---|---|
| `POST /prompt` | Body `{"prompt": <API-format graph>, "client_id": "...", "prompt_id": "<uuid>"?, "extra_data": {...}, "front": bool, "partial_execution_targets": [...]}`. The graph is **validated before it is queued**. On success it returns `{prompt_id, number, node_errors}`. On failure it returns **HTTP 400** with `{"error": {type, message, details, extra_info}, "node_errors": {node_id: {...}}}`. **A client-supplied `prompt_id` (canonical lowercase UUID) is accepted**, so the gateway can use its own job id for idempotency and correlation. |
| `GET /ws?clientId=…` | WebSocket events: `status` (queue size), `execution_start`, `executing` (`node=null` means the prompt finished), `progress` (step/max), `executed` (per output node), `execution_cached`, `execution_success`, `execution_error` (node_id, node_type, exception_message, traceback), `execution_interrupted`. Binary frames carry latent previews. |
| `GET /history/{prompt_id}`, `GET /history` | `outputs[node_id].images[] = {filename, subfolder, type}` (also gifs/videos/audio depending on the node), plus `status {status_str, completed, messages}`. `POST /history {clear|delete}` cleans up. |
| `GET /view?filename=&subfolder=&type=output` | Fetches the output bytes. `/view_metadata/{folder}` returns safetensors metadata. |
| `POST /upload/image`, `POST /upload/mask` | Multipart (`image`, `subfolder`, `type`, `overwrite`). The default max upload size is **100 MB** (`--max-upload-size`). |
| `GET /object_info`, `/object_info/{class}` | Node schemas (inputs, types, enum values such as the list of available LoRA filenames). Use it at deploy time to validate a workflow against a worker. |
| `GET /queue`, `POST /queue {clear, delete:[ids]}` | Inspect or cancel pending jobs. |
| `POST /interrupt {prompt_id?}` | **Targeted interrupt** of a running prompt. With no id it interrupts globally. |
| `POST /free {unload_models, free_memory}` | Unloads models and frees VRAM/RAM between workflow families. |
| `GET /api/jobs?status=&sort_by=&limit=`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel` | **Newer jobs API** with statuses pending/in_progress/completed/failed and pagination. It is better than parsing `/history` for a gateway. |
| `GET /system_stats`, `/models/{folder}`, `/features` | Health checks, VRAM, and model inventory. |

**API format vs UI format.**
- The **API format** is a flat dict `{node_id: {"class_type", "inputs", "_meta": {"title"}}}`. Links are written as `["<src_node_id>", <output_index>]`.
- The **UI format** carries layout, `links`, `widgets_values`, groups and subgraph definitions. **Only the API format can be POSTed.** Export it with *Workflow → Export (API)* [primary worker-comfyui README].
- `comfy run` in comfy-cli auto-converts UI format [primary comfy-cli README].
- **Subgraphs**, the reusable, collapsible node groups that the official templates now use (for example, the Qwen-Image-2512 template ships "50-step" and "4-step" subgraphs), **are flattened on API export**. Node ids inside them become composite. Re-export after any edit.

**Parameterising.** Address inputs by **node id** (stable as long as nobody edits the graph) or, more robustly, by a **convention on `_meta.title`** (for example `MW:prompt`, `MW:seed`, `MW:lora_1`). Keep a manifest that maps each public parameter to `(node_id, input_name, type, default, range)`. The gateway then:
1. deep-copies the JSON;
2. sets the parameters;
3. validates them against cached `/object_info`, for example checking that the LoRA filename exists;
4. POSTs with its own `prompt_id`;
5. waits on the WebSocket (or polls `/api/jobs/{id}`);
6. pulls outputs via `/view` and uploads them to object storage.

**Error handling checklist.**
- Treat a 400 from `/prompt` as permanent and send it to the QC/author.
- Treat `execution_error` with an OOM in `exception_message` as retryable on a bigger GPU or with `/free` first.
- Use timeouts plus `/interrupt {prompt_id}`.
- Watch for WebSocket drops. worker-comfyui retries 5×, 3 s apart, by default [primary].
- Run an output-node sanity check: if an expected `SaveImage`/video node id is missing from history, fail the job.
- Caching side effect: if nothing changed, cached nodes do not re-run and **may not re-save files**. Vary the seed, or use `--force-output-rerun` [primary cli_args].

**Clients.**
- There is no official Python SDK for the local server beyond the example scripts [primary].
- **comfy-cli** (`pip install comfy-cli`) installs, launches, manages nodes (registry install with `--version`, snapshots, bisect), downloads models, and runs workflows (`comfy run --workflow x.json [--wait]`, `comfy jobs wait`, `comfy download`) locally or on Comfy Cloud [primary].
- Comfy-Org also sells a **Developer Platform** ("deploy a workflow as an API endpoint that scales"), **Comfy Cloud**, **Comfy MCP** and **Comfy Enterprise** [primary README]. These are managed alternatives to RunPod.

**Newer platform features relevant to a backend** [primary cli_args/README]:
- **Partner (API) nodes:** paid closed models via api.comfy.org. Disable them with `--disable-partner-nodes`, or use `--offline`, which also sets a restrictive CSP.
- **Comfy Registry** (registry.comfy.org): versioned custom-node packages.
- **ComfyUI-Manager** is now an optional built-in, enabled only with `--enable-manager`. `--disable-manager-ui` keeps background security checks while hiding the endpoints.
- `--disable-all-custom-nodes` plus `--whitelist-custom-nodes <folders>`, and `--disabled-nodes-config <yaml>`.
- An **assets system**: `--enable-assets`, `--enable-asset-hashing` (blake3).
- `--max-concurrent-workflows N` (default 1).
- `--multi-user` gives per-user storage. It is **not** authentication.

### A.2 Headless/server flags and memory management [primary `comfy/cli_args.py`]

| Area | Flags | Recommendation for a worker |
|---|---|---|
| Network | `--listen [IP]` (default 127.0.0.1; bare flag = all interfaces), `--port 8188`, `--tls-keyfile/--tls-certfile`, `--enable-cors-header` | Bind to localhost or a private interface. Put the gateway or worker handler in front. **Never expose 8188 publicly** (§A.6). |
| Paths | `--base-directory`, `--models-directory`, `--extra-model-paths-config`, `--output-directory`, `--input-directory`, `--user-directory`, `--temp-directory` | Use a read-only image plus network-volume models plus ephemeral output that is uploaded and then deleted. |
| VRAM mode | `--gpu-only`, `--highvram` (keep models on GPU), `--lowvram`, `--novram`, `--cpu`, `--reserve-vram GB`, `--vram-headroom GB`, `--disable-smart-memory` (offload aggressively to RAM) | The default is now **Dynamic VRAM** (`--disable-dynamic-vram` to opt out) with **async weight offloading** and `--fast-disk` streaming. For a 48-80 GB card serving one model family, use `--highvram`. For mixed pipelines (Qwen → BiRefNet → Wan) keep the default and call `POST /free` between families. |
| Caching | `--cache-ram [GB…]` (**new default**: RAM-pressure caching), `--cache-classic`, `--cache-lru N`, `--cache-none`, `--high-ram` | Use the default. Use `--cache-lru 10-50` if the same graph is run with small parameter changes. |
| Precision | `--fp8_e4m3fn-unet`, `--fp8_e4m3fn-text-enc`, `--bf16-vae`, `--fast …`, `--use-sage-attention`, `--use-flash-attention` | Prefer the fp8 checkpoints Comfy-Org repackages. Use Sage/Flash attention only if the wheel is baked into the image. |
| Hygiene | `--disable-metadata` (no workflow embedded in PNGs), `--deterministic`, `--dont-print-server`, `--log-stdout`, `--verbose` | Use `--disable-metadata` for published assets, because embedded workflows leak prompts and LoRA names. Keep the workflow in the job record instead. |
| Extensions | `--disable-all-custom-nodes`, `--whitelist-custom-nodes`, `--disable-partner-nodes`, `--offline`, `--enable-manager` | Production: `--disable-all-custom-nodes --whitelist-custom-nodes <vetted> --offline`, no manager. |

### A.3 Versioned, reusable workflow definitions (best practice)

Recommended layout, using the studio's own conventions:

```
media-workflows/
  qwen2512_t2i_lora/            # one folder per workflow family
    1.3.0/
      workflow.api.json         # what the gateway POSTs
      workflow.ui.json          # for humans editing in ComfyUI
      manifest.yaml             # params->(node_id,input), defaults, output node ids,
                                # comfyui tag (e.g. v0.48.2), runtime image digest,
                                # custom nodes [{registry_id, version | git sha}],
                                # models [{folder, filename, sha256, source_url, licence}]
      golden/                   # fixed-seed reference outputs + tolerance (pHash/SSIM/CLIP)
  runtimes/
    comfy-0.48.2-core-gguf/     # Dockerfile FROM runpod/worker-comfyui:5.11.0-base, pinned nodes
      snapshot.json             # `comfy node save-snapshot` / Manager snapshot
```

- **Pin ComfyUI by tag**, not `master`. `comfy update comfy --version 0.48.2` checks out a tag [primary comfy-cli].
- **Pin custom nodes** with `comfy node registry-install <id> --version X` or a git SHA, and record the set with `comfy node save-snapshot`. Manager snapshots live in `<user>/default/ComfyUI-Manager/snapshots` [primary]. "Restore Snapshot" is a *high-risk* feature under Manager's security policy, so do restores at **image build time, not at runtime**.
- `comfy node deps-in-workflow --workflow x.json --output deps.json` extracts a workflow's node dependencies [primary]. Run it in CI to check that the runtime image provides them.
- `comfy install --fast-deps` compiles **one lockfile** for core plus nodes with `uv` [primary]. Commit that lockfile with the runtime.
- **Hash every model file** (sha256) in the manifest. Verify on volume sync, and fail closed on a mismatch. Record the licence per file.
- **Golden tests.** Bitwise determinism across GPU types is not guaranteed (`--deterministic` helps on one host only) [primary flag text]. Compare with perceptual tolerance, and re-baseline when the runtime changes.
- **One runtime image serves many workflows.** Bump the workflow semver when the graph changes, and bump the runtime version when ComfyUI, nodes or torch change. Gateway jobs record `{workflow@version, runtime@digest, model hashes, seed}` for full reproducibility.

### A.4 Models and LoRA management

- **Layout** [primary `extra_model_paths.yaml.example`]: `models/{diffusion_models|unet, text_encoders|clip, vae, loras, controlnet, model_patches, clip_vision, style_models, upscale_models, latent_upscale_models, background_removal, frame_interpolation, geometry_estimation, detection, audio_encoders, checkpoints,…}`. `extra_model_paths.yaml` maps additional roots. Multiple directories per type and `is_default` are supported.
- **RunPod mount points** [primary worker-comfyui docs]: network volume at `/runpod-volume` (serverless) and `/workspace` (pods). The worker expects `/runpod-volume/models/<type>/…`. `NETWORK_VOLUME_DEBUG=true` prints what it sees. The volume is also reachable through an **S3-compatible API** (`s3://<volume_id>/…`) for uploading LoRAs straight from the trainer or gateway [primary runpod/docs].
- **LoRA loaders** [primary `nodes.py`]:
  - `LoraLoaderModelOnly` (UI name "Load LoRA") patches only the diffusion model. It is the right loader for Qwen/FLUX.2/Z-Image/Wan, whose LoRAs usually do not touch the text encoder.
  - `LoraLoader` ("Load LoRA (Model and CLIP)") also patches the text encoder.
  - **Stacking:** chain N loaders, each with its own `strength_model`. Expose `lora_k_name` and `lora_k_strength` as manifest parameters. Wan 2.2 A14B needs the LoRA applied to **both** the high-noise and the low-noise model chains.
- **New LoRAs:** upload to `models/loras/<property>/<name>@<hash8>.safetensors` on the volume. The file is visible on the next `/object_info` call, with no restart needed. Never overwrite a filename, because content-addressed names keep old jobs reproducible.

### A.5 Capabilities, with node/model and licence

Unless marked, support is **native in core ComfyUI** (README model list and the Comfy-Org/docs tutorials) [primary].

| Capability | Model / node | Weights licence (commercial?) | VRAM / speed notes |
|---|---|---|---|
| T2I, general and illustration | **Qwen-Image-2512** (20B MMDiT; Comfy-Org fp8 20.4 GB, bf16 40.9 GB; TE Qwen2.5-VL-7B fp8; 4-step and 8-step **Lightning** LoRAs from lightx2v) | **Apache-2.0** ✅ [primary README] | Original Qwen-Image fp8 on RTX 4090D 24 GB (Comfy docs): **86% VRAM, ≈71 s per image (2nd run), ≈34 s with the 8-step Lightning LoRA** [primary]. GGUF via `ComfyUI-GGUF` (city96) for ≤16 GB cards [memory]. Native aspect sizes: 1328², 1664×928, etc. |
| T2I + edit (newer) | **Qwen-Image-2.1 / 2.1-Turbo** (7B, 2K, RGBA, up to 16 reference slots) | **Qwen RESEARCH licence: non-commercial** ❌ [primary LICENSE, 2026-09-20] | Day-0 Comfy support. **Do not use for production.** |
| Instruction edit / multi-reference | **Qwen-Image-Edit-2511** (multi-image consistency, built-in popular LoRAs; 4-step Lightning LoRA) | Apache-2.0 ✅ [primary] | Same size class as Qwen-Image (bf16 ~41 GB). Use fp8 on ≤48 GB [memory]. This is the **main "IP-Adapter equivalent"** for modern models. |
| T2I, fast and small | **FLUX.2 [klein] 4B** base and distilled (T2I and multi-reference edit) | **Apache-2.0** ✅ (see LORA_TRAINING.md) | Distilled **~1.2 s on a 5090, 8.4 GB**. Base **~17 s, 9.2 GB** [primary Comfy docs]. |
| T2I, fast, 9B / FLUX.3 Klein | Klein 9B; **FLUX.3 [klein]** (native) | Klein 9B: FLUX non-commercial ❌. FLUX.3 Klein: **FLUX Kommunity** (free under $5M revenue) ⚠️ [primary Comfy docs for FLUX.3] | |
| Photoreal, 4 MP, multi-reference | **FLUX.2 [dev]** (32B) | FLUX dev non-commercial (weights) ❌ without a BFL licence | ~64 GB bf16, ~32 GB fp8 + Mistral TE [memory]. Use H100/A100 80 GB or offload. |
| T2I, cheap and photoreal | **Z-Image-Turbo** (6B, 8 steps), **Z-Image (Base)** for fine-tuning; Fun Union ControlNet | **Apache-2.0** ✅ [secondary; consistent with LORA_TRAINING.md] | "8 steps on 16 GB VRAM" [primary Comfy docs]. Sub-second on H800 per Tongyi [primary README]. |
| Other commercially clean T2I | ERNIE-Image 8B (Apache), MOSS-Image 5B (Apache), Boogu-Image 0.1 (Apache), HiDream-I1/E1/O1 (MIT; I1 bundles Llama-3.1), Mage-Flow (MIT), Lens 3.8B (MIT), Chroma1 (Apache) | ✅ [primary Comfy docs] | Candidates for later bake-offs. **Avoid:** Ideogram 4.6 (NC), PixelDiT (NSCL NC), Krea 2 (Krea community licence; read it), MiniMax-H3 / P-H3 (paid licence in the US/EU/UK/KR) [primary]. |
| Reference conditioning, legacy | FLUX.1 **Redux** (style_models), **USO** (FLUX.1-based style+subject; native template `flux-1-uso`), ACE++ (FLUX Fill LoRA), InstantX/IP-Adapter variants | Inherit **FLUX.1 [dev] non-commercial** ❌ | Prefer Qwen-Edit-2511 / Klein-4B multi-reference for clean licensing. |
| Structural control | Qwen-Image **InstantX ControlNet Union** (canny/soft edge/depth/pose); **DiffSynth model patches** (canny/depth/**inpaint**) via `ModelPatchLoader`; **union control LoRA**; Z-Image-Turbo Fun ControlNet Union | Apache (Qwen/DiffSynth/InstantX releases) ✅ [primary docs; individual licences: memory] | Preprocessors: native Canny, **Lotus depth**, **Depth Anything 3**. `comfyui_controlnet_aux` for the rest (it downloads weights at runtime, a security consideration). |
| Inpaint / outpaint | Qwen DiffSynth inpaint patch; Qwen-Edit-2511; FLUX.2/Klein edit; core mask/composite nodes | as above | |
| Image-to-video | **Wan 2.2** TI2V-5B (fits 8 GB with offload), **I2V-A14B** (high/low-noise experts, fp8 ~14 GB each, UMT5-XXL fp8 TE); FLF2V, Fun-Inp/Control/Camera, VACE, Animate, S2V | **Apache-2.0** ✅ [primary Comfy docs] | 720p, 81 frames, 4-step (lightx2v): **~27 s (LightX2V's own optimised stack) to ~80 s (ComfyUI-style, including encode/decode) on a 5090**. Vendor estimate **45-60 s on H100 fp8**. Full 20-40 steps: **~9-12 min** [secondary, conflicting]. |
| I2V (closed successors) | Wan 2.5 / 2.6 | **No open weights** (API-only) [secondary]. Wan 3.0 status disputed [conflict] | |
| Video, audio+video | **LTX-2 (19B), 2.3, 2.5 (22B; int8 Comfy file)** | **LTX-2(.x) Community licence: free under $10M annual revenue; paid licence at ≥$10M** ⚠️ [primary LICENSE-2_x, amended 2026-11-11]. Gemma TE under Google terms. SimpleTuner calls it Apache [conflict] | Distilled 8-step variants exist. |
| Video | **HunyuanVideo 1.5** (8.3B, 720p, 24 GB, SR to 1080p) | Tencent Hunyuan Community licence: **excludes the EU, UK and South Korea, including outputs** ❌ for an EU/UK studio [primary LICENSE] | |
| Segmentation | **SAM 3 / 3.1** (text-prompted image and video segmentation/tracking) | **SAM License**: royalty-free, worldwide, permits commercial use; trade-control/ITAR restrictions; redistribution must carry the licence ✅ [primary LICENSE] | Text prompt max 32 tokens [primary]. |
| Background removal | **BiRefNet** (MIT ✅); **BiRefNet v2** (code MIT, weights on a **DINOv3** backbone "with its own licence" ⚠️) [primary Comfy docs]; **RMBG 3.0** (Bria generative matting, FLUX.2-VAE based) | RMBG 3.0 licence not stated in docs. **RMBG-1.4/2.0 were Bria non-commercial/paid** ❌ [memory] | Default to **BiRefNet v1 (MIT)**. Qwen-Image-2.1 RGBA is out (NC). |
| Depth | **Depth Anything 3**: Small/Base **Apache** ✅, Large/Giant/Nested **CC-BY-NC** ❌ [primary DA3 README]. **Depth Anything V2 Small Apache, Base/Large/Giant CC-BY-NC** [primary]. Lotus, Marigold v2, MoGe native. **Apple Depth Pro**: Apple sample-code-style licence (permissive, keep notice) [primary LICENSE header; read the full text] | | Use **DA3-Base or DA3-Small** for ControlNet depth and parallax. |
| Upscaling | Core ESRGAN-family loader (`upscale_models`); **SeedVR2** 3B/7B image+video restoration (fp8 3B = 3.4 GB) native; Wan 2.2 as a "creative" upscaler; partner nodes (Magnific/Topaz; paid) | SeedVR2: Apache (ByteDance Seed) [memory]. Check each ESRGAN model's licence individually | |
| Batch | `batch_size` on the latent node; queue many prompts (one GPU = serial, `--max-concurrent-workflows`); serverless = horizontal workers | | Batch 2-4 at 1 MP on 48-80 GB raises throughput per $ [memory]. |

### A.6 Security and dependency risk

**Incidents.**
- **ComfyUI_LLMVISION (June 2024):** a custom node whose bundled "OpenAI/Anthropic" wheels stole credentials. Victims reported a wave of unauthorized logins [secondary].
- **Ultralytics PyPI compromise (Dec 2024):** a crypto-miner in a dependency of popular packs such as Impact-Pack. Comfy issued a statement [secondary].
- **2026 botnet campaign (reported April 2026; Censys/CSA):** over **1,000 internet-exposed ComfyUI instances** were made to install malicious nodes through ComfyUI-Manager (**CVE-2025-67303**, arbitrary file upload leading to RCE, CVSS 7.5, **fixed in Manager 3.38**). The attackers then ran XMRig/lolMiner and proxy bots [secondary; censys.com blocked].

**Structural risks.**
- ComfyUI has **no auth**.
- Custom nodes are arbitrary Python executed at import, with pip installs.
- Many nodes download weights at runtime.
- `.ckpt/.pt/.bin` are pickle-based. Prefer `.safetensors`. ComfyUI loads torch files with safe/weights-only loading where it can, but do not rely on that [memory].
- Embedded workflow metadata leaks prompts.

**ComfyUI-Manager policy** [primary README]:
- `security_level = strong|normal|normal-|weak`. `strong` blocks "high" features (non-safetensors model downloads not in the default channel, ComfyUI downgrade, **snapshot restore**) and "middle" features (install/update/uninstall, restart).
- Git-URL and pip installs are now governed separately by `allow_git_url_install` / `allow_pip_install`.
- `network_mode = public|private|offline`.

**Controls for Manyworlds:**
1. Workers run **without the Manager** (do not pass `--enable-manager`), with `--disable-all-custom-nodes --whitelist-custom-nodes <list> --offline --disable-metadata`.
2. **Bind to localhost.** The RunPod worker handler or the gateway is the only client. On Pods, **do not publish port 8188 via the RunPod HTTP proxy** (`*.proxy.runpod.net` URLs are public). Use SSH tunnels or Tailscale for human editing.
3. **Nodes come only from a reviewed lockfile**, built into the image in CI. Review diffs (grep for `subprocess`, `requests`, `exec`, `base64`, `pip`), pin by SHA, and rebuild for updates. No runtime installs.
4. **Models:** safetensors only, sha256 verified against the manifest, from first-party or Comfy-Org repos.
5. **Egress firewall** on workers: allow only object storage, and Hugging Face during sync jobs. Keep secrets off workers, except a scoped S3 write key per bucket prefix.
6. A **separate "authoring" pod** (where humans build graphs in the UI, possibly with Manager at `security_level=normal`) is **never** the production runtime. Export API JSON and promote it through CI.

**Minimal vetted node set.** Core now covers T2I/edit/video for all models above, plus SAM 3.1, BiRefNet, DA3, SeedVR2, frame interpolation, video IO, masks and compositing [primary]. Start with **zero custom nodes**. Add only on demand:

| Pack | Why | Risk note |
|---|---|---|
| `ComfyUI-GGUF` (city96) | GGUF Qwen/Wan on ≤24 GB | Small, widely used [memory] |
| `comfyui_controlnet_aux` (Fannovel16) | Lineart/pose/softedge preprocessors | Downloads weights at runtime. Pre-seed them and block egress |
| `ComfyUI-KJNodes` (kijai) | Utilities, some Wan helpers | Large surface; pin SHA |
| `ComfyUI-VideoHelperSuite` (Kosinkadink) | Advanced video IO, only if core video nodes are insufficient | ffmpeg subprocess |

### A.7 Deployment on RunPod

**Pods vs Serverless** [primary runpod/docs + worker-comfyui]:

| | Pod | Serverless (worker-comfyui) |
|---|---|---|
| Billing | Per second while running. Volume disk is $0.10/GB-month running and **$0.20 stopped** | Per second from worker start to stop, **including cold start and model load**. Default idle timeout **5 s**. Image pull and *cached-model* download are not billed |
| Fits | LoRA training, authoring UI, long batch sessions (e.g. "render this video's 40 stills + 4 clips") | Bursty production calls from the gateway, horizontal scale |
| Interface | Your own gateway → ComfyUI HTTP/WS over a private tunnel | `POST https://api.runpod.ai/v2/<endpoint>/run|runsync` with `{"input":{"workflow":{…},"images":[{name,image(base64)}]}}`; output `images[]` as base64 or **S3 URL** (`BUCKET_ENDPOINT_URL`…). Request limits **10 MB `/run`, 20 MB `/runsync`**, so pass large inputs via the volume/S3 rather than base64. Webhooks supported. **v5.0.0 changed the output format**. Latest tag 5.11.0 |
| Models | `/workspace` network volume or container disk | Bake into the image (fastest cold start, big image), **network volume** (`/runpod-volume/models`), or **RunPod cached models** (Hugging Face repos only; workers land on hosts that already have the files; download not billed) |
| Cold start | n/a (you pay idle instead) | **FlashBoot** (console default ON; REST v2 default OFF) retains worker state for faster revival. Without it: container start + loading ~20-35 GB of weights from a network volume ≈ **1-3 min** [est]. With FlashBoot on warm-ish traffic, seconds [primary description; numbers: est] |
| Account limits | Default **$80/hour** spend limit | Same; also worker concurrency by tier |

**Storage prices** [primary runpod/docs]: network volume **$0.07/GB-month** (<1 TB) and $0.05 above. Container disk $0.10/GB-month. Global volumes: first 100 GB free, then $0.09. A typical model volume (Qwen-2512 fp8 + Edit-2511 fp8 + TE + VAE ≈ 55 GB; Wan 2.2 I2V fp8 pair + UMT5 ≈ 35 GB; Z-Image, Klein 4B, BiRefNet, DA3, SeedVR2 ≈ 25 GB) needs about **120 GB, which is ~$8.40/month**, billed whether or not you generate anything.

**GPU prices.** RunPod's live price grid was blocked. **Serverless flex prices below are from the runpod/docs repo, 2026-12-11** [primary]. Pod prices are search extracts [secondary; conflicting].

| GPU (VRAM) | Serverless $/s (flex) | ≈ $/h | Pod on-demand $/h (Secure; Community lower) |
|---|---|---|---|
| L4 / A5000 / 3090 (24 GB) | 0.00019 | 0.68 | L4 $0.39-0.69 [conflict, same page] |
| RTX 4090 "PRO" (24 GB) | 0.00031 | 1.12 | $0.89 (Community ~$0.34-0.69) |
| A6000 / A40 (48 GB) | 0.00034 | 1.22 | A40 ~$0.59 |
| L40 / L40S / 6000 Ada (48 GB) | 0.00053 | 1.91 | L40S ~$1.09 (Community ~$0.79) |
| RTX 5090 (32 GB) | not in serverless table | | **$1.39** (other listings $0.99-1.22) |
| A100 (80 GB) | 0.00076 | 2.74 | ~$1.6-2.2 [memory] |
| H100 "PRO" (80 GB) | 0.00116 | 4.18 | **PCIe $2.89, SXM $4.39** (one listing SXM $3.29) |
| RTX PRO 6000 (96 GB) | 0.00111 | 4.00 | |
| H200 (141 GB) / B200 (180 GB) | 0.00155 / 0.00240 | 5.58 / 8.64 | |

Serverless *active* (always-on) workers are discounted "through sales" [primary]. These 2026 prices are **noticeably higher than 2025 levels** (e.g. 5090 from ~$0.89 to $1.39). Confirm in the console before budgeting.

**VRAM guide** (inference, ComfyUI with fp8 files unless noted):

| Model | Weights on disk | Comfortable GPU | Minimum (with offload/GGUF) |
|---|---|---|---|
| Qwen-Image-2512 / Edit-2511 | fp8 20.4 GB + TE fp8 ~9 GB + VAE; bf16 40.9 GB | **48 GB (L40S/A40/A6000)** fp8, or 80 GB bf16 | 24 GB fp8 (86% use on 4090D) [primary]; ~12-16 GB GGUF Q4-Q5 [memory] |
| FLUX.2 Klein 4B | ~8 GB + Qwen3 4B TE | 16-24 GB | 8.4-9.2 GB [primary] |
| Z-Image Turbo/Base 6B | ~12 GB bf16 + Qwen3 4B TE | 24 GB | 16 GB [primary] |
| FLUX.2 dev 32B | ~32 GB fp8 + ~24B Mistral TE | 80 GB | 24-32 GB with heavy offload [memory] |
| Wan 2.2 I2V A14B | 2 × ~14 GB fp8 + UMT5 fp8 ~6.7 GB + VAE | **48-80 GB** (720p×81f) | 24 GB with offload, slower [secondary] |
| Wan 2.2 TI2V 5B | ~10 GB fp16 | 24 GB | 8 GB [primary] |
| HunyuanVideo 1.5 8.3B | fp16 ~17 GB | 24-48 GB | 24 GB [primary] |

**Cost per output: self-hosted vs fal** [est from the timings and prices above; fal prices from GENERATION_MODELS.md]

Assumptions:
- Qwen-Image-2512 fp8 at ~1 MP. "Full" means 30-50 steps with CFG, about **25 s on an L40S or 4090-class GPU and ~12 s on an H100**, plus ~2 s of encode/decode/upload. "Lightning" means 4-8 steps, about **6-8 s on an L40S and ~3-4 s on an H100**. These are scaled from Comfy's 4090D numbers at 1328².
- Wan 2.2 I2V 720p, 81 frames: **4-step ~70 s on an H100 and ~150 s on an L40S**; full ~600 s on an H100.
- Cold start ≈ 90 s (L40S) or 120 s (H100, video), billed.
- Low volume = 400 images + 40 clips per month in 10 bursts. Moderate = 4,000 images + 400 clips per month in 40 bursts.

| Item | Self-hosted serverless, per unit | + cold-start share (low / moderate) | fal per unit |
|---|---|---|---|
| Qwen-2512 1 MP full, L40S | 27 s × $0.00053 = **$0.014** | +$0.0012 / +$0.0005 | $0.02/MP base; $0.035/MP LoRA endpoint [conflict] |
| Qwen-2512 1 MP full, 4090 PRO (24 GB, tight) | 27 s × $0.00031 = **$0.008** | +$0.0007 / +$0.0003 | |
| Qwen-2512 1 MP Lightning, L40S | 9 s = **$0.005** | same | n/a |
| Wan 2.2 I2V 5 s 720p 4-step, H100 | 70 s × $0.00116 = **$0.08** | +$0.035 / +$0.014 | turbo **$0.10/clip**; LoRA i2v **$0.50/clip** ($0.10/s) |
| Wan 2.2 same, L40S | 150 s × $0.00053 = **$0.08** | +$0.012 / +$0.005 | |
| Wan 2.2 full-quality 20+ steps, H100 | ~600 s = **$0.70** | | |

| Monthly | fal | Self-hosted (compute + ~$8.40 volume) |
|---|---|---|
| Low: 400 Qwen images + 40 clips | 400 × $0.02-0.035 + 40 × $0.10-0.50 = **$12-34** | full + 4-step: ~$6 + $4.6 + $8.4 = **~$19**; Lightning: ~$2 + $4.6 + $8.4 = **~$15** |
| Moderate: 4,000 images + 400 clips | **$120-340** | full: ~$58 + $38 + $8.4 = **~$105**; Lightning: ~$22 + $38 + $8.4 = **~$70** |

Reading: at low volume self-hosting is **cost-neutral**, and engineering time dominates. At moderate volume it saves roughly 1.2-5×, mostly through Lightning drafts and avoiding fal's LoRA video surcharge. The **non-cost** gains carry the decision: any Apache LoRA or ControlNet graph, compositing chains in one call, no per-endpoint availability risk, and the same engine for training eval and production.

### A.8 Alternatives, and when ComfyUI is not the right choice

| Option | When better than ComfyUI |
|---|---|
| **diffusers worker** (one pipeline per container; Day-0 Qwen-Image, 2512, 2.1, Wan, Z-Image) | A single fixed model with a typed API and minimal dependencies. Easier to secure and test. Weaker at multi-model graphs, ControlNet zoo, and memory offload. |
| **vLLM-Omni / SGLang-Diffusion / LightX2V** (Day-0 Qwen-Image, Edit-2511, 2512, 2.1 with FP8, CUDA graphs, parallelism) [primary Qwen README] | **High-throughput serving** of one model. LightX2V's Wan 2.2 4-step is ~2-3× faster than typical ComfyUI runs [secondary]. Use at volume. |
| **SwarmUI** | A friendlier UI and multi-GPU backend balancing *on top of* ComfyUI. Adds a layer; not needed behind Manyworlds. |
| **InvokeAI** | Artist-facing canvas UI (Apache-2.0). Not an API-first backend; slower model coverage [memory]. |
| **Modal** | Python-native serverless with good cold-start tooling. ai-toolkit ships Modal configs [primary]. A good alternative host for diffusers workers or training. |
| **Comfy Cloud / Developer Platform** | Managed ComfyUI-as-API, with no GPU operations. Commercial terms are via Comfy (and MiniMax H3 licensing is included there) [primary]. |

**Not ComfyUI when:**
- the job is one model at very high QPS (use an optimised server);
- the security posture cannot tolerate a large, fast-moving Python surface;
- nobody on the team will own graph maintenance (node ids change, templates evolve monthly);
- you only call closed APIs (fal or Comfy partner nodes directly is simpler).

---

## B. LoRA training

### B.1 ostris ai-toolkit [primary GitHub README + `config/examples`, commit 2026-12-11]

**Coverage.** It covers almost everything relevant:
- **Image:** FLUX.1, FLUX.2-dev, **FLUX.2-klein-base-4B/9B**, **FLUX.3 Image Klein**, Chroma, Lumina2, **Qwen-Image, Qwen-Image-2512**, Qwen-Image-2.1 (+Turbo), HiDream, OmniGen2, **Z-Image Turbo, Z-Image (Base), Z-Image De-Turbo**, SDXL, SD1.5, ERNIE-Image, Krea 2, Ideogram 4 FP8, and others.
- **Edit:** Kontext, **Qwen-Image-Edit / 2509 / 2511**.
- **Video:** **Wan 2.1/2.2 (T2V/I2V A14B, TI2V-5B)**, **LTX-2 / 2.3 / 2.5**, MiniMax-H3.
- **Interfaces:** GUI and CLI, an **official RunPod Pod template** (`console.runpod.io/deploy?template=0fqzfjy6f3`), Modal configs, and Ostris Cloud.

**Qwen-Image config** (`train_lora_qwen_image_24gb.yaml`, which also applies to 2512 via `name_or_path: Qwen/Qwen-Image-2512` and the matching arch; the ostris.com 2512 page was blocked) [primary]:
- LoRA `linear: 16`, `alpha: 16`.
- `optimizer: adamw8bit`, `lr: 1e-4`, `batch_size: 1`, `gradient_checkpointing: true`, `noise_scheduler: flowmatch`, `dtype: bf16`.
- `steps: 2000`, with the comment "500-4000 is a good range".
- Dataset: `resolution: [512, 768, 1024]` ("qwen image enjoys multiple resolutions"; automatic bucketing), `cache_latents_to_disk: true`, `caption_dropout_rate: 0.05`.
- **`cache_text_embeddings: true` is "required for 24GB"**. The trigger-word auto-insert does not work with cached embeddings, so write the trigger into the captions yourself.
- Quantisation: `quantize: true`, **`qtype: "uint3|ostris/accuracy_recovery_adapters/qwen_image_torchao_uint3.safetensors"`** (3-bit plus an Accuracy Recovery Adapter), `quantize_te: true` with `qtype_te: qfloat8`, and `low_vram: true`.
- Sampling: every 250 steps, 1024², 25 steps, guidance 3, seed 42 with `walk_seed`. Saves every 250 steps, keeps 4.
- **Interpretation** [est]: with **48 GB+** you can drop to `qfloat8` (or no quantisation on 80 GB) and turn off `low_vram` for better fidelity and speed. On 24-32 GB keep uint3/uint4 + ARA.

**Wan 2.2 14B config** [primary]:
- `linear: 32`, `arch: wan22_14b`, `qtype: uint4|…wan22_14b_t2i_torchao_uint4`.
- `train_high_noise` and `train_low_noise` both true, with `switch_boundary_every: 10`.
- `num_frames: 1` for image-only training. Raise it for video ("very VRAM intensive").
- Either `cache_text_embeddings` or `unload_text_encoder` on 24 GB.

**Measured speeds** (few published):
- **Qwen-Image-2512 on 1× H100 (ai-toolkit via Modal): 1.52 s/step**, 11.9 s per sample image. 189 images, rank 32, buckets 768/1024/1328, 3,500 steps took **1 h 47 m and cost $8.67 billed** [secondary-primary: GitHub PR ProfSynapse/Synaptic-Tuner#174].
- **Z-Image Turbo on a 5090:** 3,000 steps in ~25-60 min (≈0.5-1.2 s/step). On a 4090: ~35 min to 1.5 h [secondary, inconsistent].
- No credible Klein 4B or Wan timings were found. Estimates are marked [est].

**Other trainers:**

| Trainer | Coverage (2026-12) | Maturity / fit |
|---|---|---|
| **ai-toolkit** (ostris) | Widest: all of the above, plus ARA low-bit training, GUI, RunPod template | **Default.** Fast model adoption. Configs are simple. Single maintainer, so pin a commit. |
| **musubi-tuner** (kohya) | HunyuanVideo / 1.5, **Wan 2.1/2.2** (incl. single-frame), FramePack, FLUX.1 Kontext, **FLUX.2 dev/klein, Qwen-Image, Z-Image**, Kandinsky 5, MiniMax-H3 [primary] | Very solid for **video LoRAs** and memory (block swap). CLI only. |
| **kohya sd-scripts** | SD1.5/SDXL/SD3/FLUX.1/FLUX.2 (partial), MOSS-Image, Lumina… [primary] | The legacy standard. Less relevant for Qwen/Wan. |
| **SimpleTuner** (bghira) | Qwen Image, Z-Image, FLUX.2 (klein 4B/9B, dev), Wan 2.x (I2V high/low presets), LTX-2, HunyuanVideo 1.5, Kandinsky 5 [primary] | Strong multi-GPU and DeepSpeed; heavier setup. Its licence table is wrong for LTX-2 [conflict]. |
| **DiffSynth-Studio** (ModelScope; Qwen's partner) | Qwen-Image family incl. 2.1, Z-Image (+ ControlNets), FLUX.2/Klein, LTX-2.x [primary] | **Reference implementation** for Qwen (DiffSynth ControlNets and i2L come from it). Docs partly in Chinese. |
| **OneTrainer** | Z-Image, Qwen Image, FLUX.1, Flux.2 Dev/Klein, Chroma, SD*, Hunyuan Video… [primary] | Good GUI. Weaker for video. |

### B.2 Concrete training economics (small style LoRA: 20 images, 768-1024 px, ~1,250 steps, rank 16, batch 1)

Hidden fixed costs per fresh pod:
- Template boot about 3-5 min.
- **Base model download** from Hugging Face. ai-toolkit pulls *diffusers-format* weights, which are separate from ComfyUI's single files, so expect a second download for eval.
- Quantisation at load, plus latent and text-embedding caching (about 1-3 min for 20 images).

Download sizes and times [est from parameter counts]:

| Base model | Download size | Download time at ~150-300 MB/s |
|---|---|---|
| Qwen-Image-2512 (20B bf16 + 7B VL TE + VAE) | ~58 GB | ~4-8 min |
| Z-Image | ~20 GB | ~1-3 min |
| Klein 4B | ~16 GB | ~1-2 min |
| Wan 2.2 A14B (bf16 pair + UMT5) | ~65 GB | ~5-10 min |

A **network volume** removes repeat downloads but costs $0.07/GB-month: 60 GB is $4.20/month. That is cheaper than re-downloading only above roughly 10-15 runs a month.

| Base (licence) | GPU / mode | s/step [est] | Train 1,250 steps | Overhead (boot + download + cache + samples) | **GPU $ total** |
|---|---|---|---|---|---|
| **Qwen-Image-2512** (Apache) | **L40S 48 GB, qfloat8**, $1.09/h | ~2.0-2.5 | 42-52 min | ~20 min | **~$1.1-1.3** (Community ~$0.9) |
| Qwen-Image-2512 | **H100 PCIe 80 GB**, bf16 or qfloat8, $2.89/h | ~1.2-1.5 (1.52 measured with 1328 buckets and rank 32) | 25-31 min | ~15 min | **~$2.0-2.2** |
| Qwen-Image-2512 | RTX 5090 32 GB, uint4/uint3 + ARA, low_vram, $1.39/h | ~2.5-3.5 | 52-73 min | ~20 min | ~$1.7-2.2 (more quantisation risk) |
| Qwen-Image-2512 | A40 48 GB, $0.59/h | ~4-5 | 83-104 min | ~25 min | ~$1.1-1.3 (slow) |
| **Z-Image Base / De-Turbo** (Apache) | 5090 or L40S | ~0.6-1.0 | 13-21 min | ~10 min | **~$0.4-0.7** |
| **FLUX.2 Klein 4B base** (Apache) | 4090/5090 | ~0.5-0.8 | 10-17 min | ~8 min | **~$0.3-0.6** |
| FLUX.2 Klein 9B (non-commercial) | 5090 / L40S | ~1.0-1.5 | 21-31 min | ~10 min | ~$0.6-0.9 |
| FLUX.2 dev 32B (non-commercial) | H100, fp8/uint4 | ~2-3 | 42-63 min | ~25 min | ~$3.2-4.2 |
| **Wan 2.2 A14B, image-only** (`num_frames: 1`, both experts) | H100, uint4 + ARA | ~2-3 | 42-63 min | ~25 min | **~$3.2-4.2** |
| Wan 2.2 A14B, short clips (33-49 frames, 480p) | H100 | ~8-15 | 2.8-5.2 h | ~30 min | **~$9-17** |

For comparison (from LORA_TRAINING.md):
- fal Qwen-2512 trainer v2: **$0.00095/step, about $1.19 for 1,250 steps**.
- fal Z-Image: $2.26 per 1k steps.
- fal Wan 2.2 i2v: ~$5 per 1k steps.

**Self-hosted Qwen training is not cheaper than fal's v2 trainer.** Self-hosting wins on control (rank, quantisation, buckets, eval on the same pod) and on running many variants in one session.

### B.3 Base model choice for stylised and photoreal looks

| Base | Licence | Style-LoRA quality (practitioner reports) | Trainability / cost | Inference cost (self-hosted) |
|---|---|---|---|---|
| **Qwen-Image-2512** | **Apache-2.0** | Broadest style range: illustration, anime, flat, typography/text in frame. Ranked strongest open model on AI Arena by Qwen [primary claim]. Reports describe it as "a great all-rounder" but more literal/gritty than Z-Image, and some rank its prompt adherence below Klein [secondary, anecdotal] | Heavy (20B). Needs 48 GB for comfortable training, but trains well at rank 16-32, 1-2k steps | Highest of the clean options. Lightning 4/8-step LoRAs bring it within ~2-3× of Klein |
| Qwen-Image-2.1 / Turbo | **Research licence, non-commercial** | n/a | n/a | **Excluded** |
| **Z-Image (Base) / Turbo** | Apache-2.0 | Excellent photoreal and "non-AI" look. Narrower stylisation; anime/illustration weaker than Qwen per reports. **Train on Base or De-Turbo**, because training on Turbo erodes the distillation [secondary] | Cheap (6B) | Very cheap (8 steps on Turbo; a Base LoRA can be applied to Turbo, with mixed results [secondary]) |
| **FLUX.2 Klein 4B** | **Apache-2.0** | Fast, good for flat/vector and semi-real. "Works better than Z-Image Turbo for other styles but lacks the range of Qwen or FLUX.2 dev" [secondary blog]. Opinions split [secondary HF thread] | Cheapest. Base (undistilled) is the trainable one | Cheapest (distilled ~1.2 s per image on a 5090) |
| FLUX.2 Klein 9B | **Non-commercial** | Better than 4B for semi-real | Cheap | Excluded for self-hosting without a licence |
| FLUX.2 dev | **Non-commercial** weights | Best photoreal LoRA fidelity | Expensive | Self-hosting needs a BFL licence. Use fal instead (see LORA_TRAINING.md) |
| FLUX.3 Klein | FLUX Kommunity (free under $5M revenue) | New; few reports | Supported by ai-toolkit | Viable while under the revenue cap [primary Comfy docs] |
| Wan 2.2 (stills) | Apache-2.0 | Image LoRAs give cinematic, video-coherent frames. A style LoRA on Wan also stabilises i2v | Medium-heavy | Train only if i2v drifts off-style (see LORA_TRAINING.md) |

**Mapping to Manyworlds looks** [synthesis; test before committing]:

| Look | First base | Cheap challenger |
|---|---|---|
| Ink, paper-cutout, isometric, flat cartoon | Qwen-Image-2512 | Klein 4B |
| Photoreal documentary | Z-Image Base LoRA, or prompt-only Qwen-2512 | |
| Character consistency | Qwen-Edit-2511 multi-reference first; LoRA only if it fails | |

### B.4 Cheap evaluation practice

- **Fixed eval pack, reused across every base and run.** Use 12 prompts, never in the training captions: 4 in-domain subjects, 4 out-of-domain subjects (tests style transfer rather than memorisation), 2 with in-image text, and 2 compositional/multi-subject. Run 2 fixed seeds each at the target aspect (16:9 1664×928).
- **Grid:** checkpoints {500, 750, 1000, 1250} × strength {0.75, 1.0} × the eval pack, plus three baselines:
  - (a) the base model, prompt-only, with the best style prompt;
  - (b) **Qwen-Image-Edit-2511 with 2-3 style reference images** (or Klein-4B multi-reference);
  - (c) the fal-trained LoRA, if one exists.
- **Rendering:** run the grid in **ComfyUI from the same versioned workflow** used in production, so eval results transfer.
- **Cheap automatic pre-filters:**
  - style similarity to the reference set (CLIP/DINOv2 embedding cosine);
  - prompt adherence by VLM judge;
  - memorisation (nearest-neighbour similarity to training images above a threshold means overfit);
  - text-render OCR check.
- **Human decision:** blind pairwise A/B in the Manyworlds QC UI on about 24 pairs.
- **Stop rule:** if baseline (b) wins or ties on more than 40% of pairs, do not train a LoRA for that style. Use the reference-conditioning workflow instead.
- Log everything with the run: dataset hash, config, trainer commit, base model hash, eval workflow version, seeds.

---

## C. Recommendation

### C.1 What ComfyUI adds on top of the studio's existing self-hosted models

1. **One runtime for every open model**, with day-0 support and fp8/GGUF/offload memory management. There is no per-model server code to maintain.
2. **Composable graphs:**
   - T2I + LoRA stack + ControlNet (depth/pose from DA3/SAM 3)
   - → BiRefNet cutout → composite → SeedVR2 upscale
   - → Wan 2.2 i2v, in **one job**.
   This replaces several bespoke glue scripts.
3. **Speed modes as data, not code:** Lightning 4/8-step LoRA subgraphs for drafts, full steps for finals.
4. **A shared engine for LoRA eval and production**, plus a visual authoring tool for the creative lead. An authoring pod exports API JSON into the registry.
5. An **exit path to managed hosting** (Comfy Cloud / Developer Platform) with the same graphs.

### C.2 Proposed architecture

```
Manyworlds (orchestration, prompts, creative, QC, asset registry)
   │  MediaJob{workflow_id@semver, params, inputs[s3://…], seed, budget, licence_policy}
   ▼
Media Gateway (small service; owns policy)
   ├─ Workflow Registry (git: API JSON + manifest + golden tests; CI validates vs /object_info)
   ├─ Model Registry (name → sha256, size, source, licence, allowed_commercial, volume path)
   ├─ LoRA Registry (from LORA_TRAINING.md: base, dataset hash, eval scores, strength defaults)
   ├─ Router: self-hosted ComfyUI ↔ fal fallback (same logical job types); cost + latency + licence rules
   ├─ Executors:
   │    • RunPod Serverless endpoint(s) running worker-comfyui (custom image, pinned runtime)
   │        - endpoint A "image-48g": L40S/A6000; Qwen-2512/Edit-2511 fp8, Z-Image, Klein-4B, BiRefNet, DA3
   │        - endpoint B "video-80g": H100/A100; Wan 2.2 I2V fp8 (+ Lightning), SeedVR2
   │    • (optional) a burst Pod for big batch sessions, gateway talks HTTP/WS over a private tunnel
   └─ Artifacts: worker uploads outputs to S3/R2 (BUCKET_* env) → gateway records
        {job, workflow@ver, runtime digest, model+LoRA hashes, seed, timings, $} → Manyworlds QC
Training lane: ai-toolkit Pod (on demand) → LoRA .safetensors → S3 + network-volume models/loras/ → registry → eval workflow
```

Rules:
- Workers never see Manyworlds credentials.
- Inputs arrive as presigned URLs or volume paths. This avoids the 10/20 MB base64 limit and needs a small handler tweak or a `LoadImageFromURL` core equivalent. Otherwise the gateway pre-stages files on the volume via the S3 API.
- Every job carries a licence policy. The gateway refuses workflows whose model manifest has `allowed_commercial: false`, which blocks Qwen-Image-2.1, Klein 9B, DA3-Large, HunyuanVideo (EU/UK), and similar.

### C.3 Minimal first deployment (about one engineering day; ~$10-15/month standing cost)

1. **Network volume:** 120 GB in one data centre with L40S and H100 stock, about $8.40/month. Populate it from a temporary pod using a manifest-driven `sync_models.py` that hashes each file:
   - Qwen-Image-2512 fp8, Qwen2.5-VL-7B fp8 TE, Qwen VAE
   - Lightning 4/8-step LoRAs
   - Qwen-Edit-2511 fp8
   - Z-Image Turbo
   - BiRefNet
   - DA3-Base
2. **Image:** `FROM runpod/worker-comfyui:5.11.0-base`, ComfyUI pinned at v0.48.2, **no custom nodes**. Launch args: `--disable-all-custom-nodes --offline --disable-metadata`. Set S3 env vars and `REFRESH_WORKER=false`.
3. **One serverless endpoint**, "image-48g": L40S, then A6000/A40 as fallback. Min workers 0, max 2, FlashBoot on, idle timeout 30-60 s for burst sessions, execution timeout 300 s.
4. **Three registry workflows:**
   - `qwen2512_t2i_lora` (full and Lightning subgraph variants; two LoRA slots)
   - `qwen_edit2511_multiref` (up to 3 references)
   - `birefnet_cutout`
   Each has golden tests.
5. **Gateway route** behind a feature flag, with fal as the default and automatic fallback. Shadow-run 10% of stills to compare cost, latency and QC scores for two weeks.
6. Add the video endpoint (H100, Wan 2.2 I2V fp8 + 4-step LoRA) **only after** the image path has paid for itself, or when a LoRA i2v need appears. Until then fal turbo at $0.10 per clip is fine.

### C.4 A $3-5 first LoRA experiment (self-hosted RunPod)

**Goal:** answer two questions:
- Does a Qwen-Image-2512 style LoRA beat prompt-only and Qwen-Edit-2511 multi-reference for one Manyworlds look (e.g. "paper cutout")?
- Is Z-Image or Klein-4B a viable cheap base?

**Dataset:** 20 curated images at 1024 px, captioned with a trigger token written into the captions (needed because text embeddings are cached), and 3 held-out style references for the Edit baseline.

**Setup:**
- **Pod:** 1× **L40S 48 GB** Secure (~$1.09/h; Community ~$0.79/h), ostris official template, 200 GB container disk, **no network volume** (one-off).
- **Qwen config:** ai-toolkit Qwen config with `name_or_path: Qwen/Qwen-Image-2512`, `quantize: true`, `qtype: qfloat8` (instead of uint3), `low_vram: false`, `resolution: [768, 1024]`, `linear: 16`, `lr: 1e-4`, `adamw8bit`, `steps: 1250`, `save_every: 250`, `cache_text_embeddings` + `cache_latents_to_disk`. Sampling every 250 steps with 4 fixed prompts at 25 steps.
- **Comparator:** Klein-4B base (Apache), or Z-Image Base, with `steps: 1250`, rank 16, 1024.
- **Eval:** start ComfyUI v0.48.2 on the same pod, bound to localhost and reached through an SSH tunnel. Run the §B.4 pack (12 prompts × 2 seeds) for checkpoints 750 and 1250 at strength 1.0, plus baselines (a) and (b). Use 30-step full quality.

| Line item | Minutes | $ at $1.09/h |
|---|---|---|
| Pod boot + template ready | 5 | 0.09 |
| Download Qwen-Image-2512 diffusers weights (~58 GB) | 6 | 0.11 |
| qfloat8 quantise + cache latents/TE (20 imgs) | 5 | 0.09 |
| Train 1,250 steps @ ~2.2 s/step | 46 | 0.84 |
| In-training samples (5 × 4 imgs × ~20 s) | 7 | 0.13 |
| Download Klein-4B base (~16 GB) + cache | 3 | 0.05 |
| Train Klein-4B 1,250 steps @ ~0.7 s/step + samples | 17 | 0.31 |
| ComfyUI install + Comfy-Org fp8 files (Qwen-2512 20 GB, Edit-2511 fp8 ~20 GB, TE, VAE, Klein-4B) | 8 | 0.15 |
| Eval renders: Qwen LoRA 2 ckpts × 24 + baseline (a) 24 + Edit-2511 (b) 24 = 96 imgs × ~22 s | 35 | 0.64 |
| Eval renders: Klein-4B LoRA 2 ckpts × 24 = 48 imgs × ~6 s | 5 | 0.09 |
| Upload LoRAs + grids to S3; slack/idle buffer | 15 | 0.27 |
| Container disk 200 GB × ~2.5 h | n/a | 0.07 |
| **Total** | **~152 min** | **≈ $2.84** |
| Contingency (re-run one config, or H100 instead of L40S, or Secure-to-Community price variance) | n/a | +$1-2, so **$3-5 cap** |

**Guardrails:**
- Set a RunPod spend alert.
- **Terminate (not stop) the pod at the end**, because a stopped pod's volume disk bills at $0.20/GB-month.
- If it is the same week, pre-copy weights to a 100 GB network volume only when a second experiment is planned within 2 weeks (about $7/month).
- **Decision rule:** promote the LoRA to the registry if it wins at least 60% of blind pairs against the better of baselines (a) and (b) on the out-of-domain prompts, with no memorisation flags. Otherwise standardise that look on the Qwen-Edit-2511 multi-reference workflow.

---

### Sources (main)

**Primary (GitHub):**
- [Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI): `server.py`, `comfy/cli_args.py`, `nodes.py`, `execution.py`, `extra_model_paths.yaml.example`, `docs/installation.md`; tags to v0.48.2.
- [Comfy-Org/docs](https://github.com/Comfy-Org/docs), the source of docs.comfy.org: Qwen-Image/2512/2.1/Edit-2511, FLUX.2 Klein/dev, FLUX.3 Klein, Z-Image, Wan 2.2, LTX-2/2.5, HunyuanVideo 1.5, BiRefNet v1/v2, RMBG 3.0, SAM 3, DA3, SeedVR2, upscaling.
- [Comfy-Org/ComfyUI-Manager](https://github.com/Comfy-Org/ComfyUI-Manager) README (security policy, snapshots) and [Comfy-Org/comfy-cli](https://github.com/Comfy-Org/comfy-cli) README.
- [runpod-workers/worker-comfyui](https://github.com/runpod-workers/worker-comfyui) README and docs (configuration, network-volumes, customization).
- [runpod/docs](https://github.com/runpod/docs): serverless/pricing, pods/pricing, storage, endpoint-configurations (FlashBoot), model-caching, `snippets/serverless-gpu-pricing-table.mdx`.
- [ostris/ai-toolkit](https://github.com/ostris/ai-toolkit) README and `config/examples/train_lora_qwen_image_24gb.yaml`, `train_lora_wan22_14b_24gb.yaml`.
- Trainer READMEs: [musubi-tuner](https://github.com/kohya-ss/musubi-tuner), [sd-scripts](https://github.com/kohya-ss/sd-scripts), [SimpleTuner](https://github.com/bghira/SimpleTuner), [DiffSynth-Studio](https://github.com/modelscope/DiffSynth-Studio), [OneTrainer](https://github.com/Nerogar/OneTrainer).
- Licence files: [QwenLM/Qwen-Image](https://github.com/QwenLM/Qwen-Image) (Apache), [QwenLM/Qwen-Image-2.1 LICENSE](https://github.com/QwenLM/Qwen-Image-2.1) (Research), [Lightricks/LTX-2 LICENSE-2_x](https://github.com/Lightricks/LTX-2), [Tencent-Hunyuan/HunyuanVideo-1.5 LICENSE](https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5), [facebookresearch/sam3 LICENSE](https://github.com/facebookresearch/sam3), [Depth-Anything-V2](https://github.com/DepthAnything/Depth-Anything-V2), [Depth-Anything-3](https://github.com/ByteDance-Seed/Depth-Anything-3), [BiRefNet](https://github.com/ZhengPeng7/BiRefNet), [apple/ml-depth-pro](https://github.com/apple/ml-depth-pro), [Tongyi-MAI/Z-Image](https://github.com/Tongyi-MAI/Z-Image).

**Secondary:**
- [ai-toolkit Qwen-2512 H100 timing (Synaptic-Tuner PR #174)](https://github.com/ProfSynapse/Synaptic-Tuner/pull/174).
- RunPod pod prices: [runpod.io/pricing via search](https://www.runpod.io/pricing), [computeprices](https://computeprices.com/providers/runpod), [gpus.io](https://gpus.io/en/providers/runpod).
- Wan 2.2 speed: [LightX2V blog](https://light-ai.top/LightX2V-BLOG/posts/LightWan22-A14B/), [Spheron](https://www.spheron.network/blog/image-to-video-gpu-cloud-ltx-wan-hunyuan/).
- Security: [Censys botnet report](https://censys.com/blog/comfyui-servers-cryptomining-proxy-botnet/), [The Hacker News](https://thehackernews.com/2026/04/over-1000-exposed-comfyui-instances.html), [CVE-2025-67303 (NVD)](https://nvd.nist.gov/vuln/detail/CVE-2025-67303), [Tencent Xlab advisory](https://xlab.tencent.com/en/2026/01/06/xlab-26-001/), [Comfy ultralytics statement](https://blog.comfy.org/p/comfyui-statement-on-the-ultralytics-crypto-miner-situation).
- Qwen-Image-2.1 licence coverage: [aiweekly](https://aiweekly.co/alerts/alibaba-ships-qwen-image-21-7b-dit-with-native-2048x2048-and-rgba-drops-apache).
- Wan 2.5/2.6 status: [wan27.org](https://wan27.org/blog/wan-3-open-source).
- Style comparisons: [diffusiondoodles on Klein](https://diffusiondoodles.substack.com/p/flux2-klein-shrinking-flux2-dev), [Z-Image HF discussion #135](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo/discussions/135).
- Z-Image training times: [FurkanGozukara discussion #350](https://github.com/FurkanGozukara/Stable-Diffusion/discussions/350), [zimageturbo guide](https://zimageturbo.com/blog/z-image-lora-training-guide).
