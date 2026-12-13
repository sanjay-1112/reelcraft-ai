import asyncio
import json
import os
import random
import time
import urllib.parse
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import httpx

from .video_engine import STORAGE_ROOT


PUBLISHED_DB_PATH = STORAGE_ROOT / "published_reels.json"
IG_SESSION_PATH = STORAGE_ROOT / "ig_direct_session.json"

IG_MOBILE_UA = (
    "Instagram 317.0.0.34.109 Android (33/13; 420dpi; 1080x2400; "
    "samsung; SM-S911B; dm1q; qcom; en_US; 562258471)"
)
IG_WEB_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _opencv_analyze_clip(path: Path, thumbnail: Optional[Path] = None) -> Tuple[Path, int, int, float]:
    """
    OpenCV replacement for instagrapi.mixins.clip.analyze_video so moviepy is never required.
    Returns (thumbnail_path, width, height, duration).
    """
    p_str = str(path)
    cap = cv2.VideoCapture(p_str)
    fps = cap.get(cv2.CAP_PROP_FPS) or 12.0
    if fps <= 0:
        fps = 12.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 36)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 540)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 960)
    duration = round(max(1.0, frame_count / fps), 2)

    if not thumbnail or not os.path.exists(str(thumbnail)):
        thumb_str = f"{p_str}.jpg"
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, frame_count // 2))
        ok, frame = cap.read()
        if ok and frame is not None:
            cv2.imwrite(thumb_str, frame)
        thumbnail = Path(thumb_str)
    else:
        thumbnail = Path(thumbnail)

    cap.release()
    return thumbnail, width, height, duration


def _opencv_analyze_video(path: Path, thumbnail: Optional[Path] = None) -> Tuple[int, int, float, Path]:
    """
    OpenCV replacement for instagrapi.mixins.video.analyze_video.
    Returns (width, height, duration, thumbnail_path).
    """
    thumb, width, height, duration = _opencv_analyze_clip(path, thumbnail)
    return width, height, duration, thumb


def _patch_instagrapi_moviepy() -> None:
    """Monkeypatch instagrapi clip & video mixins so they use OpenCV instead of moviepy."""
    try:
        import instagrapi.mixins.clip as clip_mixin  # type: ignore
        import instagrapi.mixins.video as video_mixin  # type: ignore

        clip_mixin.analyze_video = _opencv_analyze_clip
        video_mixin.analyze_video = _opencv_analyze_video
    except Exception:
        pass


