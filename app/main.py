import asyncio
import io
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageDraw
from pydantic import BaseModel

from .gemini_service import (
    CREATOR_AND_BUSINESS_CATEGORIES,
    analyze_video_with_gemini,
    apply_free_text_edit_with_ai,
    build_alternate_version_plan,
    get_ollama_status,
)
from .instagram_service import (
    clear_published_reels,
    connect_direct_instagram,
    disconnect_direct_ig_session,
    get_direct_ig_session,
    load_published_reels,
    publish_reel_to_instagram,
)
from .video_engine import (
    BEAUTIFY_PRESETS,
    FANCY_TEXT_STYLES,
    MAX_UPLOAD_BYTES,
    MUSIC_DIR,
    STORAGE_ROOT,
    UPLOADS_DIR,
    analyze_video_technical,
    download_video_from_url,
    ensure_background_music_tracks,
    ensure_sample_videos,
    generate_thumbnails,
    get_ffmpeg_binary,
    render_beautified_reel,
)

load_dotenv()

PUBLIC_MODE = os.getenv("PUBLIC_MODE", "false").strip().lower() in ("1", "true", "yes")
ALLOW_SHARED_IG_SESSION = os.getenv("ALLOW_SHARED_IG_SESSION", "false").strip().lower() in ("1", "true", "yes")
DIRECT_IG_ENABLED = (not PUBLIC_MODE) or ALLOW_SHARED_IG_SESSION

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="ReelCraft AI — 1-Click Video to Instagram Reel for Creators, Singers & Small Businesses",
    version="2.6.0",
)

# Restrict CORS to known origins (Render URL / ALLOWED_ORIGINS / localhost)
_raw_origins = os.getenv("ALLOWED_ORIGINS", "").strip()
if _raw_origins:
    _allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]
else:
    _allowed_origins = ["http://127.0.0.1:8088", "http://localhost:8088"]
    _render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    if _render_url:
        _allowed_origins.append(_render_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-App-Pin"],
)

# Security headers middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
    return resp


# Simple sliding-window per-IP rate limiter (prevents abuse on free cloud hosting)
_RATE_BUCKETS: Dict[str, List[float]] = {}

def _check_rate_limit(request: Request, max_hits: int = 20, window_sec: int = 300) -> None:
    forwarded = request.headers.get("x-forwarded-for", "")
    client_ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    now = time.time()
    hits = [t for t in _RATE_BUCKETS.get(client_ip, []) if now - t < window_sec]
    if len(hits) >= max_hits:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a minute and try again.")
    hits.append(now)
    _RATE_BUCKETS[client_ip] = hits

app.mount("/media", StaticFiles(directory=str(STORAGE_ROOT)), name="media")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

JOBS_STORE: Dict[str, Dict[str, Any]] = {}
ACTIVE_PUBLISH_JOBS: set = set()


class DirectInstagramConnectRequest(BaseModel):
    username: str = ""
    password: str = ""
    sessionid: str = ""
    verification_code: str = ""


class FreeTextEditRequest(BaseModel):
    job_id: str
    edit_instruction: str
    auto_publish: bool = False
    gemini_api_key: str = ""
    ai_engine: str = "auto"
    ollama_url: str = ""
    ollama_model: str = ""
    ig_handle: str = ""


class RerenderRequest(BaseModel):
    job_id: str
    preset_id: str = "warm_glow"
    crop_mode: str = "smart_crop"
    trim_start: float = 0.0
    trim_end: float = 60.0
    hook_text: str = ""
    business_name: str = ""
    cta_badge: str = ""
    thumbnail_headline: str = ""
    thumbnail_badge: str = ""
    timed_captions: List[Dict[str, Any]] = []
    custom_adjustments: Optional[Dict[str, float]] = None
    bgm_track_id: str = "none"
    audio_mix_mode: str = "mix_background"
    bgm_volume: float = 0.38
    custom_overlay_text: str = ""
    fancy_text_style: str = "neon_script"
    fancy_text_position: str = "center"


class PublishRequest(BaseModel):
    job_id: str
    caption: str
    hashtags: List[str]
    selected_thumbnail_url: str
    business_name: str = "Creator / Small Business"
    ig_handle: str = ""
    ig_user_id: Optional[str] = None
    ig_access_token: Optional[str] = None
    public_video_url: Optional[str] = None
    public_cover_url: Optional[str] = None


