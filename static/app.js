// ReelCraft AI — Simple 2-Step Controller (< 5 Clicks)

let state = {
  file: null,
  sampleId: null,
  job: null,
  selectedThumbUrl: "",
  showingRaw: false,
  igSession: { connected: false },
  igTab: "cookie",
  isPublishing: false,
  publishedKeys: new Set(),
  deferredPrompt: null,
  ollama: { available: false, models: [] },
};

document.addEventListener("DOMContentLoaded", () => {
  initDropzone();
  loadSettings();
  initPwa();
  loadConfig();
});

function toast(msg, isErr = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = isErr ? "toast error" : "toast";
  el.classList.remove("hidden");
  clearTimeout(window._tt);
  window._tt = setTimeout(() => el.classList.add("hidden"), 5000);
}

function openModal(id) {
  document.getElementById(id)?.classList.remove("hidden");
}

function closeModal(id) {
  document.getElementById(id)?.classList.add("hidden");
}

function showStep(step) {
  ["stepUpload", "stepProcessing", "stepResult"].forEach((id) =>
    document.getElementById(id).classList.add("hidden")
  );
  document.getElementById(step).classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* PWA Install */
function initPwa() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.deferredPrompt = e;
    document.getElementById("installPwaBtn")?.classList.remove("hidden");
  });
}

async function installAndroidPwa() {
  if (state.deferredPrompt) {
    state.deferredPrompt.prompt();
    await state.deferredPrompt.userChoice;
    state.deferredPrompt = null;
    document.getElementById("installPwaBtn")?.classList.add("hidden");
  }
}

/* Load Initial Config */
async function loadConfig() {
  try {
    const res = await fetch("/api/config");
    const data = await res.json();
    state.directIgEnabled = data.direct_ig_enabled !== false;
    if (!state.directIgEnabled) {
      document.getElementById("igConnectBtn")?.classList.add("hidden");
      const pubBtn = document.getElementById("publishBtn");
      if (pubBtn) pubBtn.textContent = "📲 Share to Instagram App";
    }
    updateIgUI(data.direct_ig_session || { connected: false });
    updateOllamaUI(data.ollama || { available: false, models: [] });
    if (data.samples?.length) state.defaultSampleId = data.samples[0].id;
  } catch (e) {
    console.error("Config load failed", e);
  }
}

/* Upload / YouTube URL */
function initDropzone() {
  const dz = document.getElementById("dropzone");
  dz.addEventListener("dragover", (e) => {
    e.preventDefault();
    dz.classList.add("dragover");
  });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    if (e.dataTransfer.files?.[0]) setFile(e.dataTransfer.files[0]);
  });
}

function onFileChosen(e) {
  if (e.target.files?.[0]) setFile(e.target.files[0]);
}

function setFile(file) {
  state.file = file;
  state.sampleId = null;
  document.getElementById("videoUrlInput").value = "";
  document.getElementById("clearUrlBtn").classList.add("hidden");
  document.getElementById("dropzone").classList.add("has-file");
  document.getElementById("dropIcon").textContent = "✅";
  document.getElementById("dropTitle").textContent = file.name;
  document.getElementById("dropSub").textContent = `${(file.size / 1048576).toFixed(1)} MB ready • Tap to change`;
}

function onUrlTyped() {
  const val = document.getElementById("videoUrlInput").value.trim();
  document.getElementById("clearUrlBtn").classList.toggle("hidden", !val);
  if (val) {
    state.file = null;
    state.sampleId = null;
    document.getElementById("dropzone").classList.remove("has-file");
    document.getElementById("dropIcon").textContent = "🎬";
    document.getElementById("dropTitle").textContent = "Tap to upload video or drop it here";
    document.getElementById("dropSub").textContent = "MP4, MOV, WebM • Original audio preserved";
  }
}