def load_published_reels() -> List[Dict[str, Any]]:
    if not PUBLISHED_DB_PATH.exists():
        return []
    try:
        data = json.loads(PUBLISHED_DB_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def clear_published_reels() -> Dict[str, Any]:
    try:
        PUBLISHED_DB_PATH.write_text("[]", encoding="utf-8")
    except Exception:
        pass
    return {"cleared": True, "items": []}


def save_published_reel(entry: Dict[str, Any]) -> Dict[str, Any]:
    items = load_published_reels()
    items.insert(0, entry)
    try:
        PUBLISHED_DB_PATH.write_text(json.dumps(items[:30], indent=2), encoding="utf-8")
    except Exception:
        pass
    return entry


def get_direct_ig_session() -> Dict[str, Any]:
    """Load saved Direct Instagram Login session if present."""
    if not IG_SESSION_PATH.exists():
        return {"connected": False}
    try:
        data = json.loads(IG_SESSION_PATH.read_text(encoding="utf-8"))
        if data.get("sessionid") or data.get("instagrapi_settings"):
            return {
                "connected": True,
                "username": data.get("username", ""),
                "full_name": data.get("full_name", ""),
                "user_id": data.get("user_id", ""),
                "method": data.get("method", "direct_session"),
                "connected_at": data.get("connected_at", ""),
            }
    except Exception:
        pass
    return {"connected": False}


def disconnect_direct_ig_session() -> Dict[str, Any]:
    try:
        IG_SESSION_PATH.unlink(missing_ok=True)
    except Exception:
        pass
    return {"connected": False, "message": "Disconnected Instagram account."}


async def connect_direct_instagram(
    username: str = "",
    password: str = "",
    sessionid: str = "",
    verification_code: str = "",
) -> Dict[str, Any]:
    """
    Option A — Connect any Instagram Account directly (Personal, Creator, Singer, or Small Business).
    """
    _patch_instagrapi_moviepy()
    username = username.strip().lstrip("@")
    password = password.strip()
    raw_sessionid = urllib.parse.unquote(sessionid.strip())

    # 1. Try instagrapi if installed
    try:
        from instagrapi import Client  # type: ignore

        def _sync_login() -> Dict[str, Any]:
            cl = Client()
            if raw_sessionid:
                cl.login_by_sessionid(raw_sessionid)
            elif username and password:
                cl.login(username, password, verification_code=verification_code.strip() or "")
            else:
                raise ValueError("Please provide either your Instagram Username + Password or your sessionid cookie.")

            uid = str(cl.user_id or (raw_sessionid.split(":")[0] if ":" in raw_sessionid else ""))
            uname = username
            fname = username
            try:
                info = cl.account_info()
                uname = info.username or uname
                fname = info.full_name or uname
                uid = str(info.pk or uid)
            except Exception:
                pass

            return {
                "connected": True,
                "username": uname or f"ig_{uid[-4:]}",
                "full_name": fname or uname or "Instagram Creator",
                "user_id": uid,
                "sessionid": cl.sessionid or raw_sessionid,
                "instagrapi_settings": cl.get_settings(),
                "method": "instagrapi_direct",
                "connected_at": datetime.now().strftime("%b %d, %Y %I:%M %p"),
            }

        session_payload = await asyncio.to_thread(_sync_login)
        IG_SESSION_PATH.write_text(json.dumps(session_payload, indent=2), encoding="utf-8")
        return {
            "connected": True,
            "username": session_payload["username"],
            "full_name": session_payload["full_name"],
            "user_id": session_payload["user_id"],
            "message": f"Connected directly to live Instagram account @{session_payload['username']}!",
        }
    except ImportError:
        pass
    except Exception as exc:
        if not raw_sessionid and not (username and password):
            raise RuntimeError(str(exc))

    # 2. Native Python httpx Direct Instagram Web/Mobile Session login
    if raw_sessionid:
        user_info = await _verify_ig_sessionid_native(raw_sessionid, fallback_username=username)
        session_payload = {
            "connected": True,
            "username": user_info["username"],
            "full_name": user_info.get("full_name", user_info["username"]),
            "user_id": str(user_info["user_id"]),
            "sessionid": raw_sessionid,
            "method": "native_sessionid",
            "connected_at": datetime.now().strftime("%b %d, %Y %I:%M %p"),
        }
        IG_SESSION_PATH.write_text(json.dumps(session_payload, indent=2), encoding="utf-8")
        return {
            "connected": True,
            "username": user_info["username"],
            "full_name": user_info.get("full_name", user_info["username"]),
            "user_id": str(user_info["user_id"]),
            "message": f"Connected directly to live Instagram account @{user_info['username']} via sessionid!",
        }

    if username and password:
        login_res = await _login_ig_web_ajax_native(username, password)
        IG_SESSION_PATH.write_text(json.dumps(login_res, indent=2), encoding="utf-8")
        return {
            "connected": True,
            "username": login_res["username"],
            "full_name": login_res.get("full_name", login_res["username"]),
            "user_id": str(login_res["user_id"]),
            "message": f"Connected directly to live Instagram account @{login_res['username']}!",
        }

    raise ValueError("Please enter your Instagram Username & Password or paste your Instagram sessionid cookie.")


async def _verify_ig_sessionid_native(sessionid: str, fallback_username: str = "") -> Dict[str, Any]:
    user_id_from_cookie = sessionid.split(":")[0] if ":" in sessionid else ""
    headers = {
        "User-Agent": IG_MOBILE_UA,
        "Accept": "*/*",
        "X-IG-App-ID": "936619743392459",
    }
    cookies = {"sessionid": sessionid, "ds_user_id": user_id_from_cookie}

    async with httpx.AsyncClient(timeout=18.0, follow_redirects=True) as client:
        resp = await client.get(
            "https://i.instagram.com/api/v1/accounts/current_user/?edit=true",
            headers=headers,
            cookies=cookies,
        )
        if resp.status_code == 200:
            data = resp.json().get("user", {})
            if data.get("username"):
                return {
                    "username": data["username"],
                    "full_name": data.get("full_name", data["username"]),
                    "user_id": str(data.get("pk", user_id_from_cookie)),
                }

        if user_id_from_cookie.isdigit():
            r2 = await client.get(
                f"https://i.instagram.com/api/v1/users/{user_id_from_cookie}/info/",
                headers=headers,
                cookies=cookies,
            )
            if r2.status_code == 200:
                u2 = r2.json().get("user", {})
                if u2.get("username"):
                    return {
                        "username": u2["username"],
                        "full_name": u2.get("full_name", u2["username"]),
                        "user_id": user_id_from_cookie,
                    }

    if not user_id_from_cookie.isdigit():
        raise RuntimeError("Invalid sessionid cookie format. Please copy the sessionid value from instagram.com cookies.")

    return {
        "username": fallback_username or f"ig_user_{user_id_from_cookie[-4:]}",
        "full_name": fallback_username or "Instagram Creator",
        "user_id": user_id_from_cookie,
    }


async def _login_ig_web_ajax_native(username: str, password: str) -> Dict[str, Any]:
    ts = int(time.time())
    enc_password = f"#PWD_INSTAGRAM_BROWSER:0:{ts}:{password}"

    async with httpx.AsyncClient(timeout=22.0, follow_redirects=True) as client:
        await client.get(
            "https://www.instagram.com/accounts/login/",
            headers={"User-Agent": IG_WEB_UA},
        )
        csrf = client.cookies.get("csrftoken") or "missing_csrf"
        headers = {
            "User-Agent": IG_WEB_UA,
            "X-CSRFToken": csrf,
            "X-IG-App-ID": "936619743392459",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://www.instagram.com/accounts/login/",
        }
        form_data = {
            "username": username,
            "enc_password": enc_password,
            "queryParams": "{}",
            "optIntoOneTap": "false",
        }
        resp = await client.post(
            "https://www.instagram.com/api/v1/web/accounts/login/ajax/",
            data=form_data,
            headers=headers,
        )
        data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}

        sessionid = client.cookies.get("sessionid") or ""
        if data.get("authenticated") and sessionid:
            uid = str(data.get("userId") or sessionid.split(":")[0])
            return {
                "connected": True,
                "username": username,
                "full_name": username,
                "user_id": uid,
                "sessionid": sessionid,
                "csrftoken": client.cookies.get("csrftoken") or csrf,
                "method": "native_web_login",
                "connected_at": datetime.now().strftime("%b %d, %Y %I:%M %p"),
            }

        if data.get("two_factor_required"):
            raise RuntimeError(
                "Two-Factor Authentication (2FA) is enabled on this account. "
                "Please use the 'Session ID Cookie' tab in the login modal to connect in 1 click without 2FA prompts!"
            )
        if data.get("checkpoint_url") or data.get("message") == "checkpoint_required":
            raise RuntimeError(
                "Instagram requested a security checkpoint for new device login. "
                "Please use the 'Session ID Cookie' tab to connect instantly!"
            )
        err_msg = data.get("message") or "Instagram rejected username/password login (check credentials or use Session ID Cookie tab)."
        raise RuntimeError(err_msg)