@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(
        str(STATIC_DIR / "index.html"),
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )


@app.get("/manifest.json")
async def serve_manifest() -> JSONResponse:
    return JSONResponse(
        content={
            "name": "ReelCraft AI — Android Reel Studio",
            "short_name": "ReelCraft AI",
            "description": "Upload any video → AI beautifies, generates 3 thumbnails, caption & hashtags, ready for Instagram Reels!",
            "start_url": "/",
            "display": "standalone",
            "orientation": "portrait",
            "background_color": "#0b0c10",
            "theme_color": "#0b0c10",
            "icons": [
                {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
            ],
        },
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
async def serve_service_worker() -> Response:
    sw_code = """
const CACHE_NAME = 'reelcraft-ai-v1';
self.addEventListener('install', (event) => {
  self.skipWaiting();
});
self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});
self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});
""".strip()
    return Response(content=sw_code, media_type="application/javascript")


def _render_pwa_icon_png(size: int) -> bytes:
    img = Image.new("RGBA", (size, size), (11, 12, 16, 255))
    draw = ImageDraw.Draw(img, "RGBA")
    pad = int(size * 0.08)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=int(size * 0.24),
        fill=(220, 39, 67, 255),
        outline=(255, 140, 66, 255),
        width=max(3, size // 48),
    )
    c = size // 2
    r = int(size * 0.28)
    draw.ellipse([c - r, c - r, c + r, c + r], fill=(255, 255, 255, 42))
    pts = [
        (c - int(size * 0.10), c - int(size * 0.16)),
        (c - int(size * 0.10), c + int(size * 0.16)),
        (c + int(size * 0.17), c),
    ]
    draw.polygon(pts, fill=(255, 255, 255, 250))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@app.get("/icon-192.png")
async def serve_icon_192() -> Response:
    return Response(content=_render_pwa_icon_png(192), media_type="image/png")


@app.get("/icon-512.png")
async def serve_icon_512() -> Response:
    return Response(content=_render_pwa_icon_png(512), media_type="image/png")


@app.get("/api/ollama/status")
async def ollama_status_endpoint(ollama_url: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    return await get_ollama_status(ollama_url)


@app.get("/api/config")
async def get_config() -> Dict[str, Any]:
    samples = await asyncio.to_thread(ensure_sample_videos)
    bgm_tracks = await asyncio.to_thread(ensure_background_music_tracks)
    ollama_info = await get_ollama_status()
    return {
        "app_name": "ReelCraft AI",
        "presets": list(BEAUTIFY_PRESETS.values()),
        "fancy_text_styles": [
            {"id": v["id"], "name": v["name"]} for v in FANCY_TEXT_STYLES.values()
        ],
        "categories": CREATOR_AND_BUSINESS_CATEGORIES,
        "bgm_tracks": bgm_tracks,
        "samples": samples,
        "ollama": ollama_info,
        "public_mode": PUBLIC_MODE,
        "direct_ig_enabled": DIRECT_IG_ENABLED,
        "direct_ig_session": get_direct_ig_session() if DIRECT_IG_ENABLED else {"connected": False},
        "has_ffmpeg_audio": bool(get_ffmpeg_binary()),
        "has_env_gemini_key": bool(os.getenv("GEMINI_API_KEY")),
        "has_env_ig_credentials": bool(os.getenv("IG_USER_ID") and os.getenv("IG_ACCESS_TOKEN")),
        "published_reels": [] if PUBLIC_MODE else load_published_reels(),
    }


@app.get("/api/instagram/status")
async def ig_direct_status() -> Dict[str, Any]:
    if not DIRECT_IG_ENABLED:
        return {"connected": False, "disabled": True}
    return get_direct_ig_session()


@app.post("/api/instagram/connect-direct")
async def ig_connect_direct(request: Request, req: DirectInstagramConnectRequest) -> Dict[str, Any]:
    _check_rate_limit(request, max_hits=10, window_sec=300)
    if not DIRECT_IG_ENABLED:
        raise HTTPException(
            status_code=403,
            detail="Direct server login is disabled in public multi-user mode for your security. Please use Download or Share to Instagram App on your phone.",
        )
    try:
        result = await connect_direct_instagram(
            username=req.username,
            password=req.password,
            sessionid=req.sessionid,
            verification_code=req.verification_code,
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/instagram/disconnect-direct")
async def ig_disconnect_direct() -> Dict[str, Any]:
    if not DIRECT_IG_ENABLED:
        return {"connected": False}
    return disconnect_direct_ig_session()


@app.post("/api/one-click-magic")
async def one_click_magic(
    request: Request,
    file: Optional[UploadFile] = File(default=None),
    custom_audio_file: Optional[UploadFile] = File(default=None),
    video_url: str = Form(default=""),
    sample_id: Optional[str] = Form(default=None),
    business_name: str = Form(default=""),
    business_type: str = Form(default=""),
    user_goal: str = Form(default=""),
    website_link: str = Form(default=""),
    crop_mode: str = Form(default="smart_crop"),
    bgm_track_id: str = Form(default="bollywood_romantic"),
    audio_mix_mode: str = Form(default="mix_background"),
    bgm_volume: float = Form(default=0.38),
    custom_overlay_text: str = Form(default=""),
    fancy_text_style: str = Form(default="neon_script"),
    fancy_text_position: str = Form(default="center"),
    generate_versions: bool = Form(default=False),
    auto_publish: bool = Form(default=False),
    gemini_api_key: str = Form(default=""),
    ai_engine: str = Form(default="auto"),
    ollama_url: str = Form(default=""),
    ollama_model: str = Form(default=""),
    ig_handle: str = Form(default=""),
    ig_user_id: str = Form(default=""),
    ig_access_token: str = Form(default=""),
    public_video_url: str = Form(default=""),
) -> Dict[str, Any]:
    """
    1-Click Autopilot Pipeline with Bollywood/Hollywood Background Music & Multi-Version Suggestion.
    """
    _check_rate_limit(request, max_hits=20, window_sec=300)
    t0 = time.time()
    job_id = f"reel_{uuid.uuid4().hex[:10]}"

    samples = await asyncio.to_thread(ensure_sample_videos)
    await asyncio.to_thread(ensure_background_music_tracks)
    video_path: Optional[Path] = None
    original_url = ""
    filename_hint = ""
    custom_audio_path: Optional[str] = None

    if custom_audio_file and custom_audio_file.filename:
        audio_bytes = await custom_audio_file.read()
        if len(audio_bytes) > 25 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Custom audio file exceeds 25 MB limit.")
        a_ext = Path(custom_audio_file.filename).suffix.lower() or ".mp3"
        if a_ext not in (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".mp4"):
            a_ext = ".mp3"
        saved_audio = MUSIC_DIR / f"{job_id}_custom_song{a_ext}"
        with open(saved_audio, "wb") as af:
            af.write(audio_bytes)
        custom_audio_path = str(saved_audio)
        bgm_track_id = "custom"

    if file and file.filename:
        content = await file.read()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Uploaded video exceeds the 100 MB safety limit.")
        ext = Path(file.filename).suffix.lower() or ".mp4"
        if ext not in (".mp4", ".mov", ".webm", ".avi", ".mkv", ".m4v"):
            ext = ".mp4"
        saved_name = f"{job_id}_raw{ext}"
        video_path = UPLOADS_DIR / saved_name
        with open(video_path, "wb") as out_f:
            out_f.write(content)
        original_url = f"/media/uploads/{saved_name}"
        filename_hint = file.filename
    elif video_url.strip():
        try:
            dl_info = await asyncio.to_thread(download_video_from_url, video_url.strip(), job_id)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Video URL download failed: {exc}")
        video_path = dl_info["path"]
        original_url = dl_info["url"]
        filename_hint = dl_info.get("title") or video_url.strip()
        if not user_goal.strip() and dl_info.get("title"):
            user_goal = dl_info["title"]
        if not business_name.strip() and dl_info.get("uploader"):
            business_name = dl_info["uploader"]
    elif sample_id:
        matched = next((s for s in samples if s["id"] == sample_id), None) or samples[0]
        video_path = Path(matched["path"])
        original_url = matched["url"]
        filename_hint = matched["filename"]
        if not business_name.strip():
            business_name = matched["business_name"]
        if not business_type.strip() or business_type == "auto":
            business_type = matched["business_type"]
    else:
        matched = samples[0]
        video_path = Path(matched["path"])
        original_url = matched["url"]
        filename_hint = matched["filename"]
        if not business_name.strip():
            business_name = matched["business_name"]
        if not business_type.strip() or business_type == "auto":
            business_type = matched["business_type"]

    if not video_path or not video_path.exists():
        raise HTTPException(status_code=400, detail="Video file could not be loaded.")

    # Step 1: OpenCV Technical & Visual Frame Analysis (non-blocking)
    tech_info = await asyncio.to_thread(analyze_video_technical, str(video_path))

    # Step 2: AI Video Understanding (Ollama Free Local LLM / Gemini 2.5 Flash / Smart Vision)
    ai_plan_v1 = await analyze_video_with_gemini(
        technical_info=tech_info,
        business_name=business_name,
        business_type=business_type if business_type != "auto" else "",
        user_goal=user_goal,
        filename_hint=filename_hint,
        api_key=gemini_api_key,
        ai_engine=ai_engine,
        ollama_url=ollama_url,
        ollama_model=ollama_model,
    )
    ai_plan_v1["bgm_track_id"] = bgm_track_id
    ai_plan_v1["custom_overlay_text"] = custom_overlay_text
    ai_plan_v1["fancy_text_style"] = fancy_text_style
    ai_plan_v1["fancy_text_position"] = fancy_text_position

    clean_website_link = website_link.strip()
    if clean_website_link:
        if not clean_website_link.startswith(("http://", "https://")):
            clean_website_link = f"https://{clean_website_link}"
        existing_cap = (ai_plan_v1.get("instagram_caption") or "").strip()
        if clean_website_link not in existing_cap:
            ai_plan_v1["instagram_caption"] = f"{existing_cap}\n\n🔗 Visit: {clean_website_link}".strip()
    ai_plan_v1["website_link"] = clean_website_link

    resolved_biz_name = business_name.strip() or ai_plan_v1.get("detected_business_type", "Creator Studio")
    preset_v1 = ai_plan_v1.get("recommended_preset", "warm_glow")

    # Step 3: Render Version 1 (Viral Hook Cut) in worker thread
    render_v1 = await asyncio.to_thread(
        render_beautified_reel,
        str(video_path),
        f"{job_id}_v1",
        preset_v1,
        crop_mode,
        ai_plan_v1["trim_start"],
        ai_plan_v1["trim_end"],
        ai_plan_v1["hook_text"],
        resolved_biz_name,
        ai_plan_v1["timed_captions"],
        ai_plan_v1["cta_badge"],
        tech_info.get("auto_corrections"),
        bgm_track_id,
        custom_audio_path,
        audio_mix_mode,
        bgm_volume,
        custom_overlay_text,
        fancy_text_style,
        fancy_text_position,
    )

    thumbnails_v1 = await asyncio.to_thread(
        generate_thumbnails,
        str(video_path),
        f"{job_id}_v1",
        tech_info.get("best_thumbnail_timestamps", [0.5, 1.5, 2.5]),
        ai_plan_v1["thumbnail_headline"],
        ai_plan_v1["thumbnail_badge"],
        resolved_biz_name,
        preset_v1,
    )

    versions_list: List[Dict[str, Any]] = [
        {
            "version_id": "v1",
            "version_title": "🔥 Version 1: Viral Hook Cut (Recommended)",
            "version_subtitle": f"9:16 {crop_mode.replace('_', ' ').title()} • {bgm_track_id.replace('_', ' ').title()}",
            "crop_mode": crop_mode,
            "bgm_track_id": bgm_track_id,
            "ai_plan": ai_plan_v1,
            "render": render_v1,
            "thumbnails": thumbnails_v1,
            "selected_thumbnail": thumbnails_v1[0]["url"] if thumbnails_v1 else "",
            "custom_adjustments": tech_info.get("auto_corrections"),
        }
    ]

    # Step 4: Optionally Generate Suggested Version 2 (Aesthetic Story & Cinema Cut with complementary Bollywood/Hollywood BGM)
    if generate_versions:
        ai_plan_v2 = build_alternate_version_plan(
            primary_plan=ai_plan_v1,
            technical_info=tech_info,
            business_name=resolved_biz_name,
        )
        bgm_alt_map = {
            "bollywood_romantic": "hollywood_cinematic",
            "bollywood_party": "bollywood_romantic",
            "hollywood_cinematic": "bollywood_romantic",
            "hollywood_pop": "bollywood_party",
            "lofi_chill": "acoustic_unplugged",
            "acoustic_unplugged": "bollywood_romantic",
            "none": "none",
            "custom": "custom",
        }
        bgm_v2 = bgm_alt_map.get(bgm_track_id, "hollywood_cinematic")
        ai_plan_v2["bgm_track_id"] = bgm_v2

        alt_fancy_style = "gold_luxury" if fancy_text_style == "neon_script" else "bollywood_filmy"
        ai_plan_v2["custom_overlay_text"] = custom_overlay_text
        ai_plan_v2["fancy_text_style"] = alt_fancy_style
        ai_plan_v2["fancy_text_position"] = fancy_text_position

        preset_v2 = ai_plan_v2.get("recommended_preset", "luxury_cinema")
        crop_v2 = "cinema_blur" if crop_mode == "smart_crop" else "smart_crop"

        render_v2 = await asyncio.to_thread(
            render_beautified_reel,
            str(video_path),
            f"{job_id}_v2",
            preset_v2,
            crop_v2,
            ai_plan_v2["trim_start"],
            ai_plan_v2["trim_end"],
            ai_plan_v2["hook_text"],
            resolved_biz_name,
            ai_plan_v2["timed_captions"],
            ai_plan_v2["cta_badge"],
            tech_info.get("auto_corrections"),
            bgm_v2,
            custom_audio_path,
            audio_mix_mode,
            bgm_volume,
            custom_overlay_text,
            alt_fancy_style,
            fancy_text_position,
        )
        thumbnails_v2 = await asyncio.to_thread(
            generate_thumbnails,
            str(video_path),
            f"{job_id}_v2",
            list(reversed(tech_info.get("best_thumbnail_timestamps", [0.5, 1.5, 2.5]))),
            ai_plan_v2["thumbnail_headline"],
            ai_plan_v2["thumbnail_badge"],
            resolved_biz_name,
            preset_v2,
        )
        versions_list.append(
            {
                "version_id": "v2",
                "version_title": "✨ Version 2: Aesthetic Story & Cinema Cut",
                "version_subtitle": f"9:16 {crop_v2.replace('_', ' ').title()} • {bgm_v2.replace('_', ' ').title()}",
                "crop_mode": crop_v2,
                "bgm_track_id": bgm_v2,
                "ai_plan": ai_plan_v2,
                "render": render_v2,
                "thumbnails": thumbnails_v2,
                "selected_thumbnail": thumbnails_v2[1]["url"] if len(thumbnails_v2) > 1 else (thumbnails_v2[0]["url"] if thumbnails_v2 else ""),
                "custom_adjustments": tech_info.get("auto_corrections"),
            }
        )

    tech_clean = {k: v for k, v in tech_info.items() if k != "sampled_frames_b64"}

    job_payload: Dict[str, Any] = {
        "job_id": job_id,
        "video_path": str(video_path),
        "custom_audio_path": custom_audio_path,
        "bgm_track_id": bgm_track_id,
        "audio_mix_mode": audio_mix_mode,
        "bgm_volume": bgm_volume,
        "original_url": original_url,
        "website_link": clean_website_link,
        "business_name": resolved_biz_name,
        "business_type": ai_plan_v1.get("detected_business_type", business_type),
        "crop_mode": crop_mode,
        "technical": tech_clean,
        "ai_plan": ai_plan_v1,
        "render": render_v1,
        "thumbnails": thumbnails_v1,
        "selected_thumbnail": thumbnails_v1[0]["url"] if thumbnails_v1 else "",
        "custom_adjustments": tech_info.get("auto_corrections"),
        "versions": versions_list,
        "active_version_id": "v1",
        "elapsed_seconds": round(time.time() - t0, 2),
    }

    JOBS_STORE[job_id] = job_payload

    # Step 5: Auto-Publish if requested
    published_record = None
    if auto_publish:
        published_record = await publish_reel_to_instagram(
            job_data=job_payload,
            caption=ai_plan_v1["instagram_caption"],
            hashtags=ai_plan_v1["hashtags"],
            selected_thumbnail_url=job_payload["selected_thumbnail"],
            business_name=resolved_biz_name,
            ig_handle=ig_handle,
            ig_user_id=ig_user_id,
            ig_access_token=ig_access_token,
            public_video_url=public_video_url,
        )
        job_payload["published_record"] = published_record

    return job_payload


@app.post("/api/free-text-edit")
async def free_text_edit_reel(req: FreeTextEditRequest) -> Dict[str, Any]:
    """
    Edit the active video using plain-English free text instructions (trim part of video,
    adjust brightness/warmth/filter, update hook/subtitles/thumbnail headline/caption)
    and optionally publish immediately!
    """
    job = JOBS_STORE.get(req.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Session expired or job not found. Please process a video first.")

    if not req.edit_instruction.strip():
        raise HTTPException(status_code=400, detail="Please enter an edit instruction.")

    edit_res = await apply_free_text_edit_with_ai(
        current_plan=job["ai_plan"],
        technical_info=job["technical"],
        edit_instruction=req.edit_instruction,
        current_crop_mode=job.get("crop_mode", "smart_crop"),
        current_adjustments=job.get("custom_adjustments"),
        business_name=job.get("business_name", ""),
        api_key=req.gemini_api_key,
        ai_engine=req.ai_engine,
        ollama_url=req.ollama_url,
        ollama_model=req.ollama_model,
    )

    updated_plan = edit_res["ai_plan"]
    new_crop = edit_res["crop_mode"]
    new_adj = edit_res["custom_adjustments"]
    new_bgm = updated_plan.get("bgm_track_id") or job.get("bgm_track_id", "none")
    new_fancy_txt = updated_plan.get("custom_overlay_text", job.get("ai_plan", {}).get("custom_overlay_text", ""))
    new_fancy_style = updated_plan.get("fancy_text_style", job.get("ai_plan", {}).get("fancy_text_style", "neon_script"))
    new_fancy_pos = updated_plan.get("fancy_text_position", job.get("ai_plan", {}).get("fancy_text_position", "center"))
    sub_id = f"{req.job_id}_edit_{uuid.uuid4().hex[:4]}"

    render_info = await asyncio.to_thread(
        render_beautified_reel,
        job["video_path"],
        sub_id,
        updated_plan["recommended_preset"],
        new_crop,
        updated_plan["trim_start"],
        updated_plan["trim_end"],
        updated_plan["hook_text"],
        job["business_name"],
        updated_plan["timed_captions"],
        updated_plan["cta_badge"],
        new_adj,
        new_bgm,
        job.get("custom_audio_path"),
        job.get("audio_mix_mode", "mix_background"),
        float(job.get("bgm_volume", 0.38)),
        new_fancy_txt,
        new_fancy_style,
        new_fancy_pos,
    )

    thumbnails = await asyncio.to_thread(
        generate_thumbnails,
        job["video_path"],
        sub_id,
        job["technical"].get("best_thumbnail_timestamps", [0.5, 1.5, 2.5]),
        updated_plan["thumbnail_headline"],
        updated_plan["thumbnail_badge"],
        job["business_name"],
        updated_plan["recommended_preset"],
    )

    job["ai_plan"] = updated_plan
    job["crop_mode"] = new_crop
    job["bgm_track_id"] = new_bgm
    job["custom_adjustments"] = new_adj
    job["render"] = render_info
    job["thumbnails"] = thumbnails
    job["selected_thumbnail"] = thumbnails[0]["url"] if thumbnails else ""
    job["last_edit_summary"] = edit_res["edit_summary"]

    # Also save as a new selectable version tab so the user can compare their edited version with V1 & V2!
    ver_num = len(job.get("versions", [])) + 1
    new_ver_id = f"v{ver_num}"
    new_ver_obj = {
        "version_id": new_ver_id,
        "version_title": f"🪄 Version {ver_num}: Custom AI Edit",
        "version_subtitle": edit_res["edit_summary"][:65],
        "crop_mode": new_crop,
        "bgm_track_id": new_bgm,
        "ai_plan": updated_plan,
        "render": render_info,
        "thumbnails": thumbnails,
        "selected_thumbnail": job["selected_thumbnail"],
        "custom_adjustments": new_adj,
    }
    if "versions" not in job:
        job["versions"] = []
    job["versions"].append(new_ver_obj)
    job["active_version_id"] = new_ver_id

    if req.auto_publish:
        published_record = await publish_reel_to_instagram(
            job_data=job,
            caption=updated_plan["instagram_caption"],
            hashtags=updated_plan["hashtags"],
            selected_thumbnail_url=job["selected_thumbnail"],
            business_name=job["business_name"],
            ig_handle=req.ig_handle,
        )
        job["published_record"] = published_record

    return job


@app.post("/api/rerender")
async def rerender_reel(req: RerenderRequest) -> Dict[str, Any]:
    job = JOBS_STORE.get(req.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Session expired or job not found. Please process the video again.")

    video_path = job["video_path"]
    sub_id = f"{req.job_id}_{uuid.uuid4().hex[:4]}"

    render_info = await asyncio.to_thread(
        render_beautified_reel,
        video_path,
        sub_id,
        req.preset_id,
        req.crop_mode,
        req.trim_start,
        req.trim_end,
        req.hook_text,
        req.business_name or job["business_name"],
        req.timed_captions,
        req.cta_badge,
        req.custom_adjustments or job.get("custom_adjustments"),
        req.bgm_track_id,
        job.get("custom_audio_path"),
        req.audio_mix_mode,
        req.bgm_volume,
        req.custom_overlay_text,
        req.fancy_text_style,
        req.fancy_text_position,
    )

    thumbnails = await asyncio.to_thread(
        generate_thumbnails,
        video_path,
        sub_id,
        job["technical"].get("best_thumbnail_timestamps", [0.5, 1.5, 2.5]),
        req.thumbnail_headline or job["ai_plan"]["thumbnail_headline"],
        req.thumbnail_badge or job["ai_plan"]["thumbnail_badge"],
        req.business_name or job["business_name"],
        req.preset_id,
    )

    job["render"] = render_info
    job["thumbnails"] = thumbnails
    job["crop_mode"] = req.crop_mode
    job["bgm_track_id"] = req.bgm_track_id
    job["audio_mix_mode"] = req.audio_mix_mode
    job["bgm_volume"] = req.bgm_volume
    job["business_name"] = req.business_name or job["business_name"]
    if req.custom_adjustments:
        job["custom_adjustments"] = req.custom_adjustments
    job["ai_plan"]["recommended_preset"] = req.preset_id
    job["ai_plan"]["bgm_track_id"] = req.bgm_track_id
    job["ai_plan"]["custom_overlay_text"] = req.custom_overlay_text
    job["ai_plan"]["fancy_text_style"] = req.fancy_text_style
    job["ai_plan"]["fancy_text_position"] = req.fancy_text_position
    job["ai_plan"]["trim_start"] = req.trim_start
    job["ai_plan"]["trim_end"] = req.trim_end
    job["ai_plan"]["hook_text"] = req.hook_text
    job["ai_plan"]["cta_badge"] = req.cta_badge
    job["ai_plan"]["thumbnail_headline"] = req.thumbnail_headline
    job["ai_plan"]["thumbnail_badge"] = req.thumbnail_badge
    job["ai_plan"]["timed_captions"] = req.timed_captions

    return job


@app.post("/api/publish")
async def publish_endpoint(request: Request, req: PublishRequest) -> Dict[str, Any]:
    _check_rate_limit(request, max_hits=15, window_sec=300)
    if not DIRECT_IG_ENABLED and not (req.ig_user_id and req.ig_access_token):
        raise HTTPException(
            status_code=403,
            detail="Shared server-side Instagram upload is disabled in public mode for privacy. Tap Download Reel or Share to open Instagram directly on your phone.",
        )
    job = JOBS_STORE.get(req.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    if req.job_id in ACTIVE_PUBLISH_JOBS:
        raise HTTPException(
            status_code=409,
            detail="This Reel is already being published to Instagram right now. Please wait for the upload to reach 100%.",
        )

    ACTIVE_PUBLISH_JOBS.add(req.job_id)
    try:
        final_caption = req.caption.strip()
        w_link = (job.get("website_link") or "").strip()
        if w_link and w_link not in final_caption:
            final_caption = f"{final_caption}\n\n🔗 Visit: {w_link}".strip()
        record = await publish_reel_to_instagram(
            job_data=job,
            caption=final_caption,
            hashtags=req.hashtags,
            selected_thumbnail_url=req.selected_thumbnail_url,
            business_name=req.business_name,
            ig_handle=req.ig_handle,
            ig_user_id=req.ig_user_id,
            ig_access_token=req.ig_access_token,
            public_video_url=req.public_video_url,
            public_cover_url=req.public_cover_url,
        )
        job["published_record"] = record
        return record
    finally:
        ACTIVE_PUBLISH_JOBS.discard(req.job_id)


@app.get("/api/published")
async def list_published() -> Dict[str, Any]:
    return {"items": load_published_reels()}


@app.post("/api/published/clear")
async def clear_published_endpoint() -> Dict[str, Any]:
    return clear_published_reels()