function clearSource() {
  state.file = null;
  state.sampleId = null;
  document.getElementById("videoUrlInput").value = "";
  document.getElementById("videoFileInput").value = "";
  document.getElementById("clearUrlBtn").classList.add("hidden");
  document.getElementById("dropzone").classList.remove("has-file");
  document.getElementById("dropIcon").textContent = "🎬";
  document.getElementById("dropTitle").textContent = "Tap to upload video or drop it here";
  document.getElementById("dropSub").textContent = "MP4, MOV, WebM • Original audio preserved";
}

function useQuickSample() {
  state.file = null;
  state.sampleId = state.defaultSampleId || "sample_singer";
  document.getElementById("videoUrlInput").value = "";
  generateReel();
}

/* STEP 1 → STEP 2: Generate Reel, Thumbnail & Caption */
async function generateReel() {
  const urlVal = document.getElementById("videoUrlInput").value.trim();
  if (!state.file && !urlVal && !state.sampleId) {
    toast("Please upload a video or paste a YouTube link first.", true);
    return;
  }

  showStep("stepProcessing");
  setGenProgress(15, urlVal ? "Fetching video from link..." : "Scanning video frames...");

  const timers = [
    setTimeout(() => setGenProgress(40, "AI is writing your headline, caption & hashtags..."), 1200),
    setTimeout(() => setGenProgress(68, "Beautifying 9:16 video & audio..."), 2800),
    setTimeout(() => setGenProgress(88, "Generating cover thumbnail..."), 4500),
  ];

  try {
    const fd = new FormData();
    if (state.file) fd.append("file", state.file);
    else if (urlVal) fd.append("video_url", urlVal);
    else fd.append("sample_id", state.sampleId);

    const cat = document.getElementById("categorySelect").value;
    const websiteLink = (document.getElementById("websiteLinkInput")?.value || "").trim();
    fd.append("business_type", cat);
    if (websiteLink) {
      fd.append("website_link", websiteLink);
      fd.append("user_goal", `Include this link in the caption: ${websiteLink}`);
    }
    fd.append("generate_versions", "false"); // Fast, single crisp output!
    fd.append("auto_publish", "false");
    fd.append("bgm_track_id", "none");
    fd.append("ai_engine", document.getElementById("aiEngineSelect").value);
    fd.append("ollama_url", localStorage.getItem("rc_ollama_url") || "http://127.0.0.1:11434");
    fd.append("ollama_model", document.getElementById("ollamaModelSelect").value || "");
    fd.append("gemini_api_key", localStorage.getItem("rc_gemini_key") || "");

    const res = await fetch("/api/one-click-magic", { method: "POST", body: fd });
    timers.forEach(clearTimeout);

    if (!res.ok) {
      let detail = "Processing failed.";
      try {
        const ej = await res.json();
        detail = ej.detail || detail;
      } catch (_) {}
      throw new Error(detail);
    }

    const job = await res.json();
    state.job = job;
    state.showingRaw = false;
    setGenProgress(100, "Done!");
    renderResult(job);
    showStep("stepResult");
  } catch (err) {
    timers.forEach(clearTimeout);
    showStep("stepUpload");
    toast(err.message, true);
  }
}

function setGenProgress(pct, msg) {
  document.getElementById("genProgressFill").style.width = `${pct}%`;
  document.getElementById("genProgressPct").textContent = `${pct}%`;
  document.getElementById("procSub").textContent = msg;
}

