const enabledToggle = document.getElementById("enabledToggle");
const diffToggle = document.getElementById("diffToggle");
const autoConfigToggle = document.getElementById("autoConfigToggle");
const shortcutDisplay = document.getElementById("shortcutDisplay");
const recordBtn = document.getElementById("recordShortcut");
const apiUrlInput = document.getElementById("apiUrlInput");
const saveApiBtn = document.getElementById("saveApiBtn");
const healthStatus = document.getElementById("healthStatus");
const activeBadge = document.getElementById("activeBadge");

let recording = false;

function formatShortcut(sc) {
  const parts = [];
  if (sc.ctrlKey) parts.push("Ctrl");
  if (sc.altKey) parts.push("Alt");
  if (sc.shiftKey) parts.push("Shift");
  if (sc.metaKey) parts.push("Cmd");
  parts.push((sc.key || "d").toUpperCase());
  return parts.join(" + ");
}

function updateBadge(enabled) {
  activeBadge.textContent = enabled ? "Aktif" : "Pasif";
  activeBadge.style.opacity = enabled ? "1" : "0.6";
}

chrome.storage.sync.get(
  {
    enabled: true,
    showDiff: true,
    autoConfig: true,
    apiUrl: "https://merenaydin23--bilgeimla-api-web-app.us-east.modal.run",
    shortcut: { altKey: true, ctrlKey: false, shiftKey: false, metaKey: false, code: "KeyD", key: "d", label: "Alt + D" }
  },
  (items) => {
    enabledToggle.checked = items.enabled;
    diffToggle.checked = items.showDiff;
    autoConfigToggle.checked = items.autoConfig;
    apiUrlInput.value = items.apiUrl;
    shortcutDisplay.textContent = formatShortcut(items.shortcut);
    updateBadge(items.enabled);
    checkHealth(items.apiUrl);
  }
);

enabledToggle.addEventListener("change", () => {
  chrome.storage.sync.set({ enabled: enabledToggle.checked });
  updateBadge(enabledToggle.checked);
});

diffToggle.addEventListener("change", () => {
  chrome.storage.sync.set({ showDiff: diffToggle.checked });
});

recordBtn.addEventListener("click", () => {
  recording = !recording;
  recordBtn.textContent = recording ? "Tuşa bas..." : "Değiştir";
  recordBtn.classList.toggle("recording", recording);
});

document.addEventListener("keydown", (e) => {
  if (!recording) return;
  if (["Control", "Alt", "Shift", "Meta"].includes(e.key)) return;
  e.preventDefault();

  const sc = {
    altKey: e.altKey,
    ctrlKey: e.ctrlKey,
    shiftKey: e.shiftKey,
    metaKey: e.metaKey,
    code: e.code,
    key: e.key.toLowerCase()
  };
  sc.label = formatShortcut(sc);

  chrome.storage.sync.set({ shortcut: sc });
  shortcutDisplay.textContent = sc.label;
  recording = false;
  recordBtn.textContent = "Değiştir";
  recordBtn.classList.remove("recording");
});

function checkHealth(url) {
  healthStatus.textContent = "Kontrol ediliyor...";
  healthStatus.className = "health";
  chrome.runtime.sendMessage({ type: "BILGE_HEALTH_CHECK", apiUrl: url }, (res) => {
    if (res && res.ok) {
      healthStatus.textContent = `✓ Bağlı (${res.data.engine})`;
      healthStatus.className = "health ok";
    } else {
      healthStatus.textContent = "✗ Bağlantı yok";
      healthStatus.className = "health err";
    }
  });
}

autoConfigToggle.addEventListener("change", () => {
  const auto = autoConfigToggle.checked;
  chrome.storage.sync.set({ autoConfig: auto }, () => {
    if (auto) {
      chrome.runtime.sendMessage({ type: "BILGE_SYNC_CONFIG" }, (res) => {
        if (res && res.settings && res.settings.apiUrl) {
          apiUrlInput.value = res.settings.apiUrl;
          checkHealth(res.settings.apiUrl);
        }
      });
    }
  });
});

saveApiBtn.addEventListener("click", () => {
  const url = apiUrlInput.value.trim().replace(/\/+$/, "") || "http://127.0.0.1:8000";
  apiUrlInput.value = url;
  autoConfigToggle.checked = false;
  chrome.storage.sync.set({ apiUrl: url, autoConfig: false }, () => checkHealth(url));
});