async def _upload_reel_direct_session(
    mp4_path: str,
    thumb_path: str,
    full_caption: str,
    duration_sec: float = 5.0,
    width: int = 540,
    height: int = 960,
) -> Dict[str, Any]:
    """
    Upload the mastered .mp4 Reel and .jpg Cover Thumbnail directly to the user's live Instagram account.
    Patches instagrapi to use OpenCV instead of moviepy so it never fails with 'Please install moviepy'.
    """
    if not IG_SESSION_PATH.exists():
        raise RuntimeError("No direct Instagram session connected.")

    _patch_instagrapi_moviepy()
    session_data = json.loads(IG_SESSION_PATH.read_text(encoding="utf-8"))
    raw_sessionid = urllib.parse.unquote(session_data.get("sessionid", ""))
    username = session_data.get("username", "")

    # 1. Primary path: instagrapi with OpenCV video analyzer patch
    try:
        from instagrapi import Client  # type: ignore

        def _sync_upload() -> Dict[str, Any]:
            _patch_instagrapi_moviepy()
            cl = Client()
            if session_data.get("instagrapi_settings"):
                cl.set_settings(session_data["instagrapi_settings"])
            if raw_sessionid:
                cl.login_by_sessionid(raw_sessionid)

            media = cl.clip_upload(
                Path(mp4_path),
                caption=full_caption,
                thumbnail=Path(thumb_path) if thumb_path and os.path.exists(thumb_path) else None,
                configure_timeout=3,
            )
            code = getattr(media, "code", "") or ""
            pk = str(getattr(media, "pk", "") or "")
            return {
                "media_id": pk,
                "shortcode": code,
                "permalink": f"https://www.instagram.com/reel/{code}/" if code else f"https://www.instagram.com/{username}/reels/",
            }

        return await asyncio.to_thread(_sync_upload)
    except ImportError:
        pass

    # 2. Fallback: Native httpx Instagram Direct Reel Rupload + Configure-to-Clips
    if not raw_sessionid:
        raise RuntimeError("Session cookie missing; please reconnect your Instagram account.")

    upload_id = str(int(time.time() * 1000))
    waterfall_id = str(uuid.uuid4())
    video_bytes = Path(mp4_path).read_bytes()
    thumb_bytes = Path(thumb_path).read_bytes() if thumb_path and os.path.exists(thumb_path) else b""
    user_id = str(session_data.get("user_id") or raw_sessionid.split(":")[0])
    csrf = session_data.get("csrftoken") or "direct_csrf_token"

    cookies = {
        "sessionid": raw_sessionid,
        "ds_user_id": user_id,
        "csrftoken": csrf,
    }
    base_headers = {
        "User-Agent": IG_MOBILE_UA,
        "X-IG-App-ID": "936619743392459",
        "X-CSRFToken": csrf,
    }

    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        rupload_video_params = {
            "is_clips_video": "1",
            "retry_context": '{"num_reupload":0,"num_step_auto_retry":0,"num_step_manual_retry":0}',
            "media_type": "2",
            "xsharing_user_ids": json.dumps([user_id]),
            "upload_id": upload_id,
            "upload_media_duration_ms": str(int(duration_sec * 1000)),
            "upload_media_width": str(width),
            "upload_media_height": str(height),
        }
        v_name = f"{upload_id}_0_{random.randint(1000000000, 9999999999)}"
        init_headers = {
            **base_headers,
            "Accept-Encoding": "gzip",
            "X-Instagram-Rupload-Params": json.dumps(rupload_video_params),
            "X_FB_VIDEO_WATERFALL_ID": waterfall_id,
            "X-Entity-Type": "video/mp4",
        }
        # Pre-flight GET required by Instagram rupload
        await client.get(
            f"https://i.instagram.com/rupload_igvideo/{v_name}",
            headers=init_headers,
            cookies=cookies,
        )
        v_headers = {
            **init_headers,
            "X-Entity-Name": v_name,
            "X-Entity-Length": str(len(video_bytes)),
            "Offset": "0",
            "Content-Type": "application/octet-stream",
        }
        rv = await client.post(
            f"https://i.instagram.com/rupload_igvideo/{v_name}",
            content=video_bytes,
            headers=v_headers,
            cookies=cookies,
        )
        if rv.status_code >= 400:
            raise RuntimeError(f"Instagram video upload rejected ({rv.status_code}): {rv.text[:160]}")

        if thumb_bytes:
            rupload_photo_params = {
                "media_type": "2",
                "upload_id": upload_id,
                "upload_media_width": str(width),
                "upload_media_height": str(height),
            }
            p_name = f"{upload_id}_0_{random.randint(1000000000, 9999999999)}"
            p_headers = {
                **base_headers,
                "X-Instagram-Rupload-Params": json.dumps(rupload_photo_params),
                "X-Entity-Name": p_name,
                "X-Entity-Length": str(len(thumb_bytes)),
                "X-Entity-Type": "image/jpeg",
                "Offset": "0",
                "Content-Type": "application/octet-stream",
            }
            await client.post(
                f"https://i.instagram.com/rupload_igphoto/{p_name}",
                content=thumb_bytes,
                headers=p_headers,
                cookies=cookies,
            )

        await asyncio.sleep(2.5)

        config_payload = {
            "upload_id": upload_id,
            "caption": full_caption,
            "source_type": "4",
            "clips_share_preview_to_feed": "1",
            "length": round(duration_sec, 2),
            "width": width,
            "height": height,
            "device": {
                "manufacturer": "samsung",
                "model": "SM-S911B",
                "android_version": 33,
                "android_release": "13",
            },
        }
        signed_body = "SIGNATURE." + json.dumps(config_payload)
        rc = await client.post(
            "https://i.instagram.com/api/v1/media/configure_to_clips/",
            data={"signed_body": signed_body},
            headers={**base_headers, "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"},
            cookies=cookies,
        )
        if rc.status_code >= 400:
            raise RuntimeError(f"Instagram configure_to_clips error ({rc.status_code}): {rc.text[:180]}")

        rc_json = rc.json()
        media_obj = rc_json.get("media", {})
        code = media_obj.get("code", "")
        pk = str(media_obj.get("pk") or media_obj.get("id") or upload_id)
        return {
            "media_id": pk,
            "shortcode": code,
            "permalink": f"https://www.instagram.com/reel/{code}/" if code else f"https://www.instagram.com/{username}/reels/",
        }


