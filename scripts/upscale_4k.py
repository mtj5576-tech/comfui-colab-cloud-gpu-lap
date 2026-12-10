import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from tqdm import tqdm

COMFY_ROOT = Path(__file__).resolve().parent
if str(COMFY_ROOT) not in sys.path:
    sys.path.insert(0, str(COMFY_ROOT))

import comfy.utils
from spandrel import ImageModelDescriptor, ModelLoader

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".flv", ".m4v", ".ts"}
DEFAULT_MODEL = COMFY_ROOT / "models" / "upscale_models" / "4x_NMKD-Siax_200k.pth"


def find_ffmpeg_tools() -> tuple[str, str]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg and ffprobe:
        return ffmpeg, ffprobe
    try:
        import imageio_ffmpeg

        ffmpeg_fallback = imageio_ffmpeg.get_ffmpeg_exe()
        ffmpeg = ffmpeg or ffmpeg_fallback
        if not ffprobe:
            probe_candidate = str(Path(ffmpeg).with_name("ffprobe.exe"))
            if os.path.exists(probe_candidate):
                ffprobe = probe_candidate
    except Exception:
        pass
    if not ffmpeg:
        raise FileNotFoundError("未找到 ffmpeg，请确认系统 PATH 或虚拟环境已安装 ffmpeg。")
    return ffmpeg, ffprobe or ""


def calc_target_size_by_pixels(width: int, height: int, target_pixels: int, divisible_by: int = 2) -> tuple[int, int]:
    aspect = width / height
    new_h = math.sqrt(target_pixels / aspect)
    new_w = math.sqrt(target_pixels * aspect)
    w = max(divisible_by, int(round(new_w / divisible_by)) * divisible_by)
    h = max(divisible_by, int(round(new_h / divisible_by)) * divisible_by)
    return w, h


def load_upscaler(model_path: Path, device: torch.device, use_fp16: bool) -> ImageModelDescriptor:
    if not model_path.exists():
        raise FileNotFoundError(f"未找到超分模型文件: {model_path}")
    model = ModelLoader().load_from_file(str(model_path)).eval()
    if not isinstance(model, ImageModelDescriptor):
        raise RuntimeError(f"模型不是单帧图像超分模型: {model_path}")
    model = model.to(device)
    if use_fp16 and device.type == "cuda":
        model = model.half()
    return model


@torch.inference_mode()
def upscale_batch(
    batch_nhwc_uint8: np.ndarray,
    model: ImageModelDescriptor,
    device: torch.device,
    use_fp16: bool,
    pre_size: tuple[int, int] | None,
    post_size: tuple[int, int] | None,
    tile_size: int = 512,
    overlap: int = 32,
) -> np.ndarray:
    t = torch.from_numpy(batch_nhwc_uint8).to(device=device, non_blocking=True)
    t = t.permute(0, 3, 1, 2).contiguous()  # NCHW
    dtype = torch.float16 if (use_fp16 and device.type == "cuda") else torch.float32
    t = t.to(dtype=dtype).div_(255.0)

    if pre_size is not None and (t.shape[3], t.shape[2]) != pre_size:
        t = F.interpolate(
            t.float(),
            size=(pre_size[1], pre_size[0]),
            mode="bicubic",
            align_corners=False,
            antialias=True,
        ).clamp_(0.0, 1.0).to(dtype=dtype)

    current_tile = tile_size
    while True:
        try:
            out = comfy.utils.tiled_scale(
                t,
                lambda x: model(x.to(dtype=dtype)),
                tile_x=current_tile,
                tile_y=current_tile,
                overlap=overlap,
                upscale_amount=model.scale,
                output_device=device,
            )
            break
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            current_tile //= 2
            if current_tile < 128:
                raise

    out = out.float().clamp_(0.0, 1.0)
    if post_size is not None and (out.shape[3], out.shape[2]) != post_size:
        out = F.interpolate(
            out,
            size=(post_size[1], post_size[0]),
            mode="bicubic",
            align_corners=False,
            antialias=True,
        ).clamp_(0.0, 1.0)

    out_uint8 = out.mul_(255.0).add_(0.5).clamp_(0.0, 255.0).to(torch.uint8)
    return out_uint8.permute(0, 2, 3, 1).contiguous().cpu().numpy()


