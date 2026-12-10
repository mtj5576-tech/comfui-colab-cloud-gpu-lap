# Exploring Google AI Pro Possibilities | 开发 Google Pro 会员应用可能

[English](README.en.md) · [简体中文](README.md)

> **Overview**: A complete hybrid AI creative production stack combining a **local consumer GPU (e.g., RTX 3060 Laptop 6GB)** with **Google AI Pro (Google Colab Cloud GPUs + Google One / Drive multi-TB persistent storage)**. Run free local 4K video/image sharpening (`4x_NMKD-Siax_200k`) via ComfyUI or a streaming FP16 Python CLI, while offloading heavy cloud generation (LTX-2.3 video, MiniMax H3 audio-video, Qwen-Image-2.1 Turbo diagrams/editing, SeedVR2 3B int8 diffusion upscaling) to Google Colab L4/A100 GPUs managed by `google-colab-cli` and `Colab Tools`.
>
> *By the way, the Google ecosystem is awesome! Proud Google believer — Hakimi!*

---

## 1. Hybrid Architecture

```mermaid
flowchart LR
    subgraph Local["Local Workstation (Windows 11 + RTX 3060 6GB)"]
        LComfy["Local ComfyUI<br/>(VHS + KJNodes + 4x_NMKD-Siax_200k)"]
        LScript["One-Click 4K Upscaler<br/>(upscale_4k.py / FP16 Tiled Streaming)"]
        ColabApp["Colab Tools Desktop App<br/>(WSL 2 + google-colab-cli)"]
    end

    subgraph Cloud["Google Ecosystem (Colab + Google One Drive)"]
        Drive["Google Drive Persistent Vault<br/>ColabTools/models, workflows & outputs"]
        ColabCPU["Colab CPU Runtime<br/>(Runs 00_一键云端下载推荐模型到Drive.ipynb)"]
        ColabGPU["Colab GPU Runtime (L4 / A100)<br/>Cloud ComfyUI + extra_model_paths.yaml"]
    end

    ColabApp -- "Encrypted SSH Tunnel / GPU Queue / Idle Auto-Shutdown" --> ColabGPU
    ColabCPU -- "Datacenter aria2c 16-Thread Pull from HuggingFace" --> Drive
    Drive <-- "Zero-Copy Model Mount & Auto Output Backup" --> ColabGPU
    Drive -- "Download 720p/1080p Clips" --> LScript
    Drive -- "Sync Workflows" --> LComfy
```

---

## 2. Step-by-Step Setup

### Phase 1: Local ComfyUI + 4K Upscaling Workstation (6GB VRAM Friendly)

1. **Clone ComfyUI & Essential Video Nodes** (installed on a non-system drive such as `E:\comfui`):
   ```powershell
   git clone --depth 1 https://github.com/Comfy-Org/ComfyUI.git E:\comfui
   git clone --depth 1 https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git E:\comfui\custom_nodes\ComfyUI-VideoHelperSuite
   git clone --depth 1 https://github.com/kijai/ComfyUI-KJNodes.git E:\comfui\custom_nodes\ComfyUI-KJNodes
   ```
2. **Create a Python 3.12 Virtual Environment & Install PyTorch CUDA 13.0**:
   ```powershell
   uv venv --python 3.12 E:\comfui\.venv --seed
   uv pip install --python E:\comfui\.venv\Scripts\python.exe torch torchvision torchaudio --extra-index-url https://download.pytorch.org/whl/cu130
   uv pip install --python E:\comfui\.venv\Scripts\python.exe -r E:\comfui\requirements.txt -r E:\comfui\manager_requirements.txt -r E:\comfui\custom_nodes\ComfyUI-VideoHelperSuite\requirements.txt -r E:\comfui\custom_nodes\ComfyUI-KJNodes\requirements.txt
   ```
3. **Download `4x_NMKD-Siax_200k.pth`** (63.8 MB, crisp natural detail without oil-painting artifacts):
   ```powershell
   New-Item -ItemType Directory -Force -Path E:\comfui\models\upscale_models | Out-Null
   curl.exe -L --fail -o E:\comfui\models\upscale_models\4x_NMKD-Siax_200k.pth "https://huggingface.co/gemasai/4x_NMKD-Siax_200k/resolve/main/4x_NMKD-Siax_200k.pth"
   ```
