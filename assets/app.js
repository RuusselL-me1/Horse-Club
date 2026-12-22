document.addEventListener("DOMContentLoaded", () => {
  const toggleBtn = document.querySelector("[data-drawer-toggle]");
  const drawer = document.querySelector("[data-drawer]");
  if (toggleBtn && drawer) {
    toggleBtn.addEventListener("click", () => {
      const opened = drawer.classList.toggle("is-open");
      toggleBtn.setAttribute("aria-expanded", opened ? "true" : "false");
    });
  }

  document.querySelectorAll("[data-banner-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const box = btn.closest(".banner");
      if (box) box.remove();
    });
  });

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

  const visitDate = document.querySelector('input[type="date"][name="visit_date"]');
  if (visitDate && !visitDate.min) {
    visitDate.min = new Date().toISOString().slice(0, 10);
  }

  const weatherOutput = document.querySelector("[data-weather-output]");
  const weatherRefresh = document.querySelector("[data-weather-refresh]");
  const loadWeather = async () => {
    if (!weatherOutput) return;
    const dVal = visitDate && visitDate.value ? visitDate.value : "";
    const qs = new URLSearchParams();
    if (dVal) qs.set("date", dVal);
    weatherOutput.textContent = "Запрашиваем прогноз Open-Meteo...";
    try {
      const res = await fetch(`/api/weather?${qs.toString()}`, { headers: { Accept: "application/json" } });
      const data = await res.json();
      if (res.ok && data.ok) {
        weatherOutput.innerHTML =
          `<div><strong>${data.date} · ${data.condition}</strong></div>` +
          `<div class="num" style="margin:4px 0;">Температура: <strong>${data.temp_min}…${data.temp_max} °C</strong> · ветер до ${data.wind_max} км/ч · осадки ${data.precip_prob}%</div>` +
          `<div style="color:var(--forest); font-weight:600; margin-top:4px;">${data.recommendation}</div>` +
          `<div class="muted" style="font-size:0.8rem; margin-top:2px;">${data.detail} (${data.source})</div>`;
      } else {
        weatherOutput.innerHTML = `<div class="muted">${data.error || "Прогноз временно недоступен."}</div>`;
      }
    } catch {
      weatherOutput.innerHTML = `<div class="muted">Не удалось связаться с сервисом погоды. Крытый манеж работает штатно.</div>`;
    }
  };
  if (weatherOutput) {
    loadWeather();
    if (visitDate) visitDate.addEventListener("change", loadWeather);
    if (weatherRefresh) weatherRefresh.addEventListener("click", loadWeather);
  }

  const currencyForm = document.querySelector('form[action="/services"]');
  if (currencyForm) {
    currencyForm.addEventListener("submit", async (ev) => {
      const srvEl = currencyForm.querySelector('select[name="service_id"]');
      const curEl = currencyForm.querySelector('select[name="currency"]');
      const modeEl = currencyForm.querySelector('input[name="api_mode"]');
      if (!srvEl || !curEl) return;
      ev.preventDefault();
      let box = currencyForm.parentElement.querySelector("[data-currency-live]");
      if (!box) {
        box = document.createElement("div");
        box.dataset.currencyLive = "1";
        box.style.marginTop = "14px";
        currencyForm.parentElement.appendChild(box);
      }
      box.innerHTML = '<div class="muted">Запрашиваем актуальный курс валют...</div>';
      const qs = new URLSearchParams({ service_id: srvEl.value, currency: curEl.value });
      if (modeEl && modeEl.value) qs.set("mode", modeEl.value);
      try {
        const res = await fetch(`/api/currency/convert?${qs.toString()}`, { headers: { Accept: "application/json" } });
        const data = await res.json();
        if (res.ok && data.ok) {
          box.innerHTML =
            `<div class="banner" style="margin:0;"><span><strong>${data.service_title}:</strong> ${data.price_rub} ₽ ≈ <strong>${data.formatted}</strong> (курс 1 ${data.currency} = ${data.rate_formatted} ₽ на ${data.date}, ${data.source})</span></div>`;
        } else {
          box.innerHTML = `<div class="banner banner-err" style="margin:0;"><span>${data.error || "Сервис курсов временно недоступен."}</span></div>`;
        }
      } catch {
        box.innerHTML = '<div class="banner banner-err" style="margin:0;"><span>Ошибка сети при обращении к API курсов валют.</span></div>';
      }
    });
  }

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
      if (priceNode) priceNode.textContent = `${price.toLocaleString("ru-RU")} ₽`;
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

  document.querySelectorAll("[data-ask]").forEach((form) => {
    form.addEventListener("submit", (ev) => {
      const text = form.getAttribute("data-ask");
      if (text && !window.confirm(text)) {
        ev.preventDefault();
      }
    });
  });
});