function renderResult(job) {
  const ai = job.ai_plan || {};
  const render = job.render || {};
  const cb = `?t=${Date.now()}`;

  const player = document.getElementById("reelPlayer");
  player.src = (render.webm_url || render.mp4_url) + cb;
  document.getElementById("toggleRawBtn").textContent = "Compare Original";

  const providerShort = (ai.ai_provider || "AI").split("(")[0].trim();
  document.getElementById("resultAiBadge").textContent = providerShort;

  // Headline + Caption (combined with optional website link + hashtags so 1 copy gets everything)
  document.getElementById("headlineInput").value = ai.hook_text || "";
  const websiteLink = (job.website_link || document.getElementById("websiteLinkInput")?.value || "").trim();
  let capText = (ai.instagram_caption || "").trim();
  if (websiteLink && !capText.includes(websiteLink)) {
    capText = `${capText}\n\n🔗 Visit: ${websiteLink}`.trim();
  }
  const tags = (ai.hashtags || []).join(" ");
  document.getElementById("captionInput").value = `${capText}${tags ? "\n\n" + tags : ""}`.trim();

  const linkPreview = document.getElementById("captionLinkPreview");
  if (linkPreview) {
    if (websiteLink) {
      const safeHref = websiteLink.startsWith("http") ? websiteLink : `https://${websiteLink}`;
      linkPreview.href = safeHref;
      linkPreview.textContent = `🔗 ${safeHref} ↗`;
      linkPreview.classList.remove("hidden");
    } else {
      linkPreview.classList.add("hidden");
    }
  }

  // Tweak drawer defaults
  document.getElementById("presetSelect").value = ai.recommended_preset || "warm_glow";
  document.getElementById("bgmSelect").value = job.bgm_track_id || "none";
  document.getElementById("fancyTextInput").value = ai.custom_overlay_text || "";
  document.getElementById("fancyStyleSelect").value = ai.fancy_text_style || "neon_script";
  document.getElementById("trimStartInput").value = ai.trim_start ?? 0;
  document.getElementById("trimEndInput").value = ai.trim_end ?? Math.min(60, job.technical?.duration || 60);

  // Download Reel link
  const dlReel = document.getElementById("downloadReelBtn");
  dlReel.href = render.mp4_url + cb;
  dlReel.download = `${job.job_id}_reel.mp4`;

  // Thumbnails
  const thumbs = job.thumbnails || [];
  state.selectedThumbUrl = job.selected_thumbnail || thumbs[0]?.url || "";
  updateCoverDownload(state.selectedThumbUrl);

  document.getElementById("thumbsRow").innerHTML = thumbs
    .map(
      (t, i) => `
      <div class="thumb-opt ${t.url === state.selectedThumbUrl ? "selected" : ""}" onclick="pickThumb(${i}, '${t.url}')">
        <img src="${t.url}${cb}" alt="Thumbnail ${i + 1}" />
      </div>`
    )
    .join("");
}

function pickThumb(idx, url) {
  state.selectedThumbUrl = url;
  document.querySelectorAll(".thumb-opt").forEach((el, i) => el.classList.toggle("selected", i === idx));
  updateCoverDownload(url);
}

function updateCoverDownload(url) {
  const dl = document.getElementById("downloadCoverBtn");
  dl.href = url ? `${url}?t=${Date.now()}` : "#";
  dl.download = "reel_cover.jpg";
}

function toggleRawPreview() {
  if (!state.job) return;
  const player = document.getElementById("reelPlayer");
  const btn = document.getElementById("toggleRawBtn");
  state.showingRaw = !state.showingRaw;
  if (state.showingRaw) {
    player.src = state.job.original_url;
    btn.textContent = "Show Mastered Reel";
  } else {
    player.src = (state.job.render.webm_url || state.job.render.mp4_url) + `?t=${Date.now()}`;
    btn.textContent = "Compare Original";
  }
  player.play().catch(() => {});
}

async function applyTweaks() {
  if (!state.job) return;
  const btn = document.getElementById("applyTweaksBtn");
  btn.disabled = true;
  btn.textContent = "⏳ Updating video...";
  try {
    const res = await fetch("/api/rerender", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: state.job.job_id,
        preset_id: document.getElementById("presetSelect").value,
        crop_mode: "smart_crop",
        trim_start: parseFloat(document.getElementById("trimStartInput").value) || 0,
        trim_end: parseFloat(document.getElementById("trimEndInput").value) || 60,
        hook_text: document.getElementById("headlineInput").value.trim(),
        business_name: state.job.business_name || "",
        cta_badge: state.job.ai_plan?.cta_badge || "",
        thumbnail_headline: state.job.ai_plan?.thumbnail_headline || "",
        thumbnail_badge: state.job.ai_plan?.thumbnail_badge || "",
        timed_captions: state.job.ai_plan?.timed_captions || [],
        bgm_track_id: document.getElementById("bgmSelect").value,
        audio_mix_mode: document.getElementById("bgmSelect").value === "none" ? "keep_original" : "mix_background",
        custom_overlay_text: document.getElementById("fancyTextInput").value.trim(),
        fancy_text_style: document.getElementById("fancyStyleSelect").value,
        fancy_text_position: "center",
      }),
    });
    if (!res.ok) throw new Error(await res.text());
    state.job = await res.json();
    renderResult(state.job);
    toast("✅ Video updated!");
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "🔄 Re-Generate Video with Changes";
  }
}