def probe_video(ffprobe: str, video_path: Path) -> dict:
    if not ffprobe:
        import cv2

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"无法打开视频: {video_path}")
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        return {"width": w, "height": h, "fps_str": f"{fps:.3f}", "nb_frames": total, "has_audio": False}

    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_streams",
        "-of",
        "json",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    info = json.loads(res.stdout)
    streams = info.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if v_stream is None:
        raise RuntimeError(f"未检测到视频流: {video_path}")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)

    fps_str = v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "30/1"
    if fps_str == "0/0":
        fps_str = v_stream.get("r_frame_rate") or "30/1"

    nb_frames = int(v_stream.get("nb_frames") or 0)
    if nb_frames == 0:
        duration = float(v_stream.get("duration") or 0.0)
        if "/" in fps_str:
            num, den = fps_str.split("/")
            fps_val = float(num) / float(den) if float(den) else 30.0
        else:
            fps_val = float(fps_str)
        nb_frames = int(round(duration * fps_val))

    return {
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
        "fps_str": fps_str,
        "nb_frames": nb_frames,
        "has_audio": has_audio,
    }


def resolve_sizes(width: int, height: int, scale: int, mode: str, cap_4k: bool) -> tuple[tuple[int, int] | None, tuple[int, int]]:
    pixels_720p = 1280 * 720
    pixels_4k = 3840 * 2160

    pre_size = None
    work_w, work_h = width, height
    if mode == "balanced" and (width * height) > pixels_720p:
        pre_size = calc_target_size_by_pixels(width, height, pixels_720p, divisible_by=2)
        work_w, work_h = pre_size

    up_w, up_h = work_w * scale, work_h * scale
    if cap_4k and (up_w * up_h) > pixels_4k:
        post_size = calc_target_size_by_pixels(up_w, up_h, pixels_4k, divisible_by=2)
    else:
        post_size = (up_w - (up_w % 2), up_h - (up_h % 2))
    return pre_size, post_size


def process_image(
    input_path: Path,
    output_path: Path,
    model: ImageModelDescriptor,
    device: torch.device,
    use_fp16: bool,
    mode: str,
    cap_4k: bool,
    tile_size: int,
) -> None:
    img = Image.open(input_path).convert("RGB")
    arr = np.array(img, dtype=np.uint8)[None, ...]
    h, w = arr.shape[1], arr.shape[2]
    pre_size, post_size = resolve_sizes(w, h, model.scale, mode, cap_4k)
    print(f"[图片] {input_path.name}: {w}x{h} -> 输出 {post_size[0]}x{post_size[1]} (模式: {mode})")
    out = upscale_batch(arr, model, device, use_fp16, pre_size, post_size, tile_size=tile_size)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out[0]).save(output_path)
    print(f"[完成] 已保存: {output_path}")


def process_video(
    input_path: Path,
    output_path: Path,
    model: ImageModelDescriptor,
    device: torch.device,
    use_fp16: bool,
    mode: str,
    cap_4k: bool,
    batch_size: int,
    tile_size: int,
    crf: int,
    preset: str,
    use_nvenc: bool,
    max_frames: int,
) -> None:
    ffmpeg, ffprobe = find_ffmpeg_tools()
    meta = probe_video(ffprobe, input_path)
    src_w, src_h = meta["width"], meta["height"]
    fps_str = meta["fps_str"]
    total_frames = meta["nb_frames"]
    if max_frames > 0 and total_frames > 0:
        total_frames = min(total_frames, max_frames)

    pre_size, post_size = resolve_sizes(src_w, src_h, model.scale, mode, cap_4k)
    out_w, out_h = post_size

    print(
        f"[视频] {input_path.name}: {src_w}x{src_h} @ {fps_str} fps, "
        f"预处理={pre_size or '原尺寸'}, 输出={out_w}x{out_h}, 批大小={batch_size}, 模式={mode}"
    )

    dec_cmd = [ffmpeg, "-v", "error", "-i", str(input_path)]
    if max_frames > 0:
        dec_cmd += ["-frames:v", str(max_frames)]
    dec_cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    enc_cmd = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{out_w}x{out_h}",
        "-r",
        fps_str,
        "-i",
        "-",
    ]
    if meta["has_audio"]:
        enc_cmd += ["-i", str(input_path), "-map", "0:v:0", "-map", "1:a:0"]
    else:
        enc_cmd += ["-map", "0:v:0"]

    if use_nvenc:
        enc_cmd += ["-c:v", "h264_nvenc", "-cq", str(crf), "-preset", "p5"]
    else:
        enc_cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", preset]

    enc_cmd += [
        "-pix_fmt",
        "yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-movflags",
        "+faststart",
    ]
    if meta["has_audio"]:
        enc_cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    enc_cmd += [str(output_path)]

    frame_bytes = src_w * src_h * 3
    t0 = time.time()
    dec_proc = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    enc_proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    processed = 0
    try:
        pbar = tqdm(total=total_frames or None, unit="帧", desc="4K超分中")
        while True:
            frames = []
            for _ in range(batch_size):
                raw = dec_proc.stdout.read(frame_bytes)
                if not raw or len(raw) < frame_bytes:
                    break
                frames.append(np.frombuffer(raw, dtype=np.uint8).reshape(src_h, src_w, 3))
            if not frames:
                break
            batch_arr = np.stack(frames, axis=0)
            up_arr = upscale_batch(
                batch_arr,
                model,
                device,
                use_fp16=use_fp16,
                pre_size=pre_size,
                post_size=post_size,
                tile_size=tile_size,
            )
            enc_proc.stdin.write(up_arr.tobytes())
            processed += len(frames)
            pbar.update(len(frames))
        pbar.close()
    finally:
        if dec_proc.stdout:
            dec_proc.stdout.close()
        if enc_proc.stdin:
            enc_proc.stdin.close()

    dec_err = dec_proc.stderr.read().decode("utf-8", errors="replace")
    enc_err = enc_proc.stderr.read().decode("utf-8", errors="replace")
    dec_rc = dec_proc.wait()
    enc_rc = enc_proc.wait()
    if dec_rc != 0:
        raise RuntimeError(f"ffmpeg 解码失败 (code {dec_rc}): {dec_err}")
    if enc_rc != 0:
        raise RuntimeError(f"ffmpeg 编码失败 (code {enc_rc}): {enc_err}")

    elapsed = time.time() - t0
    print(f"[完成] 共处理 {processed} 帧，耗时 {elapsed:.1f} 秒，输出: {output_path}")


