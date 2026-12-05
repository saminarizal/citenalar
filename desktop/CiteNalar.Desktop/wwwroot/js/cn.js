// CiteNalar shell helpers (docs/27 §5): pintasan keyboard, fokus, dan panel yang bisa diubah lebarnya.
// Tidak ada akses jaringan dan tidak ada penyimpanan di sini; preferensi disimpan oleh .NET (MAUI Preferences).
window.cn = (function () {
  let shortcutRef = null;

  function onKey(e) {
    if (!shortcutRef) return;
    const mod = e.ctrlKey || e.metaKey;
    if (mod && !e.shiftKey && !e.altKey && (e.key === "k" || e.key === "K")) {
      e.preventDefault();
      shortcutRef.invokeMethodAsync("OnShortcut", "palette");
    } else if (mod && !e.shiftKey && !e.altKey && (e.key === "b" || e.key === "B")) {
      e.preventDefault();
      shortcutRef.invokeMethodAsync("OnShortcut", "sidebar");
    }
  }

  return {
    registerShortcuts(ref) {
      shortcutRef = ref;
      document.removeEventListener("keydown", onKey);
      document.addEventListener("keydown", onKey);
    },
    unregisterShortcuts() {
      shortcutRef = null;
      document.removeEventListener("keydown", onKey);
    },
    isMac() {
      return /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
    },
    focus(el) {
      if (el && el.focus) el.focus();
    },
    focusById(id) {
      const el = document.getElementById(id);
      if (el) el.focus();
    },
    scrollIntoView(id) {
      const el = document.getElementById(id);
      if (el) el.scrollIntoView({ block: "nearest" });
    },
    // Pemisah panel: seret dengan pointer atau panah kiri/kanan (aksesibel keyboard).
    // Lebar disimpan sebagai CSS variable --cn-pane-<name> pada container; .NET dipanggil saat selesai.
    attachResizer(handle, container, name, min, max, ref) {
      if (!handle || !container) return;
      const prop = "--cn-pane-" + name;
      const current = () => parseInt(getComputedStyle(container).getPropertyValue(prop), 10) || min;
      const side = handle.dataset.side === "right" ? -1 : 1; // panel di kanan pemisah: tarik kiri = melebar
      const set = (px) => {
        const v = Math.max(min, Math.min(max, Math.round(px)));
        container.style.setProperty(prop, v + "px");
        handle.setAttribute("aria-valuenow", String(v));
        return v;
      };
      handle.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        handle.setPointerCapture(e.pointerId);
        const startX = e.clientX, startW = current();
        container.classList.add("is-resizing");
        const move = (ev) => set(startW + side * (ev.clientX - startX));
        const up = () => {
          handle.removeEventListener("pointermove", move);
          handle.removeEventListener("pointerup", up);
          container.classList.remove("is-resizing");
          ref.invokeMethodAsync("OnPaneResized", name, current());
        };
        handle.addEventListener("pointermove", move);
        handle.addEventListener("pointerup", up);
      });
      handle.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        const delta = (e.key === "ArrowRight" ? 16 : -16) * side;
        ref.invokeMethodAsync("OnPaneResized", name, set(current() + delta));
      });
    },
  };
})();
