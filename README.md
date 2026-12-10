# 开发 Google Pro 会员应用可能 | Exploring Google AI Pro Possibilities

[简体中文](README.md) · [English](README.en.md)

> **中文简介**：这是一套把 **Google AI Pro 会员（Colab 云端 GPU 点数 + Google One / Drive 大容量云盘）** 与 **本地消费级显卡（如 RTX 3060 6GB）** 榨干的实战开源方案：用 **ComfyUI + 本地 4K 超分模型（4x_NMKD-Siax_200k）** 承接免费锐化与后期，用 **Google Colab + Colab Tools 桌面客户端 + Google Drive 持久化模型仓库** 承接云端高显存（L4 / A100）短视频生成、科普中文排版生图与 AI 扩散重建超分，并附带 7 套按场景分好类、画布自带中文说明卡片的 ComfyUI 开箱工作流与全部实战避坑脚本。
>
> **顺带一提谷歌全家桶真好用！我是谷歌的信徒，哈基米！**
>
> **English Summary**: A practical, end-to-end hybrid AI production stack unlocking the full potential of **Google AI Pro (Google Colab Compute Units + Google One / Google Drive persistent storage)** paired with a **local consumer GPU (e.g., RTX 3060 6GB)**. Run zero-cost local 4K video/image upscaling (`4x_NMKD-Siax_200k`) via ComfyUI and Python scripts, while dispatching heavy cloud workloads (LTX-2.3 video generation, Qwen-Image-2.1 Turbo diagrams & editing, SeedVR2 3B int8 diffusion upscaling) to Google Colab L4/A100 GPUs through `google-colab-cli` and `Colab Tools`, backed by a persistent Google Drive model vault and 7 ready-to-run ComfyUI workflows.
>
> *By the way, the Google ecosystem is awesome! Proud Google believer — Hakimi!*

---

## 1. 整体架构与算力分工 | Architecture Overview

```mermaid
flowchart LR
    subgraph Local["本地工作站 (RTX 3060 6GB / Windows 11)"]
        LComfy["本地 ComfyUI<br/>(VHS + KJNodes + 4x_NMKD-Siax_200k)"]
        LScript["一键 4K 超分脚本<br/>(upscale_4k.py / FP16 分块流式)"]
        ColabApp["Colab Tools 桌面客户端<br/>(基于 WSL 2 + google-colab-cli)"]
    end

    subgraph Cloud["Google 全家桶云端算力与存储"]
        Drive["Google One / Google Drive<br/>ColabTools/models & workflows & outputs"]
        ColabCPU["Colab CPU 实例<br/>(运行 00_一键云端下载推荐模型到Drive.ipynb)"]
        ColabGPU["Colab GPU 实例 (L4 / A100)<br/>云端 ComfyUI + extra_model_paths 直挂"]
    end

    ColabApp -- "SSH 加密隧道 / GPU 队列 / 空闲自动关机" --> ColabGPU
    ColabCPU -- "机房千兆 aria2 16线程拉取 HuggingFace 权重" --> Drive
    Drive <-- "持久化零拷贝直挂模型 & 自动备份成片" --> ColabGPU
    Drive -- "下载 720p/1080p 成片" --> LScript
    Drive -- "双向同步工作流" --> LComfy
```

**核心省点数策略（把每一点 CU 花在刀刃上）：**
- **云端 Colab Pro（L4 24GB / A100 40GB-80GB）**：专攻本地 6GB 显存跑不动的大模型——LTX-2.3 视频生成、MiniMax H3 音画同步、Qwen-Image-2.1 科普生图与中文文字排版、SeedVR2 3B 糊片扩散重建。
- **Google Drive（Google One 大容量云盘）**：永久存放 13 个主流权重与 7 套工作流，避免 Colab 临时虚拟机释放后清空文件；开机通过 `extra_model_paths.yaml` 自动直挂，立即可用。
- **本地 RTX 3060 6GB**：免费承接日常 1080p/2K → 4K 60 帧锐化超分（无油画感）、素材剪辑封装和工作流连线调试，零云端成本。

---

## 2. 仓库目录结构 | Repository Structure

