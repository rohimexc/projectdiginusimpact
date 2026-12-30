/**
 * DigiHub WA — Microservice WA Engine (Node.js + Express + @whiskeysockets/baileys)
 * Handles multi-device WhatsApp sessions, QR/Pairing Code, auto-reconnect,
 * typing simulation, and incoming webhook forwarding to Django.
 */
import "dotenv/config";

import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import express from "express";
import axios from "axios";
import pino from "pino";
import QRCode from "qrcode";
import makeWASocket, {
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} from "@whiskeysockets/baileys";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT || 3001);
const INTERNAL_SECRET = process.env.WA_ENGINE_SECRET || "dev-wa-engine-secret";
const DJANGO_WEBHOOK_URL =
  process.env.DJANGO_WEBHOOK_URL || "http://127.0.0.1:8000/api/internal/wa-webhook/";
const SESSIONS_ROOT = path.join(__dirname, "sessions");

if (!fs.existsSync(SESSIONS_ROOT)) {
  fs.mkdirSync(SESSIONS_ROOT, { recursive: true });
}

const logger = pino({ level: process.env.LOG_LEVEL || "warn" });
const app = express();
app.use(express.json({ limit: "10mb" }));

// Prevent transient Baileys background errors (e.g. sendRetryRequest bad-request) from crashing the process
process.on("unhandledRejection", (reason) => {
  console.warn("[WA_ENGINE] Unhandled rejection:", reason?.message || reason);
});
process.on("uncaughtException", (err) => {
  console.warn("[WA_ENGINE] Uncaught exception:", err?.message || err);
});

/**
 * Active sessions map:
 * deviceId -> { sock, status, qrDataUrl, pairingCode, phoneNumber, method, targetPhone, isManualLogout, reconnectTimer }
 */
const sessions = new Map();

function sanitizeDeviceId(rawId) {
  return String(rawId || "")
    .trim()
    .replace(/[^a-zA-Z0-9_-]/g, "");
}

function normalizePhone(rawPhone) {
  let digits = String(rawPhone || "").replace(/\D/g, "");
  if (digits.startsWith("0")) {
    digits = "62" + digits.slice(1);
  }
  return digits;
}

function formatIsoWita(date = new Date()) {
  const offsetMs = 8 * 60 * 60 * 1000; // WITA +08:00
  const local = new Date(date.getTime() + offsetMs);
  return local.toISOString().replace("Z", "+08:00");
}

function getSessionDir(deviceId) {
  return path.join(SESSIONS_ROOT, deviceId);
}

