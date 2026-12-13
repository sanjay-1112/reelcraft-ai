# ⚡ ReelCraft AI (`SMAuto_social_insta`)
**1-Click Raw Video → Beautified Instagram Reel, AI Thumbnails & Auto-Publisher for Small Businesses**

Built for small and micro businesses (cafes, bakeries, boutiques, salons, gyms, local services, and creators) who want to take a simple phone video and let AI handle everything in **1 click**.

---

## ✨ What It Does in 1 Click
1. **OpenCV Visual & Technical Inspection** ([app/video_engine.py](app/video_engine.py)):
   - Scans frame sharpness (`cv2.Laplacian`), brightness, contrast, color saturation, and aspect ratio.
   - Automatically finds the **Top 3 Sharpest & Best-Lit Frames** for thumbnail generation and trims dead start/end frames.
2. **Google Gemini 2.5 Flash Multimodal Video Brain** ([app/gemini_service.py](app/gemini_service.py)):
   - Sends extracted chronological video frames + telemetry to **`gemini-2.5-flash`** (with a built-in zero-config **Smart On-Device Vision AI** fallback so it works immediately out of the box even before adding an API key).
   - Understands what the video shows, detects the business category, selects the ideal color-grading preset, writes a 3-second top hook banner, generates timed synced subtitles, designs a cover headline, and writes a high-converting Instagram caption + 15 niche hashtags.
3. **9:16 Vertical Reel Beautification & Mastering** ([app/video_engine.py](app/video_engine.py)):
   - Converts any horizontal (`16:9` / `4:3`), square (`1:1`), or vertical clip into a **9:16 Vertical Instagram Reel** (`.mp4` + `.webm`) using **Smart 9:16 Full-Screen Fill** or **Cinema Blurred Backdrop**.
   - Applies lighting lift, color vibrancy LUTs (*Warm Artisan Glow*, *Crisp Commercial HD*, *Vibrant Street Pop*, *Luxury Golden Cinema*, *Fresh & Natural Daylight*), sharpening, cinema vignette, burned-in top hook banner, and synced lower-third subtitles.
4. **3 Magazine-Grade AI Cover Thumbnails**:
   - Generates 3 distinct 9:16 cover thumbnails (`.jpg`) from the sharpest frames (*Bold Viral Impact*, *Editorial Boutique Gold*, *Modern Creator Pop*).
5. **1-Click Instagram Publishing** ([app/instagram_service.py](app/instagram_service.py)):
   - Supports direct **Meta / Instagram Graph API v21.0** Reels container creation & publishing (`media_type=REELS`), plus an instant **Live Business Feed Hub & Ready-to-Post Export Pack** (1-click `.mp4`, `.jpg` cover, and caption copy).

---

## 🚀 Quick Start

```powershell
python run.py
```

Then open **http://127.0.0.1:8000** in your browser.
