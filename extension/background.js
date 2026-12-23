const REMOTE_CONFIG_URL =
  "https://raw.githubusercontent.com/merenaydin23/BilgeDokunus/main/config.json";

const DEFAULT_SETTINGS = {
  enabled: true,
  autoConfig: true,
  apiUrl: "https://merenaydin23--bilgeimla-api-web-app.us-east.modal.run",
  fallbackUrl: "",
  lastConfigSync: 0,
  showDiff: true,
  shortcut: {
    altKey: true,
    ctrlKey: false,
    shiftKey: false,
    metaKey: false,
    code: "KeyD",
    key: "d",
    label: "Alt + D"
  }
};

function cleanUrl(url) {
  return (url || "").trim().replace(/\/+$/, "");
}

async function syncRemoteConfig(force = false) {
  return new Promise((resolve) => {
    chrome.storage.sync.get(DEFAULT_SETTINGS, async (settings) => {
      if (!settings.autoConfig && !force) {
        resolve(settings);
        return;
      }
      const now = Date.now();
      // Sync at most once every 6 hours unless forced (e.g. on failure)
      if (!force && now - (settings.lastConfigSync || 0) < 6 * 60 * 60 * 1000) {
        resolve(settings);
        return;
      }
      try {
        const res = await fetch(`${REMOTE_CONFIG_URL}?t=${now}`, { cache: "no-store" });
        if (!res.ok) {
          resolve(settings);
          return;
        }
        const cfg = await res.json();
        const nextPrimary = cleanUrl(cfg.apiUrl);
        const nextFallback = cleanUrl(cfg.fallbackUrl);
        if (nextPrimary) {
          const updated = {
            ...settings,
            apiUrl: nextPrimary,
            fallbackUrl: nextFallback,
            lastConfigSync: now
          };
          chrome.storage.sync.set(
            { apiUrl: nextPrimary, fallbackUrl: nextFallback, lastConfigSync: now },
            () => resolve(updated)
          );
          return;
        }
      } catch (_err) {
        // Offline or repo not yet public; keep current settings safely
      }
      resolve(settings);
    });
  });
}

async function callCorrectApi(baseUrl, text) {
  const res = await fetch(`${cleanUrl(baseUrl)}/duzelt`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ metin: text })
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`Sunucu hatası (${res.status}): ${errText}`);
  }
  return res.json();
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.storage.sync.get(DEFAULT_SETTINGS, (items) => {
    chrome.storage.sync.set(items, () => {
      syncRemoteConfig(true);
    });
  });

  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "bilgeimla-duzelt",
      title: "Bilgeİmla ile Düzelt",
      contexts: ["selection", "editable"]
    });
  });
});

chrome.runtime.onStartup.addListener(() => {
  syncRemoteConfig(false);
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "bilgeimla-duzelt" && tab && tab.id) {
    chrome.tabs.sendMessage(tab.id, { type: "BILGE_TRIGGER" }).catch(() => {});
  }
});

chrome.commands.onCommand.addListener((command) => {
  if (command === "duzelt-secili") {
    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
      if (tabs[0] && tabs[0].id) {
        chrome.tabs.sendMessage(tabs[0].id, { type: "BILGE_TRIGGER" }).catch(() => {});
      }
    });
  }
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "BILGE_API_CORRECT") {
    (async () => {
      let settings = await syncRemoteConfig(false);
      const primaryUrl = cleanUrl(settings.apiUrl || DEFAULT_SETTINGS.apiUrl);

      try {
        const data = await callCorrectApi(primaryUrl, msg.text);
        sendResponse({ ok: true, data });
      } catch (primaryErr) {
        // Self-heal: if autoConfig is on, refresh config.json and retry new primary/fallback URL
        if (settings.autoConfig) {
          settings = await syncRemoteConfig(true);
          const refreshedPrimary = cleanUrl(settings.apiUrl);
          const fallback = cleanUrl(settings.fallbackUrl);
          const candidates = [refreshedPrimary, fallback].filter(
            (u) => u && u !== primaryUrl
          );
          for (const url of candidates) {
            try {
              const data = await callCorrectApi(url, msg.text);
              sendResponse({ ok: true, data });
              return;
            } catch (_retryErr) {
              // Try next candidate
            }
          }
        }
        sendResponse({
          ok: false,
          error: `Sunucuya bağlanılamadı (${primaryUrl}).`
        });
      }
    })();
    return true;
  }

  if (msg.type === "BILGE_SYNC_CONFIG") {
    syncRemoteConfig(true).then((updated) => sendResponse({ ok: true, settings: updated }));
    return true;
  }

  if (msg.type === "BILGE_HEALTH_CHECK") {
    const baseUrl = cleanUrl(msg.apiUrl || DEFAULT_SETTINGS.apiUrl);
    fetch(`${baseUrl}/health`)
      .then((r) => r.json().then((d) => ({ ok: r.ok, data: d })))
      .then((res) => sendResponse(res))
      .catch(() => sendResponse({ ok: false }));
    return true;
  }
});