async function copyCaption() {
  const txt = document.getElementById("captionInput").value.trim();
  if (!txt) return;
  await navigator.clipboard.writeText(txt);
  toast("📋 Caption & hashtags copied!");
}

async function shareToAndroidApp() {
  if (!state.job?.render?.mp4_url) return;
  const txt = document.getElementById("captionInput").value.trim();
  try {
    await navigator.clipboard.writeText(txt);
  } catch (_) {}

  if (navigator.share) {
    try {
      const resp = await fetch(state.job.render.mp4_url);
      const blob = await resp.blob();
      const file = new File([blob], `${state.job.job_id}_reel.mp4`, { type: "video/mp4" });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], title: "Instagram Reel", text: txt });
        toast("✅ Shared! Caption copied to clipboard.");
        return;
      }
    } catch (e) {
      if (e.name === "AbortError") return;
    }
  }
  document.getElementById("downloadReelBtn").click();
  toast("📋 Caption copied & Reel downloaded!");
}

function startOver() {
  clearSource();
  const wl = document.getElementById("websiteLinkInput");
  if (wl) wl.value = "";
  document.getElementById("captionLinkPreview")?.classList.add("hidden");
  state.job = null;
  showStep("stepUpload");
}

/* Instagram Direct Connect */
function updateIgUI(session) {
  state.igSession = session || { connected: false };
  const btn = document.getElementById("igConnectBtn");
  const txt = document.getElementById("igPillText");
  const banner = document.getElementById("igConnectedBanner");

  if (session?.connected) {
    btn.classList.add("connected");
    txt.textContent = `🟢 @${session.username}`;
    banner.classList.remove("hidden");
    document.getElementById("igConnectedHandle").textContent = `@${session.username}`;
  } else {
    btn.classList.remove("connected");
    txt.textContent = "🔗 Connect Instagram";
    banner.classList.add("hidden");
  }
}

function setIgTab(tab) {
  state.igTab = tab;
  document.getElementById("tabCookie").classList.toggle("active", tab === "cookie");
  document.getElementById("tabPass").classList.toggle("active", tab === "password");
  document.getElementById("paneCookie").classList.toggle("hidden", tab !== "cookie");
  document.getElementById("panePass").classList.toggle("hidden", tab !== "password");
  document.getElementById("igError").classList.add("hidden");
}