4. **Launch ComfyUI or Use the Streaming 4K Script**:
   - Copy `scripts/start_comfyui.bat`, `scripts/upscale_4k.py`, and `scripts/一键4K超分.bat` into `E:\comfui\`.
   - Drag and drop any 1080p/2K video or image onto `一键4K超分.bat` for FP16 tiled streaming 4K upscaling (~4.8s/frame on RTX 3060 6GB), or open `07_视频超分_NMKD_Siax_本地4K锐化.json` inside ComfyUI.

---

### Phase 2: Windows 11 + WSL 2 (`Ubuntu-24.04` on E:\) + `Colab Tools`

Because the official [`google-colab-cli`](https://github.com/googlecolab/google-colab-cli) runs on Linux/macOS, [`Colab Tools`](https://github.com/LJMStark/Colab-Tools) bridges Windows 11 through **WSL 2 (`Ubuntu-24.04`)**:

1. Download the latest Windows x64 zip from [`LJMStark/Colab-Tools/releases/latest`](https://github.com/LJMStark/Colab-Tools/releases/latest) and extract it into `E:\comfui\Colab-Tools\`.
2. Run `scripts/wsl_setup/01_安装WSL2引擎_右键管理员运行.bat` as Administrator to install/upgrade the WSL 2 engine (`wsl --install --no-distribution --web-download`). Reboot if prompted.
3. Install `Ubuntu-24.04` directly onto `E:\` to save `C:\` disk space:
   ```powershell
   New-Item -ItemType Directory -Force -Path E:\comfui\Colab-Tools\wsl-ubuntu-24.04
   wsl --install Ubuntu-24.04 --location E:\comfui\Colab-Tools\wsl-ubuntu-24.04 --no-launch
   ```
4. Install `uv` and `google-colab-cli` inside `Ubuntu-24.04`:
   ```powershell
   wsl -d Ubuntu-24.04 -- sh -c "curl -LsSf https://astral.sh/uv/install.sh | sh"
   wsl -d Ubuntu-24.04 -- /root/.local/bin/uv tool install --upgrade google-colab-cli
   wsl -d Ubuntu-24.04 -- ln -sf /root/.local/bin/uv /usr/local/bin/uv
   wsl -d Ubuntu-24.04 -- ln -sf /root/.local/bin/colab /usr/local/bin/colab
   ```
5. **Critical Windows 11 + WSL 2 Fixes Verified in Production**:
   - **`ERROR_VIRTDISK_PROVIDER_NOT_FOUND`**: If system optimizers disabled `ROOT\VDRVROOT\0000`, `ROOT\VID\0000`, `ROOT\COMPOSITEBUS\0000`, `ROOT\UMBUS\0000`, or `ROOT\NDISVIRTUALBUS\0000` (`CSConfigFlags = 1`), enable them in Device Manager under *System devices* or run `scripts/wsl_setup/02_修复虚拟磁盘与虚拟化设备_右键管理员运行.bat` as Administrator.
   - **WSL OOBE Cold-Start Hang**: When installed with `--no-launch`, clear `RunOOBE` to `0` under `HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss\<GUID>` and run `wsl --terminate Ubuntu-24.04`.
   - **`filelock 4.4.2` `PermissionError` on `/mnt/c` (`chmod 0700` failure)**: Add POSIX metadata mount support to `/etc/wsl.conf` inside `Ubuntu-24.04` (BOM-free ASCII), then run `wsl --terminate Ubuntu-24.04`:
     ```ini
     [boot]
     systemd=true

     [automount]
     options = "metadata"
     ```

---

### Phase 3: Persistent Google Drive Model Vault (Cloud-to-Cloud Fast Pull)

Since Colab VMs are ephemeral, store all models and workflows in `Google Drive/ColabTools/`:
- Upload `notebooks/00_一键云端下载推荐模型到Drive.ipynb` to `Google Drive/ColabTools/`.
- Open it in Google Colab, switch Runtime Type to **CPU** (saves GPU compute units!), select the model bundles you want, and click **Run All**.
- It pulls all 13 open HuggingFace checkpoints (~77.5 GB) via `aria2c` (16 parallel connections, resume & size verification) directly into `MyDrive/ColabTools/models/...`.
- Remember to select **Runtime -> Disconnect and delete runtime** when finished.

---

### Phase 4: 7 Categorized ComfyUI Workflows Included

Copy `workflows/*.json` into both your local `E:\comfui\user\default\workflows\` and `Google Drive/ColabTools/workflows/`. Every workflow includes an embedded header `MarkdownNote` card documenting its exact use case, recommended GPU, and required model files:

| # | Workflow | Use Case | Recommended GPU | Models Used |
| --- | --- | --- | --- | --- |
| 01 | `01_短视频_LTX2.3_文生视频.json` | Text-to-Video short clips, fluid camera motion | Colab L4 / A100 | LTX-2.3 22B dev fp8 + Distilled LoRA + Spatial Upscaler x2 + Gemma 3 12B fp4 + LoRA |
| 02 | `02_短视频与科普_LTX2.3_图生视频.json` | Image-to-Video animation from diagrams or keyframes | Colab L4 / A100 | Same 5-file LTX-2.3 bundle |
| 03 | `03_科普生图_Qwen2.1Turbo_文生图与中文排版.json` | Science diagrams, keyframes, accurate Chinese typography | Colab L4 / A100 | Qwen-Image-2.1 Turbo int8 + Qwen3-VL 8B + PE T2I + VAE |
| 04 | `04_科普修图_Qwen2.1Turbo_图像编辑与一致性修改.json` | Consistent image editing, relabeling, local fixes | Colab L4 / A100 | Qwen-Image-2.1 Turbo int8 + Qwen3-VL 8B + PE I2I + VAE |
| 05 | `05_视频超分_SeedVR2_3B_低清AI视频重建.json` | Diffusion detail reconstruction for blurry 480p/720p AI clips | Colab L4 / A100 | SeedVR2 3B int8 + EMA VAE fp16 |
| 06 | `06_图片超分_SeedVR2_3B_高清细节重建.json` | High-fidelity diffusion image upscaling | Colab L4 | SeedVR2 3B int8 + EMA VAE fp16 |
| 07 | `07_视频超分_NMKD_Siax_本地4K锐化.json` | Zero-cost crisp 1080p/2K -> 4K 60fps upscaling | Local RTX 3060 6GB | `4x_NMKD-Siax_200k.pth` |

---

## Credits

- [Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI) · [ComfyUI-VideoHelperSuite](https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite) · [ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes)
- [googlecolab/google-colab-cli](https://github.com/googlecolab/google-colab-cli) · [LJMStark/Colab-Tools](https://github.com/LJMStark/Colab-Tools)
- Open-weights creators: Lightricks, Qwen / Comfy-Org, SeedVR2, Nmkd

*Once again: Google ecosystem is awesome! Proud Google believer — Hakimi!*
