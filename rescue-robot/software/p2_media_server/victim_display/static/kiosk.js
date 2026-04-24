/*
 * Victim display kiosk.
 *
 * Connects to P2 at /webrtc/victim-offer (port 8002, same origin = same host,
 * different port; we hit it directly because the kiosk is local).
 *
 * Design rules:
 *   - NEVER show technical error messages. Victim has no context.
 *   - On any failure, show "Please wait" and keep retrying silently.
 *   - Freeze the last good video frame when the feed drops — don't go black.
 */

const VICTIM_SDP_URL = "http://127.0.0.1:8002/webrtc/victim-offer";
const RETRY_BACKOFF_MIN_MS = 2000;
const RETRY_BACKOFF_MAX_MS = 15000;

const elStatus = document.getElementById("status");
const elVideo  = document.getElementById("operator-video");
const elAudio  = document.getElementById("operator-audio");
const elCanvas = document.getElementById("last-frame-fallback");

let pc = null;
let retryMs = RETRY_BACKOFF_MIN_MS;
let lastFrameCaptured = false;

function setStatus(text, kind) {
  elStatus.textContent = text;
  elStatus.className = "status status--" + kind;
}

function captureLastFrame() {
  // Snapshot the current video frame to canvas; show canvas if video dies.
  try {
    if (!elVideo.videoWidth) return;
    elCanvas.width = elVideo.videoWidth;
    elCanvas.height = elVideo.videoHeight;
    const ctx = elCanvas.getContext("2d");
    if (ctx) {
      ctx.drawImage(elVideo, 0, 0, elCanvas.width, elCanvas.height);
      lastFrameCaptured = true;
    }
  } catch { /* ignore */ }
}

function showLastFrame() {
  if (!lastFrameCaptured) return;
  elCanvas.style.display = "block";
  elVideo.style.display = "none";
}
function hideLastFrame() {
  elCanvas.style.display = "none";
  elVideo.style.display = "block";
}

async function connect() {
  setStatus("Connecting…", "waiting");

  try {
    if (pc) {
      pc.close();
      pc = null;
    }

    pc = new RTCPeerConnection(); // no ICE servers — localhost

    // Prepare to receive operator video + audio
    pc.addTransceiver("video", { direction: "recvonly" });
    pc.addTransceiver("audio", { direction: "recvonly" });

    pc.ontrack = (ev) => {
      if (ev.track.kind === "video") {
        elVideo.srcObject = ev.streams[0];
        hideLastFrame();
      } else if (ev.track.kind === "audio") {
        elAudio.srcObject = ev.streams[0];
      }
    };

    pc.oniceconnectionstatechange = () => {
      switch (pc.iceConnectionState) {
        case "connected":
        case "completed":
          setStatus("Rescue team connected", "connected");
          retryMs = RETRY_BACKOFF_MIN_MS;
          break;
        case "disconnected":
        case "failed":
          setStatus("Please wait…", "waiting");
          captureLastFrame();
          showLastFrame();
          scheduleReconnect();
          break;
        case "checking":
          setStatus("Connecting…", "waiting");
          break;
      }
    };

    // Periodically snapshot the current frame so we have a fallback ready.
    setInterval(() => {
      if (pc && pc.iceConnectionState === "connected") captureLastFrame();
    }, 5000);

    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);

    const resp = await fetch(VICTIM_SDP_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sdp: offer.sdp, type: offer.type }),
    });
    if (!resp.ok) throw new Error("offer_rejected_" + resp.status);
    const answer = await resp.json();
    await pc.setRemoteDescription(answer);

  } catch (err) {
    console.warn("victim connect failed:", err);
    setStatus("Please wait…", "waiting");
    scheduleReconnect();
  }
}

function scheduleReconnect() {
  const delay = retryMs;
  retryMs = Math.min(retryMs * 2, RETRY_BACKOFF_MAX_MS);
  setTimeout(connect, delay);
}

// Start as soon as the page is stable
window.addEventListener("load", () => {
  connect();
});

// Defensive: if Chromium goes into background behaviour, reconnect on visibility
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && (!pc || pc.iceConnectionState !== "connected")) {
    connect();
  }
});