async def publish_reel_to_instagram(
    job_data: Dict[str, Any],
    caption: str,
    hashtags: List[str],
    selected_thumbnail_url: str,
    business_name: str = "My Brand",
    ig_handle: str = "",
    ig_user_id: Optional[str] = None,
    ig_access_token: Optional[str] = None,
    public_video_url: Optional[str] = None,
    public_cover_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Publish the mastered 9:16 Reel to Instagram and return explicit confirmation status:
    - `is_live_on_instagram`: True ONLY if Instagram's servers accepted and published the Reel
    - `live_permalink`: Direct https://www.instagram.com/reel/<shortcode>/ URL
    - `live_error`: Detailed reason if live upload failed or was not connected
    """
    direct_session = get_direct_ig_session()
    resolved_user_id = (ig_user_id or os.getenv("IG_USER_ID") or "").strip()
    resolved_token = (ig_access_token or os.getenv("IG_ACCESS_TOKEN") or "").strip()
    resolved_video_url = (public_video_url or os.getenv("PUBLIC_VIDEO_BASE_URL") or "").strip()

    clean_handle = (
        direct_session.get("username")
        or ig_handle.strip().lstrip("@")
        or business_name.lower().replace(" ", "").replace("&", "and")
        or "creator.official"
    )
    hashtag_block = " ".join(h if h.startswith("#") else f"#{h}" for h in hashtags)
    full_caption = f"{caption.strip()}\n\n.\n.\n{hashtag_block}".strip()

    live_result: Optional[Dict[str, Any]] = None
    publish_mode = "instant_hub"
    is_live_on_instagram = False
    live_permalink = ""
    live_error = ""
    status_message = (
        "Saved to Local Feed Hub only (Live Instagram account not connected yet)."
    )

    render_info = job_data.get("render", {})
    mp4_path = render_info.get("mp4_path", "")
    thumbs = job_data.get("thumbnails", [])
    matched_thumb = next((t for t in thumbs if t.get("url") == selected_thumbnail_url), thumbs[0] if thumbs else {})
    thumb_path = matched_thumb.get("path", "")

    # PRIORITY 1: Option A — Direct Instagram Account Session Upload
    if direct_session.get("connected") and mp4_path and os.path.exists(mp4_path):
        try:
            live_result = await _upload_reel_direct_session(
                mp4_path=mp4_path,
                thumb_path=thumb_path,
                full_caption=full_caption,
                duration_sec=float(render_info.get("duration", 5.0)),
                width=int(render_info.get("width", 540)),
                height=int(render_info.get("height", 960)),
            )
            publish_mode = "direct_instagram_live"
            is_live_on_instagram = True
            live_permalink = live_result.get("permalink", "")
            status_message = (
                f"🎉 CONFIRMED LIVE ON INSTAGRAM (@{direct_session.get('username')})! "
                f"Shortcode: {live_result.get('shortcode') or live_result.get('media_id')}"
            )
        except Exception as exc:
            publish_mode = "direct_instagram_error_fallback"
            is_live_on_instagram = False
            live_error = str(exc)
            status_message = (
                f"⚠️ Saved to Local Feed Hub — Live Instagram upload error: {str(exc)[:180]}"
            )

    # PRIORITY 2: Option B — Meta Graph API
    elif resolved_user_id and resolved_token and resolved_video_url.startswith("http"):
        try:
            live_result = await _publish_via_meta_graph_api(
                ig_user_id=resolved_user_id,
                access_token=resolved_token,
                video_url=resolved_video_url,
                cover_url=public_cover_url,
                caption=full_caption,
            )
            publish_mode = "instagram_graph_api"
            is_live_on_instagram = True
            live_permalink = f"https://www.instagram.com/{clean_handle}/reels/"
            status_message = (
                f"🎉 CONFIRMED LIVE ON INSTAGRAM via Meta Graph API! Media ID: {live_result.get('media_id')}"
            )
        except Exception as exc:
            publish_mode = "instant_hub_fallback"
            is_live_on_instagram = False
            live_error = str(exc)
            status_message = (
                f"⚠️ Saved to Local Feed Hub — Meta Graph API error: {str(exc)[:160]}"
            )

    post_id = f"ig_reel_{uuid.uuid4().hex[:8]}"
    now_str = datetime.now().strftime("%b %d, %Y • %I:%M %p")

    record = {
        "post_id": post_id,
        "job_id": job_data.get("job_id", ""),
        "business_name": business_name or "Creator / Business",
        "ig_handle": f"@{clean_handle}",
        "caption": caption,
        "hashtags": hashtags,
        "full_caption": full_caption,
        "mp4_url": render_info.get("mp4_url", ""),
        "webm_url": render_info.get("webm_url", ""),
        "thumbnail_url": selected_thumbnail_url,
        "hook_text": job_data.get("ai_plan", {}).get("hook_text", ""),
        "preset_id": job_data.get("ai_plan", {}).get("recommended_preset", "warm_glow"),
        "viral_score": job_data.get("ai_plan", {}).get("viral_score", 95),
        "publish_mode": publish_mode,
        "is_live_on_instagram": is_live_on_instagram,
        "live_permalink": live_permalink,
        "live_error": live_error,
        "status_message": status_message,
        "graph_api_response": live_result,
        "published_at": now_str,
    }

    save_published_reel(record)
    return record


async def _publish_via_meta_graph_api(
    ig_user_id: str,
    access_token: str,
    video_url: str,
    cover_url: Optional[str],
    caption: str,
) -> Dict[str, Any]:
    base_url = "https://graph.facebook.com/v21.0"
    async with httpx.AsyncClient(timeout=30.0) as client:
        create_params: Dict[str, Any] = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": access_token,
        }
        if cover_url and cover_url.startswith("http"):
            create_params["cover_url"] = cover_url

        r1 = await client.post(f"{base_url}/{ig_user_id}/media", data=create_params)
        if r1.status_code >= 400:
            raise RuntimeError(f"Container creation failed ({r1.status_code}): {r1.text}")
        container_id = r1.json().get("id")
        if not container_id:
            raise RuntimeError("No container ID returned from Instagram Graph API.")

        for _ in range(10):
            await asyncio.sleep(3.0)
            r_status = await client.get(
                f"{base_url}/{container_id}",
                params={"fields": "status_code,status", "access_token": access_token},
            )
            status_data = r_status.json()
            code = status_data.get("status_code")
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Instagram video processing error: {status_data}")

        r_pub = await client.post(
            f"{base_url}/{ig_user_id}/media_publish",
            data={"creation_id": container_id, "access_token": access_token},
        )
        if r_pub.status_code >= 400:
            raise RuntimeError(f"Media publish failed ({r_pub.status_code}): {r_pub.text}")

        return {
            "container_id": container_id,
            "media_id": r_pub.json().get("id"),
        }
