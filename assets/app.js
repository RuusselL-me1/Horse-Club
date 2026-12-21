document.addEventListener("DOMContentLoaded", () => {
  // Мобильная навигация
  const toggleBtn = document.querySelector("[data-drawer-toggle]");
  const drawer = document.querySelector("[data-drawer]");
  if (toggleBtn && drawer) {
    toggleBtn.addEventListener("click", () => {
      const opened = drawer.classList.toggle("is-open");
      toggleBtn.setAttribute("aria-expanded", opened ? "true" : "false");
    });
  }

  // Закрытие уведомлений
  document.querySelectorAll("[data-banner-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const box = btn.closest(".banner");
      if (box) box.remove();
    });
  });

  // Резервная цепочка загрузки фото лошадей (primary -> fallback -> placeholder)
  document.querySelectorAll("img[data-fallback]").forEach((img) => {
    const handleErr = () => {
      const step = img.dataset.errStep || "0";
      if (step === "0" && img.dataset.fallback) {
        img.dataset.errStep = "1";
        img.src = img.dataset.fallback;
      } else if (step !== "2") {
        img.dataset.errStep = "2";
        img.src = "/assets/horse_placeholder.svg";
      }
    };
    img.addEventListener("error", handleErr);
    if (img.complete && img.naturalWidth === 0) {
      handleErr();
    }
  });

  // Ограничение минимальной даты визита сегодняшним днём
  const visitDate = document.querySelector('input[type="date"][name="visit_date"]');
  if (visitDate && !visitDate.min) {
    visitDate.min = new Date().toISOString().slice(0, 10);
  }

  // Живое обновление сводки услуги и фото выбранной лошади на странице записи
  const reserveForm = document.querySelector("[data-reserve-form]");
  if (reserveForm) {
    const select = reserveForm.querySelector('select[name="service_id"]');
    const priceNode = document.querySelector("[data-preview-price]");
    const durNode = document.querySelector("[data-preview-dur]");
    const descNode = document.querySelector("[data-preview-desc]");

    const syncService = () => {
      const opt = select ? select.selectedOptions[0] : null;
      if (!opt) return;
      const price = parseInt(opt.dataset.price || "0", 10);
      if (priceNode) priceNode.textContent = `${price.toLocaleString("ru-RU")} ₽`;
      if (durNode) durNode.textContent = `${opt.dataset.duration || "60"} мин`;
      if (descNode) descNode.textContent = opt.dataset.desc || "";
    };

    if (select) {
      select.addEventListener("change", syncService);
      syncService();
    }

    const horseSelect = reserveForm.querySelector('select[name="horse_id"]');
    const hpBox = document.querySelector("[data-horse-preview]");
    const hpImg = document.querySelector("[data-hp-img]");
    const hpName = document.querySelector("[data-hp-name]");
    const hpMeta = document.querySelector("[data-hp-meta]");

    const syncHorse = () => {
      if (!horseSelect || !hpBox) return;
      const opt = horseSelect.selectedOptions[0];
      if (!opt || !opt.value) {
        hpBox.classList.remove("is-visible");
        return;
      }
      const photo = opt.dataset.photo || "/assets/horse_placeholder.svg";
      const fb = opt.dataset.fallback || "";
      if (hpImg) {
        hpImg.dataset.errStep = "0";
        hpImg.dataset.fallback = fb;
        hpImg.src = photo;
        hpImg.alt = opt.dataset.name || "";
      }
      if (hpName) hpName.textContent = opt.dataset.name || opt.textContent;
      if (hpMeta) hpMeta.textContent = `${opt.dataset.breed || ""} · ${opt.dataset.coat || ""} · уровень: ${opt.dataset.level || ""}`;
      hpBox.classList.add("is-visible");
    };

    if (horseSelect) {
      horseSelect.addEventListener("change", syncHorse);
      syncHorse();
    }
  }

  // Подтверждение опасных действий
  document.querySelectorAll("[data-ask]").forEach((form) => {
    form.addEventListener("submit", (ev) => {
      const text = form.getAttribute("data-ask");
      if (text && !window.confirm(text)) {
        ev.preventDefault();
      }
    });
  });
});