```text
comfui-colab-cloud-gpu-lap/
├── README.md                                          # 详细中文部署与使用指南（含双语简介）
├── README.en.md                                       # Complete English Guide
├── notebooks/
│   └── 00_一键云端下载推荐模型到Drive.ipynb             # Colab 一键高速拉取 13 个官方公开模型到 Drive
├── scripts/
│   ├── start_comfyui.bat                              # 本地 ComfyUI + Manager 启动脚本
│   ├── upscale_4k.py                                  # 本地 6GB 显存 FP16 流式 4K 视频/图片超分脚本
│   ├── 一键4K超分.bat                                  # Windows 拖拽即跑的 4K 超分快捷批处理
│   └── wsl_setup/
│       ├── 01_安装WSL2引擎_右键管理员运行.bat           # 升级到最新版 WSL 2 核心引擎
│       └── 02_修复虚拟磁盘与虚拟化设备_右键管理员运行.bat  # 修复系统虚拟化/虚拟磁盘设备被禁用问题
└── workflows/
    ├── 01_短视频_LTX2.3_文生视频.json
    ├── 02_短视频与科普_LTX2.3_图生视频.json
    ├── 03_科普生图_Qwen2.1Turbo_文生图与中文排版.json
    ├── 04_科普修图_Qwen2.1Turbo_图像编辑与一致性修改.json
    ├── 05_视频超分_SeedVR2_3B_低清AI视频重建.json
    ├── 06_图片超分_SeedVR2_3B_高清细节重建.json
    └── 07_视频超分_NMKD_Siax_本地4K锐化.json
```

---

## 3. 第一阶段：本地 ComfyUI + 4K 超分模型部署

本方案以 Windows 11 + NVIDIA GPU（实测 RTX 3060 Laptop 6GB 显存 + 16GB 内存）部署到非系统盘 `E:\comfui` 为例，避免挤压 C 盘空间。

### 3.1 克隆 ComfyUI 与核心自定义节点

```powershell
# 1. 克隆 ComfyUI 主仓库
git clone --depth 1 https://github.com/Comfy-Org/ComfyUI.git E:\comfui

# 2. 克隆视频与辅助插件
git clone --depth 1 https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git E:\comfui\custom_nodes\ComfyUI-VideoHelperSuite
git clone --depth 1 https://github.com/kijai/ComfyUI-KJNodes.git E:\comfui\custom_nodes\ComfyUI-KJNodes
```

### 3.2 创建 Python 3.12 虚拟环境并安装 PyTorch CUDA 13.0 与依赖

推荐使用 `uv` 创建隔离虚拟环境（如无 `uv`，可用标准 `python -m venv` 与 `pip` 替代）：

```powershell
# 1. 创建 Python 3.12 虚拟环境
uv venv --python 3.12 E:\comfui\.venv --seed

# 2. 安装官方推荐的 NVIDIA PyTorch CUDA 13.0
uv pip install --python E:\comfui\.venv\Scripts\python.exe torch torchvision torchaudio --extra-index-url https://download.pytorch.org/whl/cu130

# 3. 一次性安装 ComfyUI 核心依赖、ComfyUI-Manager v4 以及 VHS / KJNodes 依赖
uv pip install --python E:\comfui\.venv\Scripts\python.exe `
  -r E:\comfui\requirements.txt `
  -r E:\comfui\manager_requirements.txt `
  -r E:\comfui\custom_nodes\ComfyUI-VideoHelperSuite\requirements.txt `
  -r E:\comfui\custom_nodes\ComfyUI-KJNodes\requirements.txt
```

### 3.3 下载 4K 超分模型 `4x_NMKD-Siax_200k.pth`

`4x_NMKD-Siax_200k.pth`（63.8 MB，ESRGAN 4x 架构）以细节自然、极低油画感著称：

```powershell
New-Item -ItemType Directory -Force -Path E:\comfui\models\upscale_models | Out-Null
curl.exe -L --fail -o E:\comfui\models\upscale_models\4x_NMKD-Siax_200k.pth `
  "https://huggingface.co/gemasai/4x_NMKD-Siax_200k/resolve/main/4x_NMKD-Siax_200k.pth"