async function connectInstagram() {
  const errEl = document.getElementById("igError");
  const btn = document.getElementById("igSubmitBtn");
  errEl.classList.add("hidden");
  btn.disabled = true;
  btn.textContent = "Connecting...";

  try {
    const payload =
      state.igTab === "cookie"
        ? {
            sessionid: document.getElementById("igSessionId").value.trim(),
            username: document.getElementById("igCookieUser").value.trim(),
          }
        : {
            username: document.getElementById("igUsername").value.trim(),
            password: document.getElementById("igPassword").value.trim(),
            verification_code: document.getElementById("ig2fa").value.trim(),
          };

    const res = await fetch("/api/instagram/connect-direct", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Login failed.");

    updateIgUI(data);
    closeModal("igModal");
    toast(`🟢 Connected to @${data.username}!`);

    if (state.pendingPublish) {
      state.pendingPublish = false;
      openPublishConfirm();
    }
  } catch (e) {
    errEl.textContent = e.message;
    errEl.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "Connect";
  }
}

async function disconnectIg() {
  await fetch("/api/instagram/disconnect-direct", { method: "POST" });
  updateIgUI({ connected: false });
  toast("Disconnected Instagram account.");
}

/* Publish with Confirmation & Live 0% → 100% Progress Bar */
function onPublishClick() {
  if (!state.job || state.isPublishing) return;
  if (state.directIgEnabled === false) {
    shareToAndroidApp();
    return;
  }
  if (!state.igSession?.connected) {
    state.pendingPublish = true;
    openModal("igModal");
    return;
  }
  openPublishConfirm();
}

function openPublishConfirm() {
  const handle = `@${state.igSession.username}`;
  const already = state.publishedKeys.has(state.job.job_id);
  const caption = document.getElementById("captionInput").value.trim();

  document.getElementById("pubModalTitle").textContent = "Confirm Upload to Instagram";
  document.getElementById("pubModalClose").classList.remove("hidden");
  document.getElementById("pubModalBody").innerHTML = `
    ${already ? `<div class="banner-err">⚠️ You already uploaded this Reel once. Only confirm if you want a duplicate post.</div>` : ""}
    <div class="confirm-preview">
      <img src="${state.selectedThumbUrl}" alt="Cover" />
      <div class="confirm-meta">
        <div><strong>Account:</strong> <span style="color:#86efac;">${handle}</span></div>
        <div><strong>Headline:</strong> ${document.getElementById("headlineInput").value.trim() || "—"}</div>
        <div style="color:var(--muted); max-height:76px; overflow-y:auto; font-size:0.78rem;">${caption.slice(0, 220)}</div>
      </div>
    </div>
  `;
  document.getElementById("pubModalFoot").innerHTML = `
    <button type="button" class="btn-ghost" onclick="closeModal('publishModal')">Cancel</button>
    <button type="button" class="btn-publish" onclick="doPublishLive()">✅ Upload Now</button>
  `;
  openModal("publishModal");
}

async function doPublishLive() {
  if (!state.job || state.isPublishing) return;
  state.isPublishing = true;
  const handle = `@${state.igSession.username}`;

  document.getElementById("pubModalTitle").textContent = `Uploading to ${handle}...`;
  document.getElementById("pubModalClose").classList.add("hidden");
  document.getElementById("pubModalBody").innerHTML = `
    <div class="live-prog-box">
      <div class="live-prog-top">
        <span id="upStage">Preparing Reel...</span>
        <span id="upPct" style="color:#ff8aa4;">10%</span>
      </div>
      <div class="progress-track">
        <div class="progress-fill" id="upFill" style="width:10%;"></div>
      </div>
      <div class="modal-note" id="upSub">Sending video &amp; cover directly to Instagram. Please keep this tab open.</div>
    </div>
  `;
  document.getElementById("pubModalFoot").innerHTML = `<button class="btn-secondary" disabled>⏳ Uploading...</button>`;

  const setP = (pct, st, sub) => {
    const f = document.getElementById("upFill");
    const p = document.getElementById("upPct");
    const s = document.getElementById("upStage");
    const d = document.getElementById("upSub");
    if (f) f.style.width = `${pct}%`;
    if (p) p.textContent = `${pct}%`;
    if (s) s.textContent = st;
    if (d && sub) d.textContent = sub;
  };

  const timers = [
    setTimeout(() => setP(32, "Uploading video...", "Streaming MP4 to Instagram servers..."), 900),
    setTimeout(() => setP(60, "Uploading thumbnail & caption...", "Attaching cover image and hashtags..."), 2600),
    setTimeout(() => setP(85, "Publishing Reel...", "Instagram is processing your video..."), 4800),
    setTimeout(() => setP(94, "Confirming live link...", "Waiting for Instagram confirmation..."), 7200),
  ];

  try {
    const rawCaption = document.getElementById("captionInput").value.trim();
    const res = await fetch("/api/publish", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: state.job.job_id,
        caption: rawCaption,
        hashtags: [], // already inside captionInput
        selected_thumbnail_url: state.selectedThumbUrl,
        business_name: state.job.business_name || "Creator",
        ig_handle: handle,
      }),
    });
    timers.forEach(clearTimeout);
    const rec = await res.json();
    if (!res.ok) throw new Error(rec.detail || "Upload failed.");

    setP(100, "Complete!", rec.is_live_on_instagram ? "Your Reel is live on Instagram!" : "Finished.");
    document.getElementById("pubModalClose").classList.remove("hidden");

    if (rec.is_live_on_instagram) {
      state.publishedKeys.add(state.job.job_id);
      document.getElementById("pubModalTitle").textContent = "🎉 Live on Instagram!";
      document.getElementById("pubModalBody").innerHTML = `
        <div class="banner-ok">✅ Published to <strong>${handle}</strong></div>
        <div class="confirm-preview">
          <img src="${rec.thumbnail_url}" alt="Cover" />
          <div class="confirm-meta">
            <div>${rec.published_at}</div>
            ${rec.live_permalink ? `<a href="${rec.live_permalink}" target="_blank" class="btn-publish btn-sm" style="text-decoration:none; text-align:center; margin-top:6px;">Open Reel on Instagram ↗</a>` : ""}
          </div>
        </div>
      `;
    } else {
      document.getElementById("pubModalTitle").textContent = "Could Not Upload Live";
      document.getElementById("pubModalBody").innerHTML = `
        <div class="banner-err">${rec.live_error || rec.status_message}</div>
        <p class="modal-note">You can still download the MP4 Reel and upload it manually.</p>
      `;
    }
    document.getElementById("pubModalFoot").innerHTML = `<button class="btn-secondary" onclick="closeModal('publishModal')">Done</button>`;
  } catch (e) {
    timers.forEach(clearTimeout);
    document.getElementById("pubModalClose").classList.remove("hidden");
    document.getElementById("pubModalTitle").textContent = "Upload Failed";
    document.getElementById("pubModalBody").innerHTML = `<div class="banner-err">${e.message}</div>`;
    document.getElementById("pubModalFoot").innerHTML = `<button class="btn-secondary" onclick="closeModal('publishModal')">Close</button>`;
  } finally {
    state.isPublishing = false;
  }
}

