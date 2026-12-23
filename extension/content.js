(() => {
  const DEFAULT_SHORTCUT = {
    altKey: true,
    ctrlKey: false,
    shiftKey: false,
    metaKey: false,
    key: "d",
    code: "KeyD",
    label: "Alt + D"
  };

  let settings = {
    enabled: true,
    showDiff: true,
    shortcut: DEFAULT_SHORTCUT
  };

  let activeContext = null;
  let popoverEl = null;

  chrome.storage.sync.get(settings, (items) => {
    settings = { ...settings, ...items };
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== "sync") return;
    if (changes.enabled) settings.enabled = changes.enabled.newValue;
    if (changes.showDiff) settings.showDiff = changes.showDiff.newValue;
    if (changes.shortcut) settings.shortcut = changes.shortcut.newValue;
  });

  function matchesShortcut(e, sc) {
    if (!sc) return false;
    const keyMatch = sc.code
      ? e.code === sc.code
      : (e.key || "").toLowerCase() === (sc.key || "").toLowerCase();
    return (
      keyMatch &&
      !!e.altKey === !!sc.altKey &&
      !!e.ctrlKey === !!sc.ctrlKey &&
      !!e.shiftKey === !!sc.shiftKey &&
      !!e.metaKey === !!sc.metaKey
    );
  }

  document.addEventListener(
    "keydown",
    (e) => {
      if (popoverEl) {
        if (e.key === "Escape") {
          e.preventDefault();
          closePopover();
          return;
        }
        if (e.key === "Enter" && !e.shiftKey) {
          const applyBtn = popoverEl.querySelector("#bilgeimla-apply");
          if (applyBtn) {
            e.preventDefault();
            applyBtn.click();
            return;
          }
        }
      }

      if (!settings.enabled) return;
      if (matchesShortcut(e, settings.shortcut)) {
        e.preventDefault();
        e.stopPropagation();
        triggerCorrection();
      }
    },
    true
  );

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg.type === "BILGE_TRIGGER") {
      triggerCorrection();
    }
  });

  function captureSelection() {
    const activeEl = document.activeElement;

    // 1. Standard input / textarea
    if (
      activeEl &&
      (activeEl.tagName === "TEXTAREA" ||
        (activeEl.tagName === "INPUT" &&
          /^(text|search|url|email|tel)$/i.test(activeEl.type || "text")))
    ) {
      const start = activeEl.selectionStart ?? 0;
      const end = activeEl.selectionEnd ?? 0;
      if (end > start) {
        return {
          kind: "input",
          element: activeEl,
          start,
          end,
          text: activeEl.value.slice(start, end),
          rect: activeEl.getBoundingClientRect()
        };
      }
      if (activeEl.value.trim().length > 0) {
        return {
          kind: "input",
          element: activeEl,
          start: 0,
          end: activeEl.value.length,
          text: activeEl.value,
          rect: activeEl.getBoundingClientRect()
        };
      }
      return null;
    }

    // 2. Contenteditable / rich editors (LinkedIn, Gmail, WhatsApp Web) or page selection
    const sel = window.getSelection();
    if (sel && sel.rangeCount > 0 && !sel.isCollapsed) {
      const range = sel.getRangeAt(0);
      const text = sel.toString();
      if (text.trim().length > 0) {
        const container = range.commonAncestorContainer;
        const host =
          container.nodeType === 1 ? container : container.parentElement;
        const editable = host ? host.closest('[contenteditable="true"]') : null;
        return {
          kind: editable ? "contenteditable" : "readonly",
          element: editable || host,
          range: range.cloneRange(),
          text,
          rect: range.getBoundingClientRect()
        };
      }
    }

    return null;
  }

  function applyReplacement(ctx, newText) {
    if (!ctx) return;

    if (ctx.kind === "input") {
      const el = ctx.element;
      el.focus();
      el.setSelectionRange(ctx.start, ctx.end);
      el.setRangeText(newText, ctx.start, ctx.end, "select");
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return;
    }

    if (ctx.kind === "contenteditable") {
      ctx.element.focus();
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(ctx.range);
      const ok = document.execCommand("insertText", false, newText);
      if (!ok) {
        ctx.range.deleteContents();
        ctx.range.insertNode(document.createTextNode(newText));
      }
      ctx.element.dispatchEvent(new Event("input", { bubbles: true }));
      return;
    }

    // Fallback for read-only selection: copy to clipboard
    navigator.clipboard?.writeText(newText).catch(() => {});
  }

  function buildWordDiffHtml(orig, fixed) {
    const a = orig.trim().split(/\s+/);
    const b = fixed.trim().split(/\s+/);
    const m = a.length;
    const n = b.length;

    // Standard LCS table so unchanged words never drift out of alignment
    const dp = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0));
    for (let i = m - 1; i >= 0; i--) {
      for (let j = n - 1; j >= 0; j--) {
        if (a[i] === b[j]) {
          dp[i][j] = 1 + dp[i + 1][j + 1];
        } else {
          dp[i][j] = Math.max(dp[i + 1][j], dp[i][j + 1]);
        }
      }
    }

    const html = [];
    let i = 0;
    let j = 0;
    while (i < m && j < n) {
      if (a[i] === b[j]) {
        html.push(escapeHtml(b[j]));
        i++;
        j++;
      } else if (dp[i + 1][j] >= dp[i][j + 1]) {
        html.push(`<del>${escapeHtml(a[i])}</del>`);
        i++;
      } else {
        html.push(`<ins>${escapeHtml(b[j])}</ins>`);
        j++;
      }
    }
    while (i < m) html.push(`<del>${escapeHtml(a[i++])}</del>`);
    while (j < n) html.push(`<ins>${escapeHtml(b[j++])}</ins>`);
    return html.join(" ");
  }

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function closePopover() {
    if (popoverEl) {
      popoverEl.remove();
      popoverEl = null;
    }
  }

  function showPopover(rect, contentHtml) {
    closePopover();
    popoverEl = document.createElement("div");
    popoverEl.id = "bilgeimla-popover";
    popoverEl.innerHTML = contentHtml;
    document.body.appendChild(popoverEl);

    const top = Math.min(
      window.innerHeight - 230,
      Math.max(12, (rect?.bottom || 120) + 10)
    );
    const left = Math.min(
      window.innerWidth - 440,
      Math.max(12, rect?.left || 24)
    );
    popoverEl.style.top = `${top}px`;
    popoverEl.style.left = `${left}px`;
  }

  function triggerCorrection() {
    const ctx = captureSelection();
    if (!ctx) {
      showPopover(null, `
        <div class="bi-head">
          <span class="bi-logo">B</span>
          <strong>Bilgeİmla</strong>
        </div>
        <div class="bi-msg">Düzeltmek için bir metin seçin veya metin kutusuna tıklayın.</div>
      `);
      setTimeout(closePopover, 2200);
      return;
    }

    activeContext = ctx;
    showPopover(ctx.rect, `
      <div class="bi-head">
        <span class="bi-logo">B</span>
        <strong>Bilgeİmla</strong>
        <span class="bi-badge">Kontrol ediliyor...</span>
      </div>
      <div class="bi-msg">Metin yalnızca imla ve noktalama açısından inceleniyor...</div>
    `);

    chrome.runtime.sendMessage(
      { type: "BILGE_API_CORRECT", text: ctx.text },
      (res) => {
        if (!res || !res.ok) {
          showPopover(ctx.rect, `
            <div class="bi-head">
              <span class="bi-logo">B</span>
              <strong>Bilgeİmla</strong>
              <span class="bi-badge bi-err">Bağlantı Hatası</span>
            </div>
            <div class="bi-msg">${escapeHtml(res?.error || "Bilinmeyen hata.")}</div>
          `);
          setTimeout(closePopover, 3500);
          return;
        }

        const { duzeltilmis, degisti, guardrail_gecti, sure_ms, motor } = res.data;

        if (!degisti) {
          const badgeText = guardrail_gecti ? `Kusursuz · ${sure_ms} ms` : `Koruma · ${sure_ms} ms`;
          const msgText = guardrail_gecti
            ? "İmla, noktalama veya boşluk hatası bulunamadı."
            : "Model çıktısı kelime koruma filtresine takıldığı için orijinal metin korundu.";
          showPopover(ctx.rect, `
            <div class="bi-head">
              <span class="bi-logo">B</span>
              <strong>Bilgeİmla</strong>
              <span class="bi-badge ${guardrail_gecti ? "bi-ok" : "bi-err"}">${badgeText}</span>
            </div>
            <div class="bi-msg">${msgText}</div>
          `);
          setTimeout(closePopover, 2500);
          return;
        }

        if (!settings.showDiff || ctx.kind === "readonly") {
          applyReplacement(activeContext, duzeltilmis);
          showPopover(ctx.rect, `
            <div class="bi-head">
              <span class="bi-logo">B</span>
              <strong>Bilgeİmla</strong>
              <span class="bi-badge bi-ok">Düzeltildi · ${sure_ms} ms</span>
            </div>
            <div class="bi-msg">${ctx.kind === "readonly" ? "Düzeltilmiş metin panoya kopyalandı." : "İmla ve noktalama güncellendi."}</div>
          `);
          setTimeout(closePopover, 1800);
          return;
        }

        const diffHtml = buildWordDiffHtml(ctx.text, duzeltilmis);
        showPopover(ctx.rect, `
          <div class="bi-head">
            <span class="bi-logo">B</span>
            <strong>Bilgeİmla Önizleme</strong>
            <span class="bi-badge bi-ok">${sure_ms} ms · ${escapeHtml(motor)}</span>
          </div>
          <div class="bi-diff">${diffHtml}</div>
          <div class="bi-actions">
            <button id="bilgeimla-cancel" class="bi-btn bi-btn-sec">İptal (Esc)</button>
            <button id="bilgeimla-apply" class="bi-btn bi-btn-pri">✓ Uygula (Enter)</button>
          </div>
        `);

        popoverEl.querySelector("#bilgeimla-cancel").onclick = closePopover;
        popoverEl.querySelector("#bilgeimla-apply").onclick = () => {
          applyReplacement(activeContext, duzeltilmis);
          closePopover();
        };
      }
    );
  }
})();
