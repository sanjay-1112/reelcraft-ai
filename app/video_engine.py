import base64
import io
import math
import os
import subprocess
import tempfile
import time
import uuid
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont


def get_storage_root() -> Path:
    """Return a writable storage directory for uploads, renders, thumbnails, and sample videos."""
    workspace_storage = Path(__file__).resolve().parent.parent / "storage"
    try:
        workspace_storage.mkdir(parents=True, exist_ok=True)
        probe = workspace_storage / ".write_probe"
        probe.write_bytes(b"ok")
        probe.unlink(missing_ok=True)
        return workspace_storage
    except Exception:
        fallback = Path(tempfile.gettempdir()) / "smauto_social_insta_storage"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


STORAGE_ROOT = get_storage_root()
UPLOADS_DIR = STORAGE_ROOT / "uploads"
RENDERS_DIR = STORAGE_ROOT / "renders"
THUMBS_DIR = STORAGE_ROOT / "thumbnails"
SAMPLES_DIR = STORAGE_ROOT / "samples"
MUSIC_DIR = STORAGE_ROOT / "music"

for _d in (UPLOADS_DIR, RENDERS_DIR, THUMBS_DIR, SAMPLES_DIR, MUSIC_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def get_ffmpeg_binary() -> Optional[str]:
    """Return path to system ffmpeg or bundled ffmpeg binary from imageio-ffmpeg."""
    import shutil
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    # Also check anaconda3 / user site-packages for cached imageio_ffmpeg binary
    for candidate_dir in [
        Path.home() / "anaconda3" / "Lib" / "site-packages" / "imageio_ffmpeg" / "binaries",
        Path.home() / "AppData" / "Roaming" / "Python" / "Python313" / "site-packages" / "imageio_ffmpeg" / "binaries",
    ]:
        if candidate_dir.exists():
            for exe_file in candidate_dir.glob("ffmpeg*.exe"):
                return str(exe_file)
    return None


# Beautification presets crafted for Individual Creators, Singers & Small Businesses
BEAUTIFY_PRESETS: Dict[str, Dict[str, Any]] = {
    "concert_stage": {
        "id": "concert_stage",
        "name": "Stage & Vocal Spotlight",
        "best_for": "Singers, Musicians, Live Performers, Acoustic Covers, Bands",
        "brightness": 1.06,
        "contrast": 1.24,
        "saturation": 1.18,
        "sharpness": 1.35,
        "warmth": 15,
        "vignette": 0.30,
        "css_filter": "brightness(1.06) contrast(1.24) saturate(1.18) sepia(0.08)",
    },
    "creator_vlog": {
        "id": "creator_vlog",
        "name": "Clean Creator Aesthetic",
        "best_for": "Individual Content Creators, Vloggers, Influencers, Talking-Head Reels",
        "brightness": 1.10,
        "contrast": 1.12,
        "saturation": 1.16,
        "sharpness": 1.32,
        "warmth": 7,
        "vignette": 0.10,
        "css_filter": "brightness(1.10) contrast(1.12) saturate(1.16)",
    },
    "warm_glow": {
        "id": "warm_glow",
        "name": "Warm Artisan Glow",
        "best_for": "Cafes, Bakeries, Restaurants, Home Chefs, Handmade Crafts",
        "brightness": 1.08,
        "contrast": 1.12,
        "saturation": 1.22,
        "sharpness": 1.30,
        "warmth": 14,
        "vignette": 0.18,
        "css_filter": "brightness(1.08) contrast(1.12) saturate(1.22) sepia(0.08)",
    },
    "vibrant_pop": {
        "id": "vibrant_pop",
        "name": "Vibrant Street & Dance Pop",
        "best_for": "Dancers, Fitness Creators, Salons, Street Food, Events",
        "brightness": 1.09,
        "contrast": 1.16,
        "saturation": 1.35,
        "sharpness": 1.35,
        "warmth": 8,
        "vignette": 0.15,
        "css_filter": "brightness(1.09) contrast(1.16) saturate(1.35)",
    },
    "crisp_hd": {
        "id": "crisp_hd",
        "name": "Crisp Commercial HD",
        "best_for": "Educators, Tech Creators, Retail Products, Auto Detailing, Real Estate",
        "brightness": 1.06,
        "contrast": 1.18,
        "saturation": 1.14,
        "sharpness": 1.50,
        "warmth": 2,
        "vignette": 0.12,
        "css_filter": "brightness(1.06) contrast(1.18) saturate(1.14)",
    },
    "luxury_cinema": {
        "id": "luxury_cinema",
        "name": "Luxury Golden Cinema",
        "best_for": "Fashion Boutiques, Jewelry, Fine Dining, Visual Artists, Bridal",
        "brightness": 1.03,
        "contrast": 1.22,
        "saturation": 1.08,
        "sharpness": 1.25,
        "warmth": 18,
        "vignette": 0.28,
        "css_filter": "brightness(1.03) contrast(1.22) saturate(1.08) sepia(0.12)",
    },
    "fresh_natural": {
        "id": "fresh_natural",
        "name": "Fresh & Natural Daylight",
        "best_for": "Lifestyle Creators, Travel, Florists, Organic Stores, Pet Creators",
        "brightness": 1.12,
        "contrast": 1.08,
        "saturation": 1.18,
        "sharpness": 1.20,
        "warmth": 4,
        "vignette": 0.08,
        "css_filter": "brightness(1.12) contrast(1.08) saturate(1.18)",
    },
}


FANCY_TEXT_STYLES: Dict[str, Dict[str, Any]] = {
    "neon_script": {
        "id": "neon_script",
        "name": "✨ Neon Cursive Glow (Calligraphy Script)",
        "fonts": ["SCRIPTBL.TTF", "segoescb.ttf", "Gabriola.ttf", "Inkfree.ttf"],
        "text_color": (255, 255, 255, 255),
        "glow_color": (255, 45, 135, 235),
        "stroke_color": (120, 15, 75, 255),
        "bg_fill": (18, 10, 28, 155),
        "bg_outline": (255, 75, 165, 220),
        "scale": 0.068,
    },
    "gold_luxury": {
        "id": "gold_luxury",
        "name": "👑 Royal 3D Gold Serif (Vogue Editorial)",
        "fonts": ["georgiaz.ttf", "georgiab.ttf", "palai.ttf", "cambriaz.ttf"],
        "text_color": (255, 232, 145, 255),
        "glow_color": (195, 130, 28, 240),
        "stroke_color": (35, 22, 5, 255),
        "bg_fill": (15, 12, 10, 195),
        "bg_outline": (235, 190, 95, 240),
        "scale": 0.060,
    },
    "bollywood_filmy": {
        "id": "bollywood_filmy",
        "name": "🎬 Bollywood Filmy Poster (3D Cinema Gold & Crimson)",
        "fonts": ["Gabriola.ttf", "impact.ttf", "georgiab.ttf"],
        "text_color": (255, 238, 85, 255),
        "glow_color": (220, 25, 55, 245),
        "stroke_color": (95, 8, 22, 255),
        "bg_fill": (45, 8, 18, 200),
        "bg_outline": (255, 215, 65, 245),
        "scale": 0.072,
    },
    "cyber_pop": {
        "id": "cyber_pop",
        "name": "⚡ Viral Impact Neon Outline (Bold Poster)",
        "fonts": ["impact.ttf", "arialbd.ttf", "trebucbd.ttf"],
        "text_color": (56, 239, 125, 255),
        "glow_color": (139, 92, 246, 240),
        "stroke_color": (12, 10, 24, 255),
        "bg_fill": (14, 14, 24, 185),
        "bg_outline": (139, 92, 246, 235),
        "scale": 0.066,
    },
    "handwritten_aesthetic": {
        "id": "handwritten_aesthetic",
        "name": "✍️ Aesthetic Creator Handwritten (Journal Note)",
        "fonts": ["segoescb.ttf", "Inkfree.ttf", "segoeprb.ttf"],
        "text_color": (255, 248, 235, 255),
        "glow_color": (255, 165, 105, 200),
        "stroke_color": (40, 28, 18, 245),
        "bg_fill": (28, 22, 18, 165),
        "bg_outline": (255, 220, 185, 200),
        "scale": 0.058,
    },
    "pastel_bubble": {
        "id": "pastel_bubble",
        "name": "🌸 Pastel Boutique Ribbon (Soft Rose & Cream)",
        "fonts": ["comicbd.ttf", "Candarab.ttf", "segoeuib.ttf"],
        "text_color": (255, 255, 255, 255),
        "glow_color": (244, 114, 182, 235),
        "stroke_color": (157, 23, 77, 245),
        "bg_fill": (219, 39, 119, 210),
        "bg_outline": (255, 240, 248, 245),
        "scale": 0.058,
    },
    "minimal_typewriter": {
        "id": "minimal_typewriter",
        "name": "⌨️ Indie Cinema Typewriter (Retro Film Label)",
        "fonts": ["consolab.ttf", "consola.ttf", "courbd.ttf"],
        "text_color": (250, 245, 215, 255),
        "glow_color": (0, 0, 0, 240),
        "stroke_color": (0, 0, 0, 255),
        "bg_fill": (10, 10, 12, 225),
        "bg_outline": (250, 245, 215, 165),
        "scale": 0.050,
    },
}


_FONT_CACHE: Dict[Tuple[Any, ...], ImageFont.FreeTypeFont] = {}


def _load_fancy_font(style_id: str, size: int) -> ImageFont.FreeTypeFont:
    key = ("fancy", style_id, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    style = FANCY_TEXT_STYLES.get(style_id, FANCY_TEXT_STYLES["neon_script"])
    win_fonts = Path("C:/Windows/Fonts")
    for fname in style.get("fonts", []):
        p = win_fonts / fname
        if p.exists():
            try:
                f = ImageFont.truetype(str(p), size=size)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
    f = _load_font(size=size, bold=True)
    _FONT_CACHE[key] = f
    return f


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Load a clean TrueType font on Windows/Linux/macOS with fallback (cached)."""
    key = ("base", size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = (
        ["segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "tahomabd.ttf", "DejaVuSans-Bold.ttf"]
        if bold
        else ["segoeui.ttf", "arial.ttf", "calibri.ttf", "tahoma.ttf", "DejaVuSans.ttf"]
    )
    win_fonts = Path("C:/Windows/Fonts")
    for name in candidates:
        p = win_fonts / name
        if p.exists():
            try:
                f = ImageFont.truetype(str(p), size=size)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
        try:
            f = ImageFont.truetype(name, size=size)
            _FONT_CACHE[key] = f
            return f
        except Exception:
            pass
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def ensure_sample_videos() -> List[Dict[str, Any]]:
    """Generate 5 realistic sample videos across Singers, Individual Content Creators & Small Businesses."""
    samples_meta = [
        {
            "id": "sample_singer",
            "filename": "singer_acoustic_session.mp4",
            "title": "Indie Singer / Vocalist — Acoustic Studio Cover",
            "business_name": "Aria Vocals",
            "business_type": "🎤 Singer / Musician / Vocal Cover / Band",
            "category_id": "singer_musician",
            "theme": "singer",
            "description": "Unplugged vocal & acoustic guitar studio performance with stage spotlight ambiance.",
        },
        {
            "id": "sample_creator",
            "filename": "creator_daily_vlog.mp4",
            "title": "Individual Content Creator — Daily Vlog & Setup",
            "business_name": "Alex Creates",
            "business_type": "🤳 Individual Content Creator / Vlogger / Influencer",
            "category_id": "content_creator",
            "theme": "creator",
            "description": "Day-in-the-life creator setup tour, camera gear check, and behind-the-scenes storytime.",
        },
        {
            "id": "sample_cafe",
            "filename": "artisan_cafe_latte.mp4",
            "title": "Artisan Cafe & Bakery — Fresh Latte Pour",
            "business_name": "Sunrise Roasters Cafe",
            "business_type": "☕ Cafe / Bakery / Restaurant / Home Chef",
            "category_id": "cafe_food",
            "theme": "cafe",
            "description": "Barista pouring silky latte art with fresh baked croissants on a warm wooden counter.",
        },
        {
            "id": "sample_boutique",
            "filename": "boutique_summer_collection.mp4",
            "title": "Local Fashion Boutique — New Arrival Showcase",
            "business_name": "Velvet & Loom Studio",
            "business_type": "👗 Fashion Boutique / Jewelry / Apparel Brand",
            "category_id": "boutique_fashion",
            "theme": "boutique",
            "description": "Showcasing handcrafted linen outfits, fabric textures, and weekend collection details.",
        },
        {
            "id": "sample_salon",
            "filename": "glow_salon_makeover.mp4",
            "title": "Beauty & Hair Studio — Signature Glow Transformation",
            "business_name": "Lumina Hair & Beauty",
            "business_type": "💇‍♀️ Salon / Makeup Artist / Barber / Spa",
            "category_id": "salon_beauty",
            "theme": "salon",
            "description": "Behind-the-scenes styling transformation with glossy finish and client reveal.",
        },
    ]

    results = []
    for item in samples_meta:
        out_path = SAMPLES_DIR / item["filename"]
        webm_name = Path(item["filename"]).with_suffix(".webm").name
        webm_path = SAMPLES_DIR / webm_name
        if not out_path.exists() or out_path.stat().st_size < 1000 or not webm_path.exists():
            _synthesize_sample_video(out_path, item["theme"], item["business_name"], webm_path=webm_path)
        results.append(
            {
                **item,
                "path": str(out_path),
                "url": f"/media/samples/{webm_name}" if webm_path.exists() else f"/media/samples/{item['filename']}",
                "mp4_url": f"/media/samples/{item['filename']}",
            }
        )
    return results


def _synthesize_sample_video(
    out_path: Path,
    theme: str,
    business_name: str,
    webm_path: Optional[Path] = None,
) -> None:
    """Create a rich, realistic animated video clip simulating a raw phone/camera recording."""
    width, height = 640, 480
    fps = 20.0
    total_frames = 80  # 4.0 seconds

    writer = cv2.VideoWriter(
        str(out_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    writer_webm = (
        cv2.VideoWriter(
            str(webm_path),
            cv2.VideoWriter_fourcc(*"VP80"),
            fps,
            (width, height),
        )
        if webm_path
        else None
    )
    if not writer.isOpened():
        return

    font_title = _load_font(26, bold=True)
    font_sub = _load_font(17, bold=False)

    for idx in range(total_frames):
        t = idx / total_frames
        y_grid, x_grid = np.mgrid[0:height, 0:width]

        if theme == "singer":
            # Stage spotlight purple/amber acoustic studio vibe
            r = np.clip(45 + 115 * np.exp(-((x_grid - width * 0.5) ** 2 + (y_grid - height * 0.45) ** 2) / (2 * 160 ** 2)) + 20 * np.sin(t * 6.28), 0, 255)
            g = np.clip(25 + 65 * (1 - y_grid / height), 0, 255)
            b = np.clip(75 + 95 * (1 - y_grid / height) + 25 * np.cos(t * 6.28), 0, 255)
        elif theme == "creator":
            # Modern RGB creator desk & daylight aesthetic
            r = np.clip(75 + 95 * (x_grid / width) + 20 * np.sin(t * 6.28), 0, 255)
            g = np.clip(95 + 85 * (1 - y_grid / height), 0, 255)
            b = np.clip(135 + 85 * (y_grid / height) + 18 * np.cos(t * 6.28), 0, 255)
        elif theme == "cafe":
            r = np.clip(65 + 95 * (1 - y_grid / height) + 25 * np.sin(t * 6.28), 0, 255)
            g = np.clip(42 + 68 * (1 - y_grid / height) + 15 * np.cos(t * 6.28), 0, 255)
            b = np.clip(28 + 45 * (x_grid / width), 0, 255)
        elif theme == "boutique":
            r = np.clip(180 - 50 * (y_grid / height) + 20 * np.sin(t * 6.28), 0, 255)
            g = np.clip(135 - 30 * (x_grid / width) + 20 * np.cos(t * 6.28), 0, 255)
            b = np.clip(120 + 40 * (y_grid / height), 0, 255)
        else:
            r = np.clip(115 + 75 * (x_grid / width) + 20 * np.sin(t * 6.28), 0, 255)
            g = np.clip(65 + 55 * (1 - y_grid / height), 0, 255)
            b = np.clip(110 + 70 * (y_grid / height) + 20 * np.cos(t * 6.28), 0, 255)

        frame_rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)
        pil_img = Image.fromarray(frame_rgb)
        draw = ImageDraw.Draw(pil_img, "RGBA")

        cx = int(width * 0.5 + math.sin(t * math.pi * 2) * 36)
        cy = int(height * 0.52 + math.cos(t * math.pi * 2) * 16)

        for radius, alpha in [(145, 35), (110, 65), (78, 115)]:
            draw.ellipse(
                [cx - radius, cy - radius, cx + radius, cy + radius],
                fill=(255, 245, 225, alpha),
                outline=(255, 255, 255, alpha + 30),
                width=2,
            )

        if theme == "singer":
            # Studio condenser microphone + animated soundwave equalizer bars
            draw.rounded_rectangle([cx - 24, cy - 68, cx + 24, cy + 12], radius=22, fill=(235, 200, 145, 255), outline=(255, 255, 255, 255), width=3)
            draw.rectangle([cx - 5, cy + 12, cx + 5, cy + 85], fill=(210, 210, 220, 255))
            for bi in range(-5, 6):
                bx = cx + bi * 22
                bh = int(16 + 38 * abs(math.sin(t * math.pi * 4 + bi * 0.7)))
                draw.rounded_rectangle([bx - 6, cy + 95 - bh, bx + 6, cy + 95 + bh], radius=4, fill=(255, 115, 145, 230))
            scene_label = "RAW CLIP: Live Acoustic Vocal Session"
        elif theme == "creator":
            # Creator ring-light & vlog viewfinder frame
            draw.ellipse([cx - 76, cy - 76, cx + 76, cy + 76], outline=(255, 255, 255, 250), width=10)
            draw.rounded_rectangle([cx - 45, cy - 35, cx + 45, cy + 35], radius=12, fill=(30, 35, 48, 235), outline=(95, 225, 255, 255), width=3)
            scene_label = "RAW CLIP: Day-in-the-Life Creator Vlog"
        elif theme == "cafe":
            draw.ellipse([cx - 72, cy - 72, cx + 72, cy + 72], fill=(245, 238, 230, 255), outline=(210, 190, 170, 255), width=6)
            draw.ellipse([cx - 58, cy - 58, cx + 58, cy + 58], fill=(125, 76, 44, 255))
            art_r = int(22 + 18 * math.sin(t * math.pi))
            draw.ellipse([cx - art_r, cy - art_r, cx + art_r, cy + art_r], fill=(250, 242, 230, 240))
            scene_label = "RAW CLIP: Morning Espresso & Latte Art Pour"
        elif theme == "boutique":
            draw.rounded_rectangle([cx - 85, cy - 95, cx + 85, cy + 95], radius=22, fill=(252, 246, 240, 235), outline=(255, 255, 255, 255), width=3)
            draw.rounded_rectangle([cx - 65, cy - 70, cx + 65, cy + 25], radius=14, fill=(212, 132, 106, 255))
            scene_label = "RAW CLIP: Handcrafted Summer Linen Arrival"
        else:
            draw.rounded_rectangle([cx - 80, cy - 95, cx + 80, cy + 95], radius=40, fill=(45, 28, 52, 230), outline=(245, 195, 165, 255), width=4)
            glow_r = int(30 + 20 * math.sin(t * math.pi * 2))
            draw.ellipse([cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r], fill=(255, 210, 185, 210))
            scene_label = "RAW CLIP: Signature Silk & Shine Hair Makeover"

        draw.rounded_rectangle([18, 16, 410, 76], radius=10, fill=(15, 15, 20, 155))
        draw.text((30, 22), business_name, fill=(255, 255, 255, 245), font=font_title)
        draw.text((30, 52), scene_label, fill=(225, 215, 200, 220), font=font_sub)

        frame_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        writer.write(frame_bgr)
        if writer_webm is not None and writer_webm.isOpened():
            writer_webm.write(frame_bgr)

    writer.release()
    if writer_webm is not None:
        writer_webm.release()


def analyze_video_technical(video_path: str, num_sample_frames: int = 6) -> Dict[str, Any]:
    """Inspect the uploaded video using OpenCV and score frames for sharpness, lighting & color."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Could not open video file: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    if fps <= 1.0 or fps > 240.0:
        fps = 25.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480)
    duration = round(frame_count / fps, 2) if frame_count > 0 else 5.0

    indices = np.linspace(
        max(0, int(frame_count * 0.06)),
        max(0, int(frame_count * 0.92) - 1),
        num=min(num_sample_frames, max(1, frame_count)),
        dtype=int,
    )

    sampled_frames_b64: List[str] = []
    frame_metrics: List[Dict[str, Any]] = []

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame_bgr = cap.read()
        if not ok or frame_bgr is None:
            continue

        ts = round(float(idx) / fps, 2)
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)

        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(np.mean(gray))
        contrast = float(np.std(gray))
        saturation = float(np.mean(hsv[:, :, 1]))
        mean_b, mean_g, mean_r = [float(np.mean(frame_bgr[:, :, c])) for c in range(3)]

        exposure_penalty = abs(brightness - 135.0) * 0.35
        quality_score = round(sharpness * 0.55 + saturation * 0.45 + contrast * 0.6 - exposure_penalty, 2)

        scale = min(1.0, 512.0 / max(width, height))
        small_bgr = cv2.resize(frame_bgr, (max(1, int(width * scale)), max(1, int(height * scale))))
        ok_enc, buf = cv2.imencode(".jpg", small_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
        b64_jpg = base64.b64encode(buf.tobytes()).decode("ascii") if ok_enc else ""

        if b64_jpg:
            sampled_frames_b64.append(b64_jpg)

        frame_metrics.append(
            {
                "frame_index": int(idx),
                "timestamp": ts,
                "sharpness": round(sharpness, 1),
                "brightness": round(brightness, 1),
                "contrast": round(contrast, 1),
                "saturation": round(saturation, 1),
                "mean_rgb": [round(mean_r, 1), round(mean_g, 1), round(mean_b, 1)],
                "quality_score": quality_score,
            }
        )

    cap.release()

    if not frame_metrics:
        frame_metrics = [
            {
                "frame_index": 0,
                "timestamp": 0.5,
                "sharpness": 120.0,
                "brightness": 128.0,
                "contrast": 48.0,
                "saturation": 110.0,
                "mean_rgb": [140.0, 125.0, 110.0],
                "quality_score": 100.0,
            }
        ]

    ranked = sorted(frame_metrics, key=lambda x: x["quality_score"], reverse=True)
    best_timestamps = [r["timestamp"] for r in ranked[:3]]
    while len(best_timestamps) < 3:
        best_timestamps.append(round(duration * (0.25 * (len(best_timestamps) + 1)), 2))

    avg_brightness = float(np.mean([m["brightness"] for m in frame_metrics]))
    avg_contrast = float(np.mean([m["contrast"] for m in frame_metrics]))
    avg_saturation = float(np.mean([m["saturation"] for m in frame_metrics]))

    auto_brightness = 1.14 if avg_brightness < 105 else (0.96 if avg_brightness > 185 else 1.07)
    auto_contrast = 1.18 if avg_contrast < 45 else 1.12
    auto_saturation = 1.25 if avg_saturation < 95 else 1.16

    is_vertical = height > width
    aspect_label = "9:16 Vertical" if is_vertical else ("1:1 Square" if width == height else "16:9 / 4:3 Horizontal")

    # Keep full video from 0.0s up to max 60.0 seconds (Instagram Reel safe limit)
    trim_start = 0.0
    trim_end = round(min(duration, 60.0), 2)

    return {
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "frame_count": frame_count,
        "duration": duration,
        "is_vertical": is_vertical,
        "aspect_label": aspect_label,
        "avg_brightness": round(avg_brightness, 1),
        "avg_contrast": round(avg_contrast, 1),
        "avg_saturation": round(avg_saturation, 1),
        "auto_corrections": {
            "brightness": round(auto_brightness, 2),
            "contrast": round(auto_contrast, 2),
            "saturation": round(auto_saturation, 2),
        },
        "best_thumbnail_timestamps": best_timestamps,
        "recommended_trim": {"start": trim_start, "end": trim_end},
        "frame_metrics": frame_metrics,
        "sampled_frames_b64": sampled_frames_b64,
    }


def apply_beautify_frame(
    pil_img: Image.Image,
    preset_id: str = "warm_glow",
    custom_adjustments: Optional[Dict[str, float]] = None,
) -> Image.Image:
    """Apply lighting, color grading, warmth LUT, clarity sharpening, and subtle vignette to a frame."""
    preset = BEAUTIFY_PRESETS.get(preset_id, BEAUTIFY_PRESETS["warm_glow"]).copy()
    if custom_adjustments:
        preset.update({k: v for k, v in custom_adjustments.items() if v is not None})

    img = pil_img.convert("RGB")

    b_factor = float(preset.get("brightness", 1.08))
    if abs(b_factor - 1.0) > 0.01:
        img = ImageEnhance.Brightness(img).enhance(b_factor)

    c_factor = float(preset.get("contrast", 1.12))
    if abs(c_factor - 1.0) > 0.01:
        img = ImageEnhance.Contrast(img).enhance(c_factor)

    s_factor = float(preset.get("saturation", 1.20))
    if abs(s_factor - 1.0) > 0.01:
        img = ImageEnhance.Color(img).enhance(s_factor)

    sh_factor = float(preset.get("sharpness", 1.25))
    if abs(sh_factor - 1.0) > 0.01:
        img = ImageEnhance.Sharpness(img).enhance(sh_factor)

    warmth = float(preset.get("warmth", 10))
    vignette_strength = float(preset.get("vignette", 0.15))

    if abs(warmth) > 0.5 or vignette_strength > 0.01:
        arr = np.array(img, dtype=np.float32)
        if abs(warmth) > 0.5:
            arr[:, :, 0] = np.clip(arr[:, :, 0] + warmth, 0, 255)
            arr[:, :, 1] = np.clip(arr[:, :, 1] + warmth * 0.35, 0, 255)
            arr[:, :, 2] = np.clip(arr[:, :, 2] - warmth * 0.75, 0, 255)

        if vignette_strength > 0.01:
            h, w = arr.shape[:2]
            y, x = np.ogrid[:h, :w]
            cy, cx = h / 2.0, w / 2.0
            max_dist = math.sqrt(cx * cx + cy * cy)
            dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / max_dist
            mask = 1.0 - vignette_strength * (dist ** 2.2)
            arr *= mask[:, :, np.newaxis]

        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    return img


def format_frame_9x16(
    frame_bgr: np.ndarray,
    target_w: int = 540,
    target_h: int = 960,
    crop_mode: str = "smart_crop",
) -> Image.Image:
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    src_h, src_w = rgb.shape[:2]
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h

    pil_src = Image.fromarray(rgb)

    if crop_mode == "cinema_blur" and src_ratio > target_ratio * 1.05:
        bg = pil_src.resize((target_w, target_h), Image.Resampling.BILINEAR).filter(
            ImageFilter.GaussianBlur(radius=22)
        )
        bg = ImageEnhance.Brightness(bg).enhance(0.65)
        fg_w = target_w
        fg_h = max(1, int(fg_w / src_ratio))
        fg = pil_src.resize((fg_w, fg_h), Image.Resampling.LANCZOS)
        y_off = (target_h - fg_h) // 2
        bg.paste(fg, (0, y_off))
        return bg

    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        x_start = (src_w - new_w) // 2
        cropped = pil_src.crop((x_start, 0, x_start + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        y_start = (src_h - new_h) // 2
        cropped = pil_src.crop((0, y_start, src_w, y_start + new_h))

    return cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)


def _wrap_text(text: str, max_chars_per_line: int = 24) -> List[str]:
    words = text.strip().split()
    if not words:
        return []
    lines: List[str] = []
    current = words[0]
    for w in words[1:]:
        if len(current) + 1 + len(w) <= max_chars_per_line:
            current += " " + w
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines[:3]


def _draw_reel_overlays(
    pil_img: Image.Image,
    timestamp: float,
    hook_text: str,
    business_name: str,
    timed_captions: List[Dict[str, Any]],
    cta_badge: str = "",
    custom_overlay_text: str = "",
    fancy_text_style: str = "neon_script",
    fancy_text_position: str = "center",
) -> Image.Image:
    w, h = pil_img.size
    canvas = pil_img.convert("RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    font_hook = _load_font(int(w * 0.048), bold=True)
    font_caption = _load_font(int(w * 0.050), bold=True)
    font_badge = _load_font(int(w * 0.032), bold=True)

    if business_name:
        brand_label = f"✦ {business_name.upper()}"
        pill_w = min(w - 40, int(len(brand_label) * (w * 0.022) + 34))
        x0 = (w - pill_w) // 2
        y0 = int(h * 0.055)
        draw.rounded_rectangle(
            [x0, y0, x0 + pill_w, y0 + int(h * 0.042)],
            radius=20,
            fill=(15, 15, 22, 175),
            outline=(255, 215, 140, 210),
            width=2,
        )
        draw.text(
            (w // 2, y0 + int(h * 0.021)),
            brand_label,
            fill=(255, 240, 200, 255),
            font=font_badge,
            anchor="mm",
        )

    if hook_text and timestamp <= 4.2:
        lines = _wrap_text(hook_text, max_chars_per_line=22)
        line_h = int(h * 0.038)
        box_h = len(lines) * line_h + int(h * 0.032)
        box_w = int(w * 0.86)
        bx0 = (w - box_w) // 2
        by0 = int(h * 0.115)

        draw.rounded_rectangle(
            [bx0, by0, bx0 + box_w, by0 + box_h],
            radius=18,
            fill=(18, 16, 26, 215),
            outline=(255, 122, 89, 245),
            width=3,
        )
        for i, ln in enumerate(lines):
            ly = by0 + int(h * 0.020) + i * line_h + line_h // 2
            draw.text((w // 2, ly), ln, fill=(255, 255, 255, 255), font=font_hook, anchor="mm")

    # Custom Fancy Text Over Video Layer (Neon Cursive, Royal Gold Serif, Bollywood Filmy, etc.)
    if custom_overlay_text and custom_overlay_text.strip():
        st = FANCY_TEXT_STYLES.get(fancy_text_style, FANCY_TEXT_STYLES["neon_script"])
        f_size = max(24, int(w * float(st.get("scale", 0.064))))
        font_fancy = _load_fancy_font(fancy_text_style, f_size)

        raw_txt = custom_overlay_text.strip()
        if fancy_text_style == "bollywood_filmy" and not raw_txt.startswith("✦"):
            raw_txt = f"✦ {raw_txt} ✦"
        elif fancy_text_style == "minimal_typewriter":
            raw_txt = f"[ {raw_txt} ]"

        f_lines = _wrap_text(raw_txt, max_chars_per_line=20)
        line_h = int(f_size * 1.28)
        total_th = len(f_lines) * line_h

        if fancy_text_position == "top_below_hook":
            center_y = int(h * 0.27)
        elif fancy_text_position == "bottom_above_caption":
            center_y = int(h * 0.63)
        else:
            center_y = int(h * 0.46)

        pad_x = int(w * 0.06)
        pad_y = int(h * 0.018)
        box_w = min(int(w * 0.90), max(int(w * 0.56), int(max(len(l) for l in f_lines) * f_size * 0.54) + pad_x * 2))
        box_h = total_th + pad_y * 2
        bx0 = (w - box_w) // 2
        by0 = center_y - box_h // 2

        draw.rounded_rectangle(
            [bx0, by0, bx0 + box_w, by0 + box_h],
            radius=22,
            fill=st["bg_fill"],
            outline=st["bg_outline"],
            width=2,
        )

        # Draw multi-offset glow / 3D emboss & crisp foreground text
        glow_col = st["glow_color"]
        stroke_col = st["stroke_color"]
        txt_col = st["text_color"]

        for i, ln in enumerate(f_lines):
            ly = by0 + pad_y + i * line_h + line_h // 2
            # Outer neon/3D glow aura offsets
            for gx, gy in [(-3, -3), (3, -3), (-3, 3), (3, 3), (0, 4), (4, 0)]:
                draw.text((w // 2 + gx, ly + gy), ln, fill=glow_col, font=font_fancy, anchor="mm")
            # Inner crisp stroke
            for sx, sy in [(-1, -1), (1, -1), (-1, 1), (1, 1), (2, 2)]:
                draw.text((w // 2 + sx, ly + sy), ln, fill=stroke_col, font=font_fancy, anchor="mm")
            # Main fancy text face
            draw.text((w // 2, ly), ln, fill=txt_col, font=font_fancy, anchor="mm")

    active_caption = ""
    for seg in timed_captions:
        s = float(seg.get("start", 0.0))
        e = float(seg.get("end", 99.0))
        if s <= timestamp <= e:
            active_caption = str(seg.get("text", "")).strip()
            break

    if active_caption:
        cap_lines = _wrap_text(active_caption, max_chars_per_line=22)
        line_h = int(h * 0.042)
        box_h = len(cap_lines) * line_h + int(h * 0.028)
        box_w = int(w * 0.88)
        cx0 = (w - box_w) // 2
        cy0 = int(h * 0.73)

        draw.rounded_rectangle(
            [cx0, cy0, cx0 + box_w, cy0 + box_h],
            radius=16,
            fill=(0, 0, 0, 185),
            outline=(255, 255, 255, 90),
            width=1,
        )
        for i, ln in enumerate(cap_lines):
            ly = cy0 + int(h * 0.016) + i * line_h + line_h // 2
            draw.text((w // 2 + 2, ly + 2), ln, fill=(0, 0, 0, 240), font=font_caption, anchor="mm")
            draw.text((w // 2, ly), ln, fill=(255, 232, 105, 255), font=font_caption, anchor="mm")

    if cta_badge:
        cta_y = int(h * 0.865)
        cta_w = int(w * 0.78)
        cta_x = (w - cta_w) // 2
        draw.rounded_rectangle(
            [cta_x, cta_y, cta_x + cta_w, cta_y + int(h * 0.046)],
            radius=22,
            fill=(235, 64, 122, 230),
        )
        draw.text(
            (w // 2, cta_y + int(h * 0.023)),
            cta_badge[:36],
            fill=(255, 255, 255, 255),
            font=font_badge,
            anchor="mm",
        )

    return Image.alpha_composite(canvas, overlay).convert("RGB")


def generate_thumbnails(
    video_path: str,
    job_id: str,
    timestamps: List[float],
    headline: str,
    badge_text: str,
    business_name: str,
    preset_id: str = "warm_glow",
    max_thumbs: int = 1,
) -> List[Dict[str, Any]]:
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    frame_count = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1))

    styles = [
        {
            "style_id": "bold_impact",
            "style_name": "Bold Viral Impact",
            "accent_rgb": (255, 94, 98),
            "text_rgb": (255, 255, 255),
            "highlight_rgb": (255, 224, 102),
        },
        {
            "style_id": "luxury_editorial",
            "style_name": "Editorial Gold",
            "accent_rgb": (212, 163, 89),
            "text_rgb": (255, 250, 240),
            "highlight_rgb": (245, 208, 145),
        },
        {
            "style_id": "modern_neon",
            "style_name": "Creator Stage Pop",
            "accent_rgb": (139, 92, 246),
            "text_rgb": (255, 255, 255),
            "highlight_rgb": (56, 239, 125),
        },
    ]

    cover_w, cover_h = 720, 1280
    font_headline = _load_font(62, bold=True)
    font_badge = _load_font(28, bold=True)
    font_biz = _load_font(24, bold=True)

    thumbnails: List[Dict[str, Any]] = []

    for i, style in enumerate(styles[:max(1, max_thumbs)]):
        ts = timestamps[i % len(timestamps)] if timestamps else 0.5
        frame_idx = min(frame_count - 1, max(0, int(ts * fps)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame_bgr = cap.read()
        if not ok or frame_bgr is None:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame_bgr = cap.read()
        if not ok or frame_bgr is None:
            frame_bgr = np.zeros((720, 540, 3), dtype=np.uint8)

        base_9x16 = format_frame_9x16(frame_bgr, target_w=cover_w, target_h=cover_h, crop_mode="smart_crop")
        beautified = apply_beautify_frame(
            base_9x16,
            preset_id=preset_id,
            custom_adjustments={"sharpness": 1.45, "contrast": 1.18},
        ).convert("RGBA")

        scrim_arr = np.zeros((cover_h, cover_w, 4), dtype=np.uint8)
        for y in range(int(cover_h * 0.45), cover_h):
            progress = (y - cover_h * 0.45) / (cover_h * 0.55)
            scrim_arr[y, :, 3] = int(min(235, (progress ** 1.5) * 235))
        for y in range(0, int(cover_h * 0.20)):
            progress = 1.0 - (y / (cover_h * 0.20))
            scrim_arr[y, :, 3] = int(progress * 120)

        scrim = Image.fromarray(scrim_arr, mode="RGBA")
        composed = Image.alpha_composite(beautified, scrim)
        draw = ImageDraw.Draw(composed, "RGBA")

        accent = style["accent_rgb"]
        draw.rounded_rectangle(
            [22, 22, cover_w - 22, cover_h - 22],
            radius=28,
            outline=(*accent, 190),
            width=4,
        )

        badge_clean = (badge_text or "MUST WATCH").upper()[:24]
        bw = int(len(badge_clean) * 19 + 54)
        bx = 56
        by = int(cover_h * 0.64)
        draw.rounded_rectangle(
            [bx, by, bx + bw, by + 56],
            radius=14,
            fill=(*accent, 245),
        )
        draw.text((bx + bw // 2, by + 28), badge_clean, fill=(255, 255, 255, 255), font=font_badge, anchor="mm")

        lines = _wrap_text((headline or "Watch Till The End").upper(), max_chars_per_line=16)
        hy = by + 84
        for li, line in enumerate(lines):
            color = style["highlight_rgb"] if li == len(lines) - 1 else style["text_rgb"]
            draw.text((60, hy + li * 74 + 3), line, fill=(0, 0, 0, 230), font=font_headline)
            draw.text((56, hy + li * 74), line, fill=(*color, 255), font=font_headline)

        if business_name:
            draw.text(
                (58, cover_h - 82),
                f"@{business_name.lower().replace(' ', '')}  •  OFFICIAL REEL",
                fill=(230, 230, 240, 225),
                font=font_biz,
            )

        out_filename = f"{job_id}_thumb_{i + 1}_{style['style_id']}.jpg"
        out_path = THUMBS_DIR / out_filename
        composed.convert("RGB").save(str(out_path), "JPEG", quality=92)

        thumbnails.append(
            {
                "id": f"thumb_{i + 1}",
                "style_id": style["style_id"],
                "style_name": style["style_name"],
                "timestamp": ts,
                "filename": out_filename,
                "path": str(out_path),
                "url": f"/media/thumbnails/{out_filename}",
            }
        )

    cap.release()
    return thumbnails


BGM_TRACKS_META: List[Dict[str, Any]] = [
    {
        "id": "none",
        "name": "🔇 No Background Music (Original Video Audio Only)",
        "style": "Original",
        "filename": "",
    },
    {
        "id": "bollywood_romantic",
        "name": "🇮🇳 Bollywood Romantic — Sufi Santoor & Warm Strings",
        "style": "Bollywood",
        "filename": "bgm_bollywood_romantic.wav",
    },
    {
        "id": "bollywood_party",
        "name": "🇮🇳 Bollywood Desi Dhol — Festive Upbeat Dance Groove",
        "style": "Bollywood",
        "filename": "bgm_bollywood_party.wav",
    },
    {
        "id": "hollywood_cinematic",
        "name": "🎬 Hollywood Golden Hour — Epic Cinematic Strings & Pulse",
        "style": "Hollywood",
        "filename": "bgm_hollywood_cinematic.wav",
    },
    {
        "id": "hollywood_pop",
        "name": "🌴 Hollywood Sunset Pop — Upbeat Synth & Bass Groove",
        "style": "Hollywood",
        "filename": "bgm_hollywood_pop.wav",
    },
    {
        "id": "lofi_chill",
        "name": "☕ Aesthetic Lo-Fi Cafe — Warm Rhodes & Chill Beat",
        "style": "Creator / Cafe",
        "filename": "bgm_lofi_chill.wav",
    },
    {
        "id": "acoustic_unplugged",
        "name": "🎸 Acoustic Unplugged — Warm Guitar Arpeggio Backing",
        "style": "Singer / Acoustic",
        "filename": "bgm_acoustic_unplugged.wav",
    },
]


def ensure_background_music_tracks() -> List[Dict[str, Any]]:
    """Synthesize stereo 44.1kHz royalty-free Bollywood, Hollywood & Creator background tracks."""
    results: List[Dict[str, Any]] = []
    for item in BGM_TRACKS_META:
        if not item["filename"]:
            results.append({**item, "path": "", "url": ""})
            continue
        out_path = MUSIC_DIR / item["filename"]
        if not out_path.exists() or out_path.stat().st_size < 10000:
            _synthesize_bgm_track(out_path, item["id"])
        results.append(
            {
                **item,
                "path": str(out_path),
                "url": f"/media/music/{item['filename']}",
            }
        )
    return results


def _synthesize_bgm_track(out_path: Path, track_id: str, duration: float = 15.0) -> None:
    """Generate a rich stereo polyphonic musical backing track using NumPy harmonics & rhythm envelopes."""
    sr = 44100
    n_samples = int(sr * duration)
    t = np.linspace(0.0, duration, n_samples, endpoint=False)

    if track_id == "bollywood_romantic":
        # Bollywood Romantic (Raag Yaman / Sufi chord progression + plucked Santoor melody + soft Tabla pulse)
        bpm = 96.0
        beat_dur = 60.0 / bpm
        chords = [(261.63, 329.63, 392.00), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66)]
        melody_notes = [523.25, 587.33, 659.25, 739.99, 659.25, 587.33, 523.25, 493.88]
    elif track_id == "bollywood_party":
        # Energetic 124 BPM Bollywood Dhol & Tumbi/Synth lead
        bpm = 124.0
        beat_dur = 60.0 / bpm
        chords = [(293.66, 349.23, 440.00), (261.63, 329.63, 392.00), (233.08, 293.66, 349.23), (220.00, 277.18, 329.63)]
        melody_notes = [587.33, 587.33, 659.25, 698.46, 659.25, 587.33, 523.25, 587.33]
    elif track_id == "hollywood_cinematic":
        # Epic Hans-Zimmer / Hollywood cinematic warm strings & deep brass pulse
        bpm = 84.0
        beat_dur = 60.0 / bpm
        chords = [(220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (261.63, 329.63, 392.00), (196.00, 246.94, 293.66)]
        melody_notes = [440.00, 523.25, 659.25, 587.33, 523.25, 493.88, 440.00, 392.00]
    elif track_id == "hollywood_pop":
        # Upbeat 118 BPM Hollywood Sunset Pop groove
        bpm = 118.0
        beat_dur = 60.0 / bpm
        chords = [(174.61, 220.00, 261.63), (196.00, 246.94, 293.66), (164.81, 196.00, 246.94), (220.00, 261.63, 329.63)]
        melody_notes = [698.46, 659.25, 587.33, 523.25, 587.33, 659.25, 783.99, 659.25]
    elif track_id == "lofi_chill":
        # Mellow 82 BPM Lo-Fi Jazz Rhodes
        bpm = 82.0
        beat_dur = 60.0 / bpm
        chords = [(293.66, 349.23, 440.00), (196.00, 246.94, 349.23), (261.63, 329.63, 392.00), (220.00, 261.63, 329.63)]
        melody_notes = [523.25, 493.88, 440.00, 392.00, 440.00, 523.25, 493.88, 440.00]
    else:
        # Unplugged Acoustic Guitar arpeggio
        bpm = 92.0
        beat_dur = 60.0 / bpm
        chords = [(196.00, 246.94, 392.00), (293.66, 369.99, 440.00), (164.81, 246.94, 329.63), (261.63, 329.63, 392.00)]
        melody_notes = [392.00, 493.88, 587.33, 783.99, 739.99, 587.33, 659.25, 523.25]

    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)

    # 1. Warm lush stereo chord pad + sub-bass
    bar_dur = beat_dur * 4.0
    for i in range(int(math.ceil(duration / bar_dur))):
        s_idx = int(i * bar_dur * sr)
        e_idx = min(n_samples, int((i + 1) * bar_dur * sr))
        if s_idx >= n_samples:
            break
        seg_t = t[s_idx:e_idx] - t[s_idx]
        c_freqs = chords[i % len(chords)]
        env = np.minimum(1.0, seg_t / 0.15) * np.exp(-0.25 * seg_t)

        # Sub-bass root
        bass = 0.24 * np.sin(2.0 * np.pi * (c_freqs[0] * 0.5) * seg_t)
        pad_l = bass.copy()
        pad_r = bass.copy()
        for cf in c_freqs:
            pad_l += 0.12 * np.sin(2.0 * np.pi * cf * seg_t) + 0.05 * np.sin(2.0 * np.pi * (cf * 2.002) * seg_t)
            pad_r += 0.12 * np.sin(2.0 * np.pi * (cf * 1.001) * seg_t) + 0.05 * np.sin(2.0 * np.pi * (cf * 1.998) * seg_t)

        left[s_idx:e_idx] += pad_l * env
        right[s_idx:e_idx] += pad_r * env

    # 2. Plucked lead melody (Santoor / Acoustic / Synth Pluck every half-beat)
    step_dur = beat_dur * 0.5
    for step_idx in range(int(math.ceil(duration / step_dur))):
        s_idx = int(step_idx * step_dur * sr)
        e_idx = min(n_samples, int((step_idx + 1) * step_dur * sr))
        if s_idx >= n_samples:
            break
        seg_t = t[s_idx:e_idx] - t[s_idx]
        note_f = melody_notes[step_idx % len(melody_notes)]
        decay = 5.5 if "bollywood" in track_id or "acoustic" in track_id else 4.0
        pluck_env = np.minimum(1.0, seg_t / 0.012) * np.exp(-decay * seg_t)
        pluck_sig = (
            0.22 * np.sin(2.0 * np.pi * note_f * seg_t)
            + 0.09 * np.sin(2.0 * np.pi * (note_f * 2.0) * seg_t)
            + 0.04 * np.sin(2.0 * np.pi * (note_f * 3.0) * seg_t)
        ) * pluck_env

        pan = 0.65 if step_idx % 2 == 0 else 0.35
        left[s_idx:e_idx] += pluck_sig * pan
        right[s_idx:e_idx] += pluck_sig * (1.0 - pan)

    # 3. Rhythmic Kick / Dhol / Tabla Percussion Pulse
    for b_idx in range(int(math.ceil(duration / beat_dur))):
        s_idx = int(b_idx * beat_dur * sr)
        e_idx = min(n_samples, s_idx + int(0.22 * sr))
        if s_idx >= n_samples:
            break
        seg_t = t[s_idx:e_idx] - t[s_idx]
        # Pitch-dropping drum thump (110Hz -> 48Hz)
        freq_sweep = 50.0 + 75.0 * np.exp(-28.0 * seg_t)
        kick = 0.28 * np.sin(2.0 * np.pi * freq_sweep * seg_t) * np.exp(-14.0 * seg_t)
        left[s_idx:e_idx] += kick
        right[s_idx:e_idx] += kick

        # Off-beat dhol/tabla/hi-hat accent for party/pop/bollywood tracks
        if track_id in ("bollywood_party", "bollywood_romantic", "hollywood_pop"):
            off_s = s_idx + int(beat_dur * 0.5 * sr)
            off_e = min(n_samples, off_s + int(0.12 * sr))
            if off_s < n_samples:
                ot = t[off_s:off_e] - t[off_s]
                tabla = 0.16 * np.sin(2.0 * np.pi * 285.0 * ot) * np.exp(-24.0 * ot)
                left[off_s:off_e] += tabla
                right[off_s:off_e] += tabla

    # Normalize & write 16-bit Stereo WAV
    max_amp = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 0.01)
    pcm_l = np.clip((left / max_amp) * 0.85 * 32767, -32768, 32767).astype(np.int16)
    pcm_r = np.clip((right / max_amp) * 0.85 * 32767, -32768, 32767).astype(np.int16)
    stereo_interleaved = np.column_stack([pcm_l, pcm_r]).ravel()

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo_interleaved.tobytes())


def resolve_bgm_track_path(bgm_track_id: str, custom_audio_path: Optional[str] = None) -> Optional[str]:
    if custom_audio_path and os.path.exists(custom_audio_path):
        return custom_audio_path
    if not bgm_track_id or bgm_track_id == "none":
        return None
    tracks = ensure_background_music_tracks()
    matched = next((t for t in tracks if t["id"] == bgm_track_id), None)
    if matched and matched.get("path") and os.path.exists(matched["path"]):
        return matched["path"]
    return None


def _build_transparent_overlay_png(
    out_w: int,
    out_h: int,
    png_path: Path,
    hook_text: str = "",
    business_name: str = "",
    cta_badge: str = "",
    custom_overlay_text: str = "",
    fancy_text_style: str = "neon_script",
    fancy_text_position: str = "center",
) -> None:
    """Render crisp brand pill, hook banner, fancy text & CTA once into a transparent RGBA PNG."""
    comp_black = np.array(
        _draw_reel_overlays(
            Image.new("RGB", (out_w, out_h), (0, 0, 0)),
            timestamp=0.5,
            hook_text=hook_text,
            business_name=business_name,
            timed_captions=[],
            cta_badge=cta_badge,
            custom_overlay_text=custom_overlay_text,
            fancy_text_style=fancy_text_style,
            fancy_text_position=fancy_text_position,
        ),
        dtype=np.float32,
    )
    comp_white = np.array(
        _draw_reel_overlays(
            Image.new("RGB", (out_w, out_h), (255, 255, 255)),
            timestamp=0.5,
            hook_text=hook_text,
            business_name=business_name,
            timed_captions=[],
            cta_badge=cta_badge,
            custom_overlay_text=custom_overlay_text,
            fancy_text_style=fancy_text_style,
            fancy_text_position=fancy_text_position,
        ),
        dtype=np.float32,
    )
    alpha = np.clip(1.0 - np.mean(comp_white - comp_black, axis=2) / 255.0, 0.0, 1.0)
    rgb = np.zeros_like(comp_black)
    mask = alpha > 0.005
    rgb[mask] = np.clip(comp_black[mask] / alpha[mask, None], 0.0, 255.0)
    rgba = np.dstack([rgb.astype(np.uint8), (alpha * 255.0).astype(np.uint8)])
    Image.fromarray(rgba, mode="RGBA").save(str(png_path), "PNG")


def _render_reel_ffmpeg_fast(
    ffmpeg_exe: str,
    video_path: str,
    mp4_path: Path,
    job_id: str,
    out_w: int,
    out_h: int,
    start_sec: float,
    clip_duration: float,
    preset_id: str,
    crop_mode: str,
    custom_adjustments: Optional[Dict[str, float]],
    hook_text: str,
    business_name: str,
    cta_badge: str,
    custom_overlay_text: str,
    fancy_text_style: str,
    fancy_text_position: str,
    resolved_bgm_path: Optional[str],
    audio_mix_mode: str,
    bgm_volume: float,
) -> bool:
    """
    Ultra-fast SINGLE-PASS native FFmpeg Reel mastering (3-8s even for a full 60s video!).
    Bypasses Python per-frame decoding/re-encoding completely.
    """
    preset_cfg = BEAUTIFY_PRESETS.get(preset_id, BEAUTIFY_PRESETS["warm_glow"]).copy()
    if custom_adjustments:
        preset_cfg.update({k: v for k, v in custom_adjustments.items() if v is not None})

    eq_b = max(-0.25, min(0.25, float(preset_cfg.get("brightness", 1.08)) - 1.0))
    eq_c = max(0.75, min(1.5, float(preset_cfg.get("contrast", 1.12))))
    eq_s = max(0.6, min(1.7, float(preset_cfg.get("saturation", 1.20))))

    ov_png = RENDERS_DIR / f"{job_id}_ov.png"
    try:
        _build_transparent_overlay_png(
            out_w=out_w,
            out_h=out_h,
            png_path=ov_png,
            hook_text=hook_text,
            business_name=business_name,
            cta_badge=cta_badge,
            custom_overlay_text=custom_overlay_text,
            fancy_text_style=fancy_text_style,
            fancy_text_position=fancy_text_position,
        )

        # Build video filtergraph (crop/scale + color grade + overlay PNG)
        if crop_mode == "cinema_blur":
            vf_base = (
                f"[0:v]split=2[bg][fg];"
                f"[bg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h},boxblur=18:2,eq=brightness=-0.12[bgb];"
                f"[fg]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fgs];"
                f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,eq=brightness={eq_b:.3f}:contrast={eq_c:.3f}:saturation={eq_s:.3f}[vcol];"
                f"[vcol][1:v]overlay=0:0[vout]"
            )
        else:
            vf_base = (
                f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h},"
                f"eq=brightness={eq_b:.3f}:contrast={eq_c:.3f}:saturation={eq_s:.3f}[vcol];"
                f"[vcol][1:v]overlay=0:0[vout]"
            )

        vol_clamped = max(0.05, min(1.5, float(bgm_volume)))
        base_cmd = [
            ffmpeg_exe, "-y",
            "-ss", str(round(start_sec, 2)),
            "-t", str(round(clip_duration, 2)),
            "-i", str(video_path),
            "-i", str(ov_png),
        ]

        if resolved_bgm_path and audio_mix_mode != "keep_original":
            if audio_mix_mode == "mix_background":
                fc = (
                    f"{vf_base};"
                    f"[0:a]volume=1.0[ao];[2:a]volume={vol_clamped}[ab];"
                    f"[ao][ab]amix=inputs=2:duration=first:dropout_transition=2[aout]"
                )
                cmd = base_cmd + [
                    "-stream_loop", "-1", "-t", str(round(clip_duration, 2)), "-i", str(resolved_bgm_path),
                    "-filter_complex", fc,
                    "-map", "[vout]", "-map", "[aout]",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "27",
                    "-pix_fmt", "yuv420p", "-r", "24",
                    "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", "-threads", "0",
                    str(mp4_path),
                ]
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
                if proc.returncode == 0 and mp4_path.exists() and mp4_path.stat().st_size > 1000:
                    return True
            # Fallback if source has no audio track or replace_audio mode
            eff_vol = 0.85 if audio_mix_mode == "replace_audio" else max(0.55, vol_clamped)
            fc = f"{vf_base};[2:a]volume={eff_vol}[aout]"
            cmd = base_cmd + [
                "-stream_loop", "-1", "-t", str(round(clip_duration, 2)), "-i", str(resolved_bgm_path),
                "-filter_complex", fc,
                "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "27",
                "-pix_fmt", "yuv420p", "-r", "24",
                "-c:a", "aac", "-b:a", "128k",
                "-shortest", "-movflags", "+faststart", "-threads", "0",
                str(mp4_path),
            ]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            return proc.returncode == 0 and mp4_path.exists() and mp4_path.stat().st_size > 1000

        # Original audio only (fastest path — 1 pass!)
        cmd = base_cmd + [
            "-filter_complex", vf_base,
            "-map", "[vout]", "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "27",
            "-pix_fmt", "yuv420p", "-r", "24",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", "-threads", "0",
            str(mp4_path),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        return proc.returncode == 0 and mp4_path.exists() and mp4_path.stat().st_size > 1000
    except Exception:
        return False
    finally:
        try:
            ov_png.unlink(missing_ok=True)
        except Exception:
            pass


def render_beautified_reel(
    video_path: str,
    job_id: str,
    preset_id: str = "warm_glow",
    crop_mode: str = "smart_crop",
    trim_start: float = 0.0,
    trim_end: float = 60.0,
    hook_text: str = "",
    business_name: str = "",
    timed_captions: Optional[List[Dict[str, Any]]] = None,
    cta_badge: str = "",
    custom_adjustments: Optional[Dict[str, float]] = None,
    bgm_track_id: str = "none",
    custom_audio_path: Optional[str] = None,
    audio_mix_mode: str = "mix_background",
    bgm_volume: float = 0.38,
    custom_overlay_text: str = "",
    fancy_text_style: str = "neon_script",
    fancy_text_position: str = "center",
) -> Dict[str, Any]:
    """
    Render the mastered 9:16 vertical Reel:
    1. OpenCV + Pillow renders the beautified 9:16 video frames (.mp4 + .webm)
    2. Bundled ffmpeg (imageio-ffmpeg) muxes original video audio AND/OR selected
       Bollywood / Hollywood / Custom background song into H.264 (libx264) + AAC (.mp4)!
    """
    timed_captions = timed_captions or []
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Unable to open video for rendering: {video_path}")

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    if src_fps <= 1.0 or src_fps > 120.0:
        src_fps = 24.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = total_frames / src_fps if total_frames > 0 else 5.0

    start_sec = max(0.0, min(trim_start, duration - 0.5))
    end_sec = max(start_sec + 1.0, min(trim_end, duration, start_sec + 60.0))
    clip_duration = end_sec - start_sec

    out_w, out_h = 540, 960
    out_fps = min(15.0, src_fps)

    ffmpeg_exe = get_ffmpeg_binary()
    mp4_filename = f"{job_id}_reel.mp4"
    raw_mp4_path = RENDERS_DIR / f"{job_id}_raw_video.mp4"
    mp4_path = RENDERS_DIR / mp4_filename
    webm_filename = f"{job_id}_reel.webm"
    webm_path = RENDERS_DIR / webm_filename

    resolved_bgm_path = resolve_bgm_track_path(bgm_track_id, custom_audio_path)

    # FAST PATH: Single-pass native FFmpeg (3-8s even for a full 60s Reel!)
    if ffmpeg_exe:
        cap.release()
        fast_ok = _render_reel_ffmpeg_fast(
            ffmpeg_exe=ffmpeg_exe,
            video_path=video_path,
            mp4_path=mp4_path,
            job_id=job_id,
            out_w=out_w,
            out_h=out_h,
            start_sec=start_sec,
            clip_duration=clip_duration,
            preset_id=preset_id,
            crop_mode=crop_mode,
            custom_adjustments=custom_adjustments,
            hook_text=hook_text,
            business_name=business_name,
            cta_badge=cta_badge,
            custom_overlay_text=custom_overlay_text,
            fancy_text_style=fancy_text_style,
            fancy_text_position=fancy_text_position,
            resolved_bgm_path=resolved_bgm_path,
            audio_mix_mode=audio_mix_mode,
            bgm_volume=bgm_volume,
        )
        if fast_ok:
            mp4_size_kb = round(mp4_path.stat().st_size / 1024, 1) if mp4_path.exists() else 0
            return {
                "mp4_filename": mp4_filename,
                "mp4_path": str(mp4_path),
                "mp4_url": f"/media/renders/{mp4_filename}",
                "webm_filename": mp4_filename,
                "webm_url": f"/media/renders/{mp4_filename}",
                "width": out_w,
                "height": out_h,
                "fps": 24.0,
                "frames_rendered": int(round(clip_duration * 24)),
                "duration": round(clip_duration, 2),
                "file_size_kb": mp4_size_kb,
                "audio_preserved_h264": True,
                "bgm_track_id": bgm_track_id,
                "audio_mix_mode": audio_mix_mode,
                "engine": "ffmpeg_single_pass",
            }
        # Re-open capture if fast path fell back
        cap = cv2.VideoCapture(video_path)

    writer_mp4 = cv2.VideoWriter(
        str(raw_mp4_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        out_fps,
        (out_w, out_h),
    )
    writer_webm = (
        None
        if ffmpeg_exe
        else cv2.VideoWriter(
            str(webm_path),
            cv2.VideoWriter_fourcc(*"VP80"),
            out_fps,
            (out_w, out_h),
        )
    )

    # Precompute beautify parameters & vignette mask ONCE (10x faster than rebuilding per frame!)
    preset_cfg = BEAUTIFY_PRESETS.get(preset_id, BEAUTIFY_PRESETS["warm_glow"]).copy()
    if custom_adjustments:
        preset_cfg.update({k: v for k, v in custom_adjustments.items() if v is not None})
    b_factor = float(preset_cfg.get("brightness", 1.08))
    c_factor = float(preset_cfg.get("contrast", 1.12))
    s_factor = float(preset_cfg.get("saturation", 1.20))
    warmth = float(preset_cfg.get("warmth", 10.0))
    vig_strength = float(preset_cfg.get("vignette", 0.15))

    y_g, x_g = np.ogrid[:out_h, :out_w]
    cy, cx = out_h / 2.0, out_w / 2.0
    max_d = math.sqrt(cx * cx + cy * cy)
    dist = np.sqrt((x_g - cx) ** 2 + (y_g - cy) ** 2) / max_d
    vig_mask = (1.0 - vig_strength * (dist ** 2.2)).astype(np.float32)[:, :, np.newaxis]

    # Precompute OpenCV color gain/bias in BGR space
    alpha_bc = np.float32(b_factor * c_factor)
    beta_bc = np.float32(128.0 * (1.0 - c_factor))
    warm_bgr = np.array([-warmth * 0.75, warmth * 0.35, warmth], dtype=np.float32)

    # Cache rendered RGBA overlay images by state tuple (draws text ~4 times instead of 900 times!)
    overlay_cache: Dict[Tuple[bool, str, bool], Tuple[np.ndarray, np.ndarray]] = {}

    def _get_overlay_bgr_alpha(show_hook: bool, cap_text: str, show_cta: bool) -> Tuple[np.ndarray, np.ndarray]:
        key = (show_hook, cap_text, show_cta)
        if key in overlay_cache:
            return overlay_cache[key]
        blank = Image.new("RGB", (out_w, out_h), (0, 0, 0))
        ov_rgba = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        # Render into transparent RGBA using existing overlay renderer on a dummy transparent canvas
        ts_fake = 0.5 if show_hook else 99.0
        caps_fake = [{"start": 0.0, "end": 999.0, "text": cap_text}] if cap_text else []
        # Extract alpha/color accurately by rendering on black and white backgrounds (fast since cached!)
        comp_black = np.array(
            _draw_reel_overlays(
                blank,
                timestamp=ts_fake,
                hook_text=hook_text if show_hook else "",
                business_name=business_name,
                timed_captions=caps_fake,
                cta_badge=cta_badge if show_cta else "",
                custom_overlay_text=custom_overlay_text,
                fancy_text_style=fancy_text_style,
                fancy_text_position=fancy_text_position,
            ),
            dtype=np.float32,
        )
        white = Image.new("RGB", (out_w, out_h), (255, 255, 255))
        comp_white = np.array(
            _draw_reel_overlays(
                white,
                timestamp=ts_fake,
                hook_text=hook_text if show_hook else "",
                business_name=business_name,
                timed_captions=caps_fake,
                cta_badge=cta_badge if show_cta else "",
                custom_overlay_text=custom_overlay_text,
                fancy_text_style=fancy_text_style,
                fancy_text_position=fancy_text_position,
            ),
            dtype=np.float32,
        )
        alpha = np.clip(1.0 - np.mean(comp_white - comp_black, axis=2) / 255.0, 0.0, 1.0)[:, :, np.newaxis]
        ov_bgr = comp_black[:, :, ::-1]  # already premultiplied by alpha
        overlay_cache[key] = (ov_bgr, (1.0 - alpha).astype(np.float32))
        return overlay_cache[key]

    # Single initial seek + FAST sequential frame reads (avoids 900 expensive FFmpeg seeks!)
    start_frame_idx = max(0, int(start_sec * src_fps))
    end_frame_idx = min(total_frames - 1, int(end_sec * src_fps)) if total_frames > 0 else int(end_sec * src_fps)
    num_out_frames = max(12, min(900, int(round(clip_duration * out_fps))))
    target_ratio = out_w / out_h
    frame_step = max(1.0, src_fps / out_fps)

    if start_frame_idx > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame_idx)

    cur_src_idx = start_frame_idx
    next_emit_idx = float(start_frame_idx)
    frames_written = 0

    while frames_written < num_out_frames and cur_src_idx <= max(end_frame_idx, start_frame_idx):
        ok, frame_bgr = cap.read()
        if not ok or frame_bgr is None:
            break
        if cur_src_idx + 0.001 < next_emit_idx:
            cur_src_idx += 1
            continue
        next_emit_idx += frame_step
        cur_src_idx += 1

        # Fast OpenCV 9:16 crop/resize
        sh, sw = frame_bgr.shape[:2]
        src_ratio = sw / sh
        if crop_mode == "cinema_blur" and src_ratio > target_ratio * 1.05:
            bg = cv2.resize(frame_bgr, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
            bg = cv2.GaussianBlur(bg, (31, 31), 0)
            bg = (bg.astype(np.float32) * 0.62).astype(np.uint8)
            fg_h = max(1, int(out_w / src_ratio))
            fg = cv2.resize(frame_bgr, (out_w, fg_h), interpolation=cv2.INTER_LINEAR)
            y_off = (out_h - fg_h) // 2
            bg[y_off:y_off + fg_h, :] = fg
            framed = bg
        else:
            if src_ratio > target_ratio:
                nw = int(sh * target_ratio)
                xs = (sw - nw) // 2
                cropped = frame_bgr[:, xs:xs + nw]
            else:
                nh = int(sw / target_ratio)
                ys = (sh - nh) // 2
                cropped = frame_bgr[ys:ys + nh, :]
            framed = cv2.resize(cropped, (out_w, out_h), interpolation=cv2.INTER_LINEAR)

        # Fast vectorized beautify (brightness + contrast + saturation + warmth + vignette)
        arr = framed.astype(np.float32) * alpha_bc + beta_bc + warm_bgr
        if abs(s_factor - 1.0) > 0.02:
            gray_luma = (0.114 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.299 * arr[:, :, 2])[:, :, np.newaxis]
            arr = gray_luma + (arr - gray_luma) * s_factor
        if vig_strength > 0.01:
            arr *= vig_mask

        # Fast cached overlay composite
        rel_ts = float(frames_written) / out_fps
        show_hook = bool(hook_text) and rel_ts <= 4.2
        show_cta = bool(cta_badge) and rel_ts >= max(0.0, clip_duration - 2.2)
        active_cap = ""
        for seg in timed_captions:
            if float(seg.get("start", 0.0)) <= rel_ts <= float(seg.get("end", 99.0)):
                active_cap = str(seg.get("text", "")).strip()
                break

        ov_bgr, inv_alpha = _get_overlay_bgr_alpha(show_hook, active_cap, show_cta)
        out_bgr = np.clip(arr * inv_alpha + ov_bgr, 0, 255).astype(np.uint8)

        if writer_mp4.isOpened():
            writer_mp4.write(out_bgr)
        if writer_webm is not None and writer_webm.isOpened():
            writer_webm.write(out_bgr)
        frames_written += 1

    cap.release()
    writer_mp4.release()
    if writer_webm is not None:
        writer_webm.release()

    # Step 2: Mux Original Audio and/or Background Music (Bollywood / Hollywood / Custom MP3)
    audio_preserved = False
    resolved_bgm_path = resolve_bgm_track_path(bgm_track_id, custom_audio_path)
    vol_clamped = max(0.05, min(1.5, float(bgm_volume)))

    if ffmpeg_exe and raw_mp4_path.exists():
        try:
            if resolved_bgm_path and audio_mix_mode != "keep_original":
                # Case A: If mixing background song + original video voice
                mixed_ok = False
                if audio_mix_mode == "mix_background":
                    cmd_mix = [
                        ffmpeg_exe,
                        "-y",
                        "-i", str(raw_mp4_path),
                        "-ss", str(round(start_sec, 2)),
                        "-t", str(round(clip_duration, 2)),
                        "-i", str(video_path),
                        "-stream_loop", "-1",
                        "-t", str(round(clip_duration, 2)),
                        "-i", str(resolved_bgm_path),
                        "-filter_complex",
                        f"[1:a]volume=1.0[a_orig];[2:a]volume={vol_clamped}[a_bgm];[a_orig][a_bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                        "-map", "0:v:0",
                        "-map", "[aout]",
                        "-c:v", "libx264",
                        "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p",
                        "-c:a", "aac",
                        "-b:a", "128k",
                        "-t", str(round(clip_duration, 2)),
                        "-movflags", "+faststart",
                        str(mp4_path),
                    ]
                    proc_mix = subprocess.run(cmd_mix, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
                    if proc_mix.returncode == 0 and mp4_path.exists() and mp4_path.stat().st_size > 1000:
                        mixed_ok = True
                        audio_preserved = True

                # Case B: Replace original audio with background song (or fallback when original video has no audio track)
                if not mixed_ok:
                    eff_vol = 0.85 if audio_mix_mode == "replace_audio" else max(0.55, vol_clamped)
                    cmd_bgm = [
                        ffmpeg_exe,
                        "-y",
                        "-i", str(raw_mp4_path),
                        "-stream_loop", "-1",
                        "-t", str(round(clip_duration, 2)),
                        "-i", str(resolved_bgm_path),
                        "-map", "0:v:0",
                        "-map", "1:a:0",
                        "-c:v", "libx264",
                        "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p",
                        "-c:a", "aac",
                        "-b:a", "128k",
                        "-af", f"volume={eff_vol}",
                        "-t", str(round(clip_duration, 2)),
                        "-shortest",
                        "-movflags", "+faststart",
                        str(mp4_path),
                    ]
                    proc_bgm = subprocess.run(cmd_bgm, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
                    if proc_bgm.returncode == 0 and mp4_path.exists() and mp4_path.stat().st_size > 1000:
                        audio_preserved = True
                    else:
                        raw_mp4_path.replace(mp4_path)
            else:
                # Default: keep original video audio only
                cmd = [
                    ffmpeg_exe,
                    "-y",
                    "-i", str(raw_mp4_path),
                    "-ss", str(round(start_sec, 2)),
                    "-t", str(round(clip_duration, 2)),
                    "-i", str(video_path),
                    "-map", "0:v:0",
                    "-map", "1:a:0?",
                    "-c:v", "libx264",
                    "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac",
                    "-b:a", "128k",
                    "-shortest",
                    "-movflags", "+faststart",
                    str(mp4_path),
                ]
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
                if proc.returncode == 0 and mp4_path.exists() and mp4_path.stat().st_size > 1000:
                    audio_preserved = True
                else:
                    raw_mp4_path.replace(mp4_path)

            if raw_mp4_path.exists():
                raw_mp4_path.unlink(missing_ok=True)
        except Exception:
            if raw_mp4_path.exists():
                raw_mp4_path.replace(mp4_path)
    else:
        if raw_mp4_path.exists():
            raw_mp4_path.replace(mp4_path)

    mp4_size_kb = round(mp4_path.stat().st_size / 1024, 1) if mp4_path.exists() else 0
    webm_ok = webm_path.exists() and webm_path.stat().st_size > 500

    return {
        "mp4_filename": mp4_filename,
        "mp4_path": str(mp4_path),
        "mp4_url": f"/media/renders/{mp4_filename}",
        "webm_filename": webm_filename if webm_ok else mp4_filename,
        "webm_url": f"/media/renders/{mp4_filename}" if audio_preserved else (f"/media/renders/{webm_filename}" if webm_ok else f"/media/renders/{mp4_filename}"),
        "width": out_w,
        "height": out_h,
        "fps": round(out_fps, 1),
        "frames_rendered": frames_written,
        "duration": round(clip_duration, 2),
        "file_size_kb": mp4_size_kb,
        "audio_preserved_h264": audio_preserved,
        "bgm_track_id": bgm_track_id,
        "audio_mix_mode": audio_mix_mode,
    }



MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB hard safety cap


def _validate_public_url(raw_url: str) -> str:
    """Block SSRF by ensuring URL is http(s) and does not resolve to private/loopback/internal IPs."""
    import ipaddress
    import socket
    from urllib.parse import urlparse

    clean = raw_url.strip()
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Please enter a valid http:// or https:// video URL.")

    host = parsed.hostname.lower().strip(".")
    if host in ("localhost", "0.0.0.0") or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("Internal or local URLs are blocked for security.")

    try:
        addr_infos = socket.getaddrinfo(host, None)
    except Exception:
        raise ValueError("Could not resolve video URL host.")

    for info in addr_infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ValueError("Private or internal IP addresses are blocked for security.")

    return clean


def download_video_from_url(video_url: str, job_id: str) -> Dict[str, Any]:
    """
    Download a video from YouTube (Shorts/Standard), Instagram, Facebook, TikTok, Vimeo,
    or any direct .mp4/.mov/.webm URL into UPLOADS_DIR for 1-Click Reel creation.
    Includes SSRF IP validation and 100 MB max download size.
    """
    import httpx

    clean_url = _validate_public_url(video_url)

    # 1. Check if it's a direct video file URL (.mp4, .mov, .webm, .m4v)
    lower_path = clean_url.split("?")[0].lower()
    if lower_path.endswith((".mp4", ".mov", ".webm", ".m4v", ".mkv")):
        ext = Path(lower_path).suffix or ".mp4"
        out_name = f"{job_id}_url_raw{ext}"
        out_path = UPLOADS_DIR / out_name
        total_bytes = 0
        with httpx.Client(timeout=60.0, follow_redirects=False) as client:
            with client.stream("GET", clean_url) as resp:
                if resp.status_code >= 400:
                    raise RuntimeError(f"Failed to download video URL (HTTP {resp.status_code}).")
                if resp.is_redirect and resp.headers.get("location"):
                    redirect_url = _validate_public_url(str(resp.next_request.url))
                    with client.stream("GET", redirect_url) as r2:
                        if r2.status_code >= 400:
                            raise RuntimeError(f"Failed to download redirected video URL (HTTP {r2.status_code}).")
                        with open(out_path, "wb") as f:
                            for chunk in r2.iter_bytes(chunk_size=65536):
                                total_bytes += len(chunk)
                                if total_bytes > MAX_UPLOAD_BYTES:
                                    raise RuntimeError("Video URL exceeds the 100 MB safety limit.")
                                f.write(chunk)
                else:
                    with open(out_path, "wb") as f:
                        for chunk in resp.iter_bytes(chunk_size=65536):
                            total_bytes += len(chunk)
                            if total_bytes > MAX_UPLOAD_BYTES:
                                raise RuntimeError("Video URL exceeds the 100 MB safety limit.")
                            f.write(chunk)
        if not out_path.exists() or out_path.stat().st_size < 1000:
            raise RuntimeError("Downloaded file was empty or not a valid video.")
        return {
            "path": out_path,
            "url": f"/media/uploads/{out_name}",
            "title": Path(lower_path).stem.replace("_", " ").replace("-", " "),
            "uploader": "",
        }

    # 2. Use yt-dlp for YouTube, Shorts, Instagram, TikTok, Facebook, Vimeo, etc.
    try:
        import yt_dlp  # type: ignore
    except ImportError:
        raise RuntimeError("yt-dlp is not installed yet. Please run 'pip install yt-dlp' and retry.")

    ffmpeg_exe = get_ffmpeg_binary()
    out_tmpl = str(UPLOADS_DIR / f"{job_id}_url_raw.%(ext)s")
    ydl_opts: Dict[str, Any] = {
        "format": "best[ext=mp4][height<=1080]/bestvideo[height<=1080]+bestaudio/best[ext=mp4]/best",
        "outtmpl": out_tmpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "merge_output_format": "mp4",
        "max_filesize": MAX_UPLOAD_BYTES,
    }
    if ffmpeg_exe:
        if os.name == "nt":
            import shutil
            bin_dir = STORAGE_ROOT / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            std_ffmpeg = bin_dir / "ffmpeg.exe"
            if not std_ffmpeg.exists():
                shutil.copy2(ffmpeg_exe, std_ffmpeg)
            ydl_opts["ffmpeg_location"] = str(std_ffmpeg)
        else:
            ydl_opts["ffmpeg_location"] = str(ffmpeg_exe)
    else:
        ydl_opts["format"] = "best[ext=mp4]/best"

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(clean_url, download=True)
        downloaded_file = Path(ydl.prepare_filename(info))
        if not downloaded_file.exists():
            # Check merged .mp4 extension
            mp4_cand = downloaded_file.with_suffix(".mp4")
            if mp4_cand.exists():
                downloaded_file = mp4_cand
            else:
                matches = list(UPLOADS_DIR.glob(f"{job_id}_url_raw.*"))
                if matches:
                    downloaded_file = matches[0]

    if not downloaded_file.exists() or downloaded_file.stat().st_size < 1000:
        raise RuntimeError("Could not download video from that link. Make sure the video is public and not private/age-restricted.")

    return {
        "path": downloaded_file,
        "url": f"/media/uploads/{downloaded_file.name}",
        "title": str(info.get("title") or "").strip(),
        "uploader": str(info.get("uploader") or info.get("channel") or "").strip(),
    }
