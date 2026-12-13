# 📱 Free Android App Deployment & 🦙 Ollama Local LLM Guide

## 1. Install & Use as a Free Android App (No Play Store Fee!)

ReelCraft AI is now a **Mobile-First Android PWA (Progressive Web App)** with a native-style bottom navigation bar (`Create`, `Preview`, `AI Edit`, `Feed`) and **1-Tap Share to Android Instagram App**.

### Option A: Use Immediately on Your Android Phone (Same Wi-Fi — \$0)
1. Start the server on your PC:
   ```powershell
   python run.py
   ```
   It prints your local Wi-Fi URL (for example: `http://192.168.1.15:8088`).
2. Open that URL in **Chrome on your Android phone**.
3. Tap **📲 Install Android App** (or Chrome `⋮` Menu → **Add to Home screen** / **Install app**).
4. It installs onto your Android home screen with its own app icon and full-screen app UI!

### Option B: Deploy Online for Anyone in the World (\$0 Free Hosting)
- Deploy this folder to **Render.com** (Free Web Service), **Railway**, or **Hugging Face Spaces (Docker)** using:
  - Build command: `pip install -r requirements.txt imageio-ffmpeg instagrapi`
  - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Anyone with an Android phone can open your free `https://...` URL in Chrome and install it as an Android app!

### Option C: Build a Standalone Android `.apk` File (\$0)
- Use [PWABuilder.com](https://www.pwabuilder.com/) with your deployed HTTPS URL to generate a signed Android `.apk` in 1 click, **or** use [android_apk/capacitor.config.json](android_apk/capacitor.config.json) with Capacitor + Android Studio.

---

## 2. 🦙 Connect Ollama (100% Free Local LLM + Vision)

1. Download & install **Ollama** for free: https://ollama.com/download
2. Pull a free vision or text model in your terminal:
   ```powershell
   # Best free Vision model (sees your video frames!)
   ollama run llama3.2-vision

   # Or fast lightweight text model (for low-RAM PCs)
   ollama run llama3.2
   ```
3. In ReelCraft AI, select **🦙 Ollama (100% Free Local LLM)** under **🧠 Free AI Brain** in Step 1 (or leave it on **✨ Auto** — it automatically detects Ollama at `http://127.0.0.1:11434`!).