```

### 3.4 放入启动脚本与本地一键 4K 超分脚本

将本仓库 `scripts/` 下的 `start_comfyui.bat`、`upscale_4k.py`、`一键4K超分.bat` 复制到 `E:\comfui\`：
- **图形界面方式**：双击 `start_comfyui.bat`（自动附加 `--enable-manager --auto-launch`），在左侧工作流栏打开 `07_视频超分_NMKD_Siax_本地4K锐化.json`。
  - 6GB 显存关键技巧：通过 `VHS_BatchManager` 将 `frames_per_batch` 设为 `8`，并将 2K 原片预缩放到 `1280` 宽再做 4 倍超分到 5K，最后用 `ImageResizeKJv2`（`lanczos_antiring` + `total_pixels`）超采样缩回标准 `3840x2160`，防止爆内存且边缘极其锐利。
  - 若处理无音轨视频，务必断开 `VHS_LoadVideo` 到 `VHS_VideoCombine` 的 `audio` 连线，否则 FFmpeg 提取空音轨会报错。
- **高速脚本方式（推荐，提速约 2 倍）**：直接将任意视频或图片拖到 `一键4K超分.bat` 上松手即可。`upscale_4k.py` 默认启用 CUDA **FP16 半精度推理 + 自动显存分块 + FFmpeg 管道流式读写**，实测 RTX 3060 6GB 处理 2K 60fps → 4K 60fps 约 4.8 秒/帧，自动保留原帧率与音轨。

---

## 4. 第二阶段：Windows 11 + Colab Tools + WSL 2 云端算力客户端配置

官方 [`googlecolab/google-colab-cli`](https://github.com/googlecolab/google-colab-cli) 目前仅支持 Linux 与 macOS，开源客户端 [`LJMStark/Colab-Tools`](https://github.com/LJMStark/Colab-Tools) 在 Windows 11 上通过 **WSL 2 + `Ubuntu-24.04`** 驱动官方 CLI，提供完整的 GPU 排队、加密 SSH 隧道、ComfyUI 一键部署、Google Drive 同步与空闲自动关机。

### 4.1 下载 Colab Tools 到同级目录

前往 [`LJMStark/Colab-Tools/releases/latest`](https://github.com/LJMStark/Colab-Tools/releases/latest) 下载 `Colab-Tools-*-Windows-x86_64.zip`，解压到 `E:\comfui\Colab-Tools\`。

### 4.2 安装新版 WSL 2 与 `Ubuntu-24.04`（直接装到 E 盘，零占 C 盘）

1. **升级到新版 WSL 2 核心引擎**：
   - Windows 11 早期自带的旧版 `wsl.exe` 列表中没有 `Ubuntu-24.04`。右键以管理员身份运行本仓库的 `scripts/wsl_setup/01_安装WSL2引擎_右键管理员运行.bat`，它会执行：
     ```bat
     wsl --install --no-distribution --web-download
     ```
   - 若提示重启，请重启电脑。
2. **将 `Ubuntu-24.04` 直接安装到 E 盘**（注意：`Colab Tools` 源码锁定识别名称必须精确为 `Ubuntu-24.04`）：
   ```powershell
   New-Item -ItemType Directory -Force -Path E:\comfui\Colab-Tools\wsl-ubuntu-24.04
   wsl --install Ubuntu-24.04 --location E:\comfui\Colab-Tools\wsl-ubuntu-24.04 --no-launch
   ```
3. **在 `Ubuntu-24.04` 中安装 `uv` 与官方 `google-colab-cli`**：
   ```powershell
   wsl -d Ubuntu-24.04 -- sh -c "curl -LsSf https://astral.sh/uv/install.sh | sh"
   wsl -d Ubuntu-24.04 -- /root/.local/bin/uv tool install --upgrade google-colab-cli
   wsl -d Ubuntu-24.04 -- ln -sf /root/.local/bin/uv /usr/local/bin/uv
   wsl -d Ubuntu-24.04 -- ln -sf /root/.local/bin/colab /usr/local/bin/colab
   wsl -d Ubuntu-24.04 -- colab version
   ```

### 4.3 实战避坑大全（强烈建议收藏，全部真实踩过！）

| 踩坑现象 / 报错信息 | 真正根因 | 彻底修复方法 |
| --- | --- | --- |
| `无效的分发名称：'Ubuntu-24.04'` | 系统为旧版内置 `wsl.exe`，未收录 24.04 | 先执行 `wsl --install --no-distribution --web-download` 升级到 WSL 2.x/3.x |
| `ERROR_VIRTDISK_PROVIDER_NOT_FOUND`（无法创建 `ext4.vhdx`） | 系统优化软件在设备管理器/注册表禁用了 `ROOT\VDRVROOT\0000`、`ROOT\VID\0000`、`ROOT\NDISVIRTUALBUS\0000` 等（`CSConfigFlags = 1`） | 在设备管理器「系统设备」中右键启用这 5 项，或右键管理员运行 `scripts/wsl_setup/02_修复虚拟磁盘与虚拟化设备_右键管理员运行.bat` |
| 冷启动 WSL 卡在 `OOBE` 导致 Colab Tools 报错「开卡前无法确认云端运行中机器列表」 | 使用 `--no-launch` 安装后，注册表 `HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss\<GUID>` 中残留 `RunOOBE = 1` | 将该键值改为 `0` 并执行 `wsl --terminate Ubuntu-24.04`，或首次交互启动一次 Ubuntu 创建用户 |
| 点刷新余额无反应 / `colab sessions` 静默失败，`profiles` 下残留 `.filelock-*` 文件夹 | `google-colab-cli 0.8.1` 依赖的 `filelock 4.4.2` 会对 `/mnt/c` 下的锁目录执行 `chmod 0700` 校验；默认 DrvFs 不支持 POSIX 权限位，抛出 `PermissionError` | 在 `Ubuntu-24.04` 的 `/etc/wsl.conf` 中写入官方 `metadata` 挂载参数（见下方代码），然后 `wsl --terminate Ubuntu-24.04` 重启即彻底解决！ |

**修复 `filelock` 权限冲突的 `/etc/wsl.conf` 标准配置（必须无 UTF-8 BOM）：**

```ini
[boot]
systemd=true