def default_output_path(input_path: Path, is_video: bool) -> Path:
    suffix = ".mp4" if is_video else input_path.suffix
    return input_path.with_name(f"{input_path.stem}_4K{suffix}")


def main() -> None:
    parser = argparse.ArgumentParser(description="基于 4x_NMKD-Siax_200k.pth 的本地 4K 超分脚本")
    parser.add_argument("inputs", nargs="+", help="输入视频或图片路径，支持多个文件")
    parser.add_argument("-o", "--output", help="指定单个输出文件路径")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="超分模型路径")
    parser.add_argument(
        "--mode",
        choices=["balanced", "native"],
        default="balanced",
        help="balanced: 超过720p先等比预缩放再4倍超分缩回4K; native: 原分辨率直接4倍超分",
    )
    parser.add_argument("--no-cap-4k", action="store_true", help="不限制输出上限为 4K，保留完整 4 倍尺寸")
    parser.add_argument("--batch-size", type=int, default=4, help="每批处理帧数，默认 4 适合 6GB 显存")
    parser.add_argument("--tile-size", type=int, default=512, help="显存分块大小，默认 512")
    parser.add_argument("--crf", type=int, default=15, help="H.264 质量参数，越小画质越高，默认 15")
    parser.add_argument("--preset", default="medium", help="libx264 编码预设，默认 medium")
    parser.add_argument("--nvenc", action="store_true", help="使用 NVIDIA NVENC 硬件编码")
    parser.add_argument("--fp32", action="store_true", help="强制使用 FP32 精度（默认 CUDA 下使用 FP16）")
    parser.add_argument("--max-frames", type=int, default=0, help="仅处理前 N 帧用于快速测试，0 表示全部")
    args = parser.parse_args()

    if args.output and len(args.inputs) > 1:
        raise ValueError("指定 --output 时只能传入单个输入文件")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_fp16 = (not args.fp32) and (device.type == "cuda")
    print(f"[设备] {torch.cuda.get_device_name(0) if device.type == 'cuda' else 'CPU'} | 精度={'FP16' if use_fp16 else 'FP32'}")

    model = load_upscaler(args.model, device, use_fp16)

    for raw_in in args.inputs:
        in_path = Path(raw_in.strip('"'))
        if not in_path.exists():
            print(f"[跳过] 文件不存在: {in_path}")
            continue
        ext = in_path.suffix.lower()
        if ext in IMAGE_EXTS:
            out_path = Path(args.output) if args.output else default_output_path(in_path, is_video=False)
            process_image(in_path, out_path, model, device, use_fp16, args.mode, not args.no_cap_4k, args.tile_size)
        elif ext in VIDEO_EXTS:
            out_path = Path(args.output) if args.output else default_output_path(in_path, is_video=True)
            process_video(
                in_path,
                out_path,
                model,
                device,
                use_fp16,
                args.mode,
                not args.no_cap_4k,
                args.batch_size,
                args.tile_size,
                args.crf,
                args.preset,
                args.nvenc,
                args.max_frames,
            )
        else:
            print(f"[跳过] 不支持的文件格式: {in_path}")


if __name__ == "__main__":
    main()