/* Ollama & Gemini Settings */
function updateOllamaUI(info) {
  state.ollama = info;
  const pill = document.getElementById("aiPillText");
  const sel = document.getElementById("ollamaModelSelect");
  const st = document.getElementById("ollamaStatusText");

  if (info?.available) {
    pill.textContent = `🟢 Ollama Ready`;
    sel.innerHTML = info.models.length
      ? info.models.map((m) => `<option value="${m}" ${m === info.recommended_model ? "selected" : ""}>${m}</option>`).join("")
      : `<option value="">No models installed</option>`;
    st.innerHTML = `<span style="color:#86efac;">🟢 Connected to Ollama (${info.models.length} model(s) ready).</span>`;
  } else {
    pill.textContent = `🦙 AI Settings`;
    sel.innerHTML = `<option value="">Auto-pick (Ollama offline)</option>`;
    st.innerHTML = `Ollama not running at <code>${info?.url || "http://127.0.0.1:11434"}</code>. Install free at <a href="https://ollama.com/download" target="_blank">ollama.com</a> → run <code>ollama run llama3.2-vision</code>.`;
  }
}

async function testOllama() {
  const url = document.getElementById("ollamaUrlInput").value.trim();
  const res = await fetch(`/api/ollama/status?ollama_url=${encodeURIComponent(url)}`);
  const info = await res.json();
  updateOllamaUI(info);
  toast(info.available ? `🟢 Found ${info.models.length} Ollama model(s)!` : "Ollama not detected at that URL.", !info.available);
}

function loadSettings() {
  document.getElementById("ollamaUrlInput").value = localStorage.getItem("rc_ollama_url") || "http://127.0.0.1:11434";
  document.getElementById("geminiKeyInput").value = localStorage.getItem("rc_gemini_key") || "";
}

function saveSettings() {
  localStorage.setItem("rc_ollama_url", document.getElementById("ollamaUrlInput").value.trim());
  localStorage.setItem("rc_gemini_key", document.getElementById("geminiKeyInput").value.trim());
  closeModal("settingsModal");
  testOllama();
  toast("Settings saved.");
}