[automount]
options = "metadata"
```

---

## 5. 第三阶段：Google One / Drive 持久化模型仓库与一键云端高速拉模

Google Colab 分配的虚拟机是临时的，释放后会清空 `/content` 中的文件。借助 Google One 会员的大容量 Google Drive（2 TB / 5 TB），把模型和工作流统一放在 Drive 的 `ColabTools/` 目录下即可实现永久复用：

```text
Google Drive/
└── ColabTools/
    ├── 00_一键云端下载推荐模型到Drive.ipynb   # 一键拉模笔记本
    ├── models/                               # 通过 extra_model_paths.yaml 零拷贝直挂进云端 ComfyUI
    │   ├── checkpoints/
    │   ├── diffusion_models/
    │   ├── text_encoders/
    │   ├── vae/
    │   ├── loras/
    │   ├── latent_upscale_models/
    │   └── upscale_models/
    ├── workflows/                            # 开机自动拷入云端 ComfyUI 并增量同步回 Drive
    └── outputs/                              # 云端成片自动备份目录
```

### 为什么不在本地下载几十 GB 模型再上传？

本方案选定的三大主力开源套件（共 13 个免密公开权重，合计约 **77.5 GB**）全部由 HuggingFace 官方/Comfy-Org 托管。直接把本仓库的 `notebooks/00_一键云端下载推荐模型到Drive.ipynb` 上传到你的 Google Drive 并在 Colab 中打开：

1. 在顶部菜单 `代码执行程序 -> 更改运行时类型` 中选择 **CPU**（下载不需要 GPU，省下宝贵的 GPU CU 点数！）。
2. 在表单勾选需要的模型套件（默认已勾选 4x_NMKD-Siax + SeedVR2 3B int8 + Qwen-Image-2.1 Turbo + LTX-2.3 核心套，共计 13 个文件；可选勾选 LTX-2.3 首尾帧专用模型）。
3. 点击 `代码执行程序 -> 全部运行` 并授权挂载 Google Drive。笔记本会使用 **Colab 机房千兆带宽 + `aria2c` 16 线程断点续传 + 文件大小严格校验**，先拉到高速本地盘再安全移动至 Drive，实测数分钟内全部校验入库。
4. 跑完第 2 格完整性校验后，务必点击 `代码执行程序 -> 断开连接并删除运行时` 停止计费！

---

## 6. 第四阶段：7 套分类 ComfyUI 工作流与模型对照表

将本仓库 `workflows/` 下的 7 个 JSON 同时放入：
- **本地 ComfyUI**：`E:\comfui\user\default\workflows\`
- **云端 Google Drive**：`MyDrive/ColabTools/workflows/`

每个工作流画布顶部都内嵌了绿色中文 `MarkdownNote` 说明卡片，标明了使用场景、推荐算力与对应模型：

| 编号 | 工作流文件 | 核心使用场景 | 推荐算力 | 使用模型（全部已验直链） |
| --- | --- | --- | --- | --- |
| 01 | `01_短视频_LTX2.3_文生视频.json` | 纯文字生成 AI 短视频、物理运镜空镜、创意转场 | 云端 L4 / A100 | `ltx-2.3-22b-dev-fp8`、`ltx_2.3_22b_distilled_1.1_lora`、`ltx-2.3-spatial-upscaler-x2-1.1`、`gemma_3_12B_it_fp4_mixed`、`gemma-3-12b-it-abliterated_lora` |
| 02 | `02_短视频与科普_LTX2.3_图生视频.json` | 将科普原理图、分镜关键帧或角色参考图转成流畅动态视频 | 云端 L4 / A100 | 同 01 号 LTX-2.3 全套 5 件 |
| 03 | `03_科普生图_Qwen2.1Turbo_文生图与中文排版.json` | 科普原理图、剖面示意图、带准确中文标题/标注配图与分镜原图 | 云端 L4 / A100 | `qwen_image_2.1_turbo_int8_convrot`、`qwen3vl_8b_int8_convrot`、`qwen3.5_9b_qwen_image_2.1_pe_t2i`、`qwen_image_2.1_vae_bf16` |
| 04 | `04_科普修图_Qwen2.1Turbo_图像编辑与一致性修改.json` | 对已有科普图/角色图改字、换背景、修局部且保持风格一致 | 云端 L4 / A100 | `qwen_image_2.1_turbo_int8_convrot`、`qwen3vl_8b_int8_convrot`、`qwen3.5_9b_qwen_image_2.1_pe_i2i`、`qwen_image_2.1_vae_bf16` |
| 05 | `05_视频超分_SeedVR2_3B_低清AI视频重建.json` | 拯救 480p/720p 模糊 AI 短视频，扩散重建发丝、皮肤与材质纹理 | 云端 L4 / A100 | `seedvr2_3b_int8_convrot`、`seedvr2_ema_vae_fp16` |
| 06 | `06_图片超分_SeedVR2_3B_高清细节重建.json` | 低清人像、科普封面图、压缩失真素材的高保真扩散重建放大 | 云端 L4 | `seedvr2_3b_int8_convrot`、`seedvr2_ema_vae_fp16` |
| 07 | `07_视频超分_NMKD_Siax_本地4K锐化.json` | 清晰 1080p/2K 成品短视频免费 4K 60 帧锐化放大，细节自然无油画感 | 本地 RTX 3060 免费跑（云端亦可用） | `4x_NMKD-Siax_200k.pth` |

> 此外，通过 **Colab Tools** 主页还可一键使用原生内置的 **MiniMax H3 / H3 Flash** 音画同步视频生成方案（工具自动管理底座与高速盘拷贝）。

---

## 7. Google AI Pro 点数与防烧点最佳实践

1. **为什么 Google AI Pro 有时在 Colab 里显示 CU 为 0？**
   - 免费试用期、学生免费认证、设备/运营商赠品及家庭组子成员通常不发放 Colab Compute Units，只有正式付费主账号（支持地区）享有月度点数（Google AI Pro 为每月 200 CU，独立 Colab Pro 为每月 100 CU）。若正式付费后仍显示 0，请访问 `https://colab.research.google.com/signup` 确认账号一致，并在 Colab 网页端「帮助 -> 发送反馈」或联系 Google One 客服刷新权益标记。
2. **警惕网页端孤儿 CPU 实例暗中扣费**：
   - 即使只是挂着空白 CPU 运行时，也会按约 `0.08 CU/h` 扣点。不用的网页端笔记本务必在 `代码执行程序 -> 管理会话 (Manage sessions)` 中全部点击「终止」。
3. **开启 Colab Tools 空闲自动关机**：
   - 保持 10 分钟空闲自动关机开启，出完片自动同步 Google Drive 后即刻释放 GPU 实例，绝不让 A100 过夜空转烧点数。

---

## 致谢 | Credits

- [Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI)
- [Kosinkadink/ComfyUI-VideoHelperSuite](https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite)
- [kijai/ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes)
- [googlecolab/google-colab-cli](https://github.com/googlecolab/google-colab-cli)
- [LJMStark/Colab-Tools](https://github.com/LJMStark/Colab-Tools)
- 模型开源社区：Lightricks (LTX-2.3)、Qwen / Comfy-Org (Qwen-Image-2.1)、SeedVR2、Nmkd (4x_NMKD-Siax_200k)

最后再说一遍：**谷歌全家桶真好用！我是谷歌的信徒，哈基米！**