function removeSessionDir(deviceId) {
  const dir = getSessionDir(deviceId);
  if (fs.existsSync(dir)) {
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// Middleware: Protect all endpoints with X-Internal-Secret
app.use((req, res, next) => {
  if (req.path === "/health") return next();
  const token = req.header("X-Internal-Secret");
  if (!token || token !== INTERNAL_SECRET) {
    return res.status(401).json({ ok: false, error: "Unauthorized internal request." });
  }
  next();
});

app.get("/health", (_req, res) => {
  res.json({ ok: true, service: "digihub-wa-engine", active_sessions: sessions.size });
});

async function createOrRestartSession(deviceId, method = "qr", targetPhone = "") {
  const existing = sessions.get(deviceId);
  if (existing) {
    if (existing.reconnectTimer) clearTimeout(existing.reconnectTimer);
    if (existing.sock) {
      try {
        existing.sock.ev.removeAllListeners();
        existing.sock.end(new Error("Replaced by new session"));
      } catch (_err) {
        // Ignore close error
      }
    }
  }

  const sessionDir = getSessionDir(deviceId);
  if (!fs.existsSync(sessionDir)) {
    fs.mkdirSync(sessionDir, { recursive: true });
  }

  const { state, saveCreds } = await useMultiFileAuthState(sessionDir);
  const { version } = await fetchLatestBaileysVersion();

  const sessionState = {
    sock: null,
    status: "connecting",
    qrDataUrl: null,
    pairingCode: null,
    phoneNumber: existing?.phoneNumber || "",
    method,
    targetPhone: normalizePhone(targetPhone),
    isManualLogout: false,
    reconnectTimer: null,
    pairingRequested: false,
  };
  sessions.set(deviceId, sessionState);

  const sock = makeWASocket({
    version,
    auth: state,
    logger,
    printQRInTerminal: false,
    browser: ["DigiHub WA", "Chrome", "1.0.0"],
    syncFullHistory: false,
    defaultQueryTimeoutMs: 60000,
  });

  sessionState.sock = sock;
  sock.ev.on("creds.update", async () => {
    try {
      if (fs.existsSync(sessionDir)) {
        await saveCreds();
      }
    } catch (_err) {
      // Ignore ENOENT if session was cleared during logout
    }
  });

  sock.ev.on("connection.update", async (update) => {
    const { connection, lastDisconnect, qr } = update;

    if (qr) {
      if (sessionState.method === "pairing" && sessionState.targetPhone && !state.creds.registered) {
        if (!sessionState.pairingRequested) {
          sessionState.pairingRequested = true;
          try {
            const code = await sock.requestPairingCode(sessionState.targetPhone);
            sessionState.pairingCode = code;
            sessionState.status = "pairing";
            sessionState.qrDataUrl = null;
          } catch (err) {
            logger.error({ err, deviceId }, "Failed to request pairing code");
          }
        }
      } else {
        try {
          sessionState.qrDataUrl = await QRCode.toDataURL(qr, { width: 280, margin: 2 });
          sessionState.status = "qr_ready";
          sessionState.pairingCode = null;
        } catch (err) {
          logger.error({ err, deviceId }, "Failed to generate QR data URL");
        }
      }
    }

    if (connection === "open") {
      const rawJid = sock.user?.id || "";
      sessionState.phoneNumber = rawJid.split(":")[0].split("@")[0];
      sessionState.status = "connected";
      sessionState.qrDataUrl = null;
      sessionState.pairingCode = null;
      sessionState.pairingRequested = false;
      console.log(`[WA_ENGINE] Device ${deviceId} connected (${sessionState.phoneNumber})`);
    }

    if (connection === "close") {
      const statusCode = lastDisconnect?.error?.output?.statusCode;
      const loggedOut = statusCode === DisconnectReason.loggedOut || sessionState.isManualLogout;
      const replaced = statusCode === DisconnectReason.connectionReplaced;

      if (loggedOut) {
        sessionState.status = "disconnected";
        sessionState.qrDataUrl = null;
        sessionState.pairingCode = null;
        removeSessionDir(deviceId);
        sessions.delete(deviceId);
        console.log(`[WA_ENGINE] Device ${deviceId} logged out and session cleared.`);
      } else if (replaced) {
        console.log(`[WA_ENGINE] Device ${deviceId} socket replaced; skipping auto-reconnect.`);
      } else {
        sessionState.status = "connecting";
        console.log(`[WA_ENGINE] Device ${deviceId} disconnected (code ${statusCode}). Auto-reconnecting in 3s...`);
        sessionState.reconnectTimer = setTimeout(() => {
          createOrRestartSession(deviceId, sessionState.method, sessionState.targetPhone).catch(
            (err) => console.error(`[WA_ENGINE] Reconnect failed for ${deviceId}:`, err.message)
          );
        }, 3000);
      }
    }
  });

  sock.ev.on("messages.upsert", async ({ messages, type }) => {
    if (type !== "notify" || !Array.isArray(messages)) return;

    for (const msg of messages) {
      if (!msg.message || msg.key.fromMe) continue;
      const remoteJid = msg.key.remoteJid || "";
      if (remoteJid === "status@broadcast" || remoteJid.endsWith("@g.us")) continue;

      let effectiveJid = remoteJid;
      if (remoteJid.endsWith("@lid")) {
        const altJid = msg.key.remoteJidAlt || msg.key.senderPn || "";
        if (altJid && altJid.includes("@s.whatsapp.net")) {
          effectiveJid = altJid;
        }
      }
      const fromNumber = effectiveJid.split("@")[0];
      let msgType = "text";
      let textContent = "";

      if (msg.message.conversation) {
        textContent = msg.message.conversation;
      } else if (msg.message.extendedTextMessage?.text) {
        textContent = msg.message.extendedTextMessage.text;
      } else if (msg.message.imageMessage) {
        msgType = "image";
        textContent = msg.message.imageMessage.caption || "";
      } else if (msg.message.documentMessage) {
        msgType = "file";
        textContent = msg.message.documentMessage.caption || msg.message.documentMessage.fileName || "";
      } else {
        continue;
      }

      const payload = {
        device_id: deviceId,
        from: fromNumber,
        message_id: msg.key.id || `WA_MSG_${Date.now()}`,
        type: msgType,
        text: textContent,
        timestamp: formatIsoWita(
          msg.messageTimestamp ? new Date(Number(msg.messageTimestamp) * 1000) : new Date()
        ),
      };

      try {
        await axios.post(DJANGO_WEBHOOK_URL, payload, {
          headers: { "X-Internal-Secret": INTERNAL_SECRET },
          timeout: 5000,
        });
      } catch (err) {
        console.warn(`[WA_ENGINE] Webhook forward failed for ${deviceId}:`, err.message);
      }
    }
  });

  return sessionState;
}

// 1. Start session (QR Code or Pairing Code)
app.post("/sessions/start", async (req, res) => {
  const deviceId = sanitizeDeviceId(req.body.device_id);
  const method = req.body.method === "pairing" ? "pairing" : "qr";
  const phoneNumber = req.body.phone_number || "";

  if (!deviceId) {
    return res.status(400).json({ ok: false, error: "device_id wajib diisi." });
  }
  if (method === "pairing" && !normalizePhone(phoneNumber)) {
    return res.status(400).json({ ok: false, error: "Nomor WhatsApp wajib diisi untuk Pairing Code." });
  }

  try {
    const state = await createOrRestartSession(deviceId, method, phoneNumber);
    // Wait up to 4s until QR, pairing code, or connected state is ready
    const deadline = Date.now() + 4000;
    while (
      Date.now() < deadline &&
      !state.qrDataUrl &&
      !state.pairingCode &&
      state.status !== "connected"
    ) {
      await sleep(250);
    }
    return res.json({
      ok: true,
      device_id: deviceId,
      status: state.status,
      phone_number: state.phoneNumber,
      qr_data_url: state.qrDataUrl,
      pairing_code: state.pairingCode,
    });
  } catch (err) {
    return res.status(500).json({ ok: false, error: err.message });
  }
});

// 2. Get real-time session status
app.get("/sessions/:deviceId/status", (req, res) => {
  const deviceId = sanitizeDeviceId(req.params.deviceId);
  const state = sessions.get(deviceId);

  if (!state) {
    return res.json({
      ok: true,
      device_id: deviceId,
      status: "disconnected",
      phone_number: "",
      qr_data_url: null,
      pairing_code: null,
    });
  }

  return res.json({
    ok: true,
    device_id: deviceId,
    status: state.status,
    phone_number: state.phoneNumber,
    qr_data_url: state.qrDataUrl,
    pairing_code: state.pairingCode,
  });
});

// 3. Logout & remove session folder safely
app.post("/sessions/:deviceId/logout", async (req, res) => {
  const deviceId = sanitizeDeviceId(req.params.deviceId);
  const state = sessions.get(deviceId);

  if (state) {
    state.isManualLogout = true;
    if (state.reconnectTimer) clearTimeout(state.reconnectTimer);
    try {
      await state.sock?.logout();
    } catch (_err) {
      // Ignore socket close error during manual logout
    }
    sessions.delete(deviceId);
  }
  removeSessionDir(deviceId);

  return res.json({ ok: true, device_id: deviceId, status: "disconnected" });
});

// 4. Send message with typing simulation
app.post("/messages/send", async (req, res) => {
  const deviceId = sanitizeDeviceId(req.body.device_id);
  const to = normalizePhone(req.body.to);
  const type = req.body.type || "text";
  const message = req.body.message || "";
  const mediaUrl = req.body.media_url || "";

  const state = sessions.get(deviceId);
  if (!state || state.status !== "connected" || !state.sock) {
    return res.status(400).json({
      ok: false,
      error: "Perangkat WhatsApp belum terhubung.",
    });
  }
  if (!to) {
    return res.status(400).json({ ok: false, error: "Nomor tujuan tidak valid." });
  }

  let jid = `${to}@s.whatsapp.net`;

  try {
    // Support WhatsApp LID recipients (e.g. 14-15 digit IDs not starting with 62)
    if (to.length >= 14 && !to.startsWith("62")) {
      jid = `${to}@lid`;
    } else {
      // Resolve canonical WhatsApp JID (and verify number is registered)
      try {
        const [waCheck] = await state.sock.onWhatsApp(to);
        if (waCheck && !waCheck.exists) {
          return res.status(400).json({
            ok: false,
            error: `Nomor ${to} tidak terdaftar di WhatsApp.`,
          });
        }
        if (waCheck && waCheck.jid) {
          jid = waCheck.jid;
        }
      } catch (_checkErr) {
        // Fallback to default JID if onWhatsApp lookup fails transiently
      }
    }

    // Anti-ban typing simulation (best-effort; do not fail send if presence is rejected)
    try {
      await state.sock.sendPresenceUpdate("composing", jid);
      await sleep(750);
      await state.sock.sendPresenceUpdate("paused", jid);
    } catch (_presenceErr) {
      // Ignore presence errors
    }

    let sent;
    if (type === "image" && mediaUrl) {
      sent = await state.sock.sendMessage(jid, {
        image: { url: mediaUrl },
        caption: message,
      });
    } else if ((type === "file" || type === "document") && mediaUrl) {
      const fileName = mediaUrl.split("/").pop() || "dokumen.pdf";
      sent = await state.sock.sendMessage(jid, {
        document: { url: mediaUrl },
        fileName,
        caption: message,
      });
    } else {
      sent = await state.sock.sendMessage(jid, { text: message });
    }

    return res.json({
      ok: true,
      device_id: deviceId,
      to,
      message_id: sent?.key?.id || `WA_OUT_${Date.now()}`,
      status: "sent",
    });
  } catch (err) {
    console.error(`[WA_ENGINE] sendMessage failed for ${deviceId} -> ${jid}:`, err);
    return res.status(500).json({
      ok: false,
      error: `Gagal mengirim pesan melalui WhatsApp: ${err.message}`,
    });
  }
});

function restoreExistingSessions() {
  if (!fs.existsSync(SESSIONS_ROOT)) return;
  const entries = fs.readdirSync(SESSIONS_ROOT, { withFileTypes: true });
  for (const entry of entries) {
    if (!entry.isDirectory()) continue;
    const deviceId = entry.name;
    const credsPath = path.join(SESSIONS_ROOT, deviceId, "creds.json");
    if (fs.existsSync(credsPath)) {
      console.log(`[WA_ENGINE] Restoring saved session for ${deviceId}...`);
      createOrRestartSession(deviceId, "qr", "").catch((err) =>
        console.error(`[WA_ENGINE] Failed to restore ${deviceId}:`, err.message)
      );
    }
  }
}

app.listen(PORT, () => {
  console.log(`[WA_ENGINE] DigiHub WA Engine listening on http://127.0.0.1:${PORT}`);
  restoreExistingSessions();
});
