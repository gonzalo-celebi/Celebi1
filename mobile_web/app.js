(() => {
  "use strict";

  const SUBJECT_COLORS = {
    APMD: "#4D96FF",
    BDNR: "#D4AC0D",
    PBDA: "#FF6B6B",
    PSAL: "#8BD468",
    ENGL: "#9B59B6"
  };

  const CATEGORY_COLORS = {
    "Examen": "#FF6B6B",
    "Entrega": "#4D96FF",
    "Prácticas": "#FFD93D",
    "Fútbol": "#FF9F43",
    "Otro": "#A3E487"
  };

  const CATEGORY_ORDER = ["Examen", "Entrega", "Prácticas", "Fútbol", "Otro"];

  const MONTH_NAMES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
  ];

  const TAB_TITLES = {
    dashboard: "Resumen de 7 días",
    horario: "Horario semanal",
    calendario: "Calendario y entregas",
    todo: "To-Do List"
  };

  const CACHE_TTL_MS = 60 * 1000;
  const AUTH_TOKEN_KEY = "celebi_auth_token";

  const now = new Date();
  const state = {
    activeTab: "dashboard",
    horarioMode: "day",
    horarioEditMode: false,
    selectedDay: getInitialWeekday(),
    calYear: now.getFullYear(),
    calMonth: now.getMonth() + 1,
    selectedDate: formatDateIso(now),
    activeCategories: new Set(CATEGORY_ORDER),
    knownCategories: [...CATEGORY_ORDER],
    pinRequired: false,
    dashboard: null,
    horario: null,
    eventos: [],
    tareas: { activas: [], archivadas: [] },
    loaded: {
      dashboard: false,
      horario: false,
      calendario: false,
      todo: false
    },
    lastFetched: {
      dashboard: 0,
      horario: 0,
      calendario: 0,
      todo: 0
    }
  };

  function getInitialWeekday() {
    const jsDay = new Date().getDay(); // 0=Dom..6=Sab
    const names = ["Lunes", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Lunes"];
    return names[jsDay] || "Lunes";
  }

  function formatDateIso(d) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  function formatHumanDate(iso) {
    const [y, m, d] = iso.split("-").map(Number);
    if (!y || !m || !d) return iso;
    return `${d} de ${MONTH_NAMES[m - 1]}, ${y}`;
  }

  function escapeHtml(value) {
    const div = document.createElement("div");
    div.textContent = value == null ? "" : String(value);
    return div.innerHTML;
  }

  function getCategoryColor(cat) {
    return CATEGORY_COLORS[cat] || "#8BD468";
  }

  function getSubjectColor(subject) {
    return SUBJECT_COLORS[subject] || "#555555";
  }

  function getAuthToken() {
    try {
      return localStorage.getItem(AUTH_TOKEN_KEY) || "";
    } catch {
      return "";
    }
  }

  function setAuthToken(token) {
    try {
      if (token) {
        localStorage.setItem(AUTH_TOKEN_KEY, token);
      } else {
        localStorage.removeItem(AUTH_TOKEN_KEY);
      }
    } catch {
      // Ignorar si el almacenamiento está restringido
    }
  }

  function isTabFresh(tab) {
    return Boolean(state.loaded[tab]) && (Date.now() - state.lastFetched[tab]) < CACHE_TTL_MS;
  }

  function invalidateTabs(...tabs) {
    const targets = tabs.length > 0 ? tabs : ["dashboard", "horario", "calendario", "todo"];
    for (const tab of targets) {
      if (Object.prototype.hasOwnProperty.call(state.lastFetched, tab)) {
        state.lastFetched[tab] = 0;
      }
    }
  }

  function resetMemoryCache() {
    state.dashboard = null;
    state.horario = null;
    state.eventos = [];
    state.tareas = { activas: [], archivadas: [] };
    for (const tab of ["dashboard", "horario", "calendario", "todo"]) {
      state.loaded[tab] = false;
      state.lastFetched[tab] = 0;
    }
  }

  function clearApiCaches() {
    if ("caches" in window) {
      caches.keys().then((keys) =>
        Promise.all(
          keys
            .filter((k) => k.startsWith("celebi-api-"))
            .map((k) => caches.delete(k))
        )
      ).catch(() => {});
    }
  }

  function isAppLocked() {
    const appShell = document.getElementById("app-shell");
    return Boolean(appShell && appShell.hidden);
  }

  function showPinScreen(errorMessage = "") {
    const lockScreen = document.getElementById("pin-lock-screen");
    const appShell = document.getElementById("app-shell");
    const pinError = document.getElementById("pin-error");
    const pinInput = document.getElementById("pin-input");
    const pinCard = document.getElementById("pin-card");

    if (appShell) appShell.hidden = true;
    if (lockScreen) lockScreen.hidden = false;

    if (pinError) {
      if (errorMessage) {
        pinError.textContent = errorMessage;
        pinError.hidden = false;
      } else {
        pinError.textContent = "";
        pinError.hidden = true;
      }
    }

    if (errorMessage && pinCard) {
      pinCard.classList.remove("is-shake");
      void pinCard.offsetWidth;
      pinCard.classList.add("is-shake");
    }

    if (pinInput) {
      pinInput.value = "";
      pinInput.focus();
    }
  }

  function unlockApp(pinRequired) {
    state.pinRequired = Boolean(pinRequired);
    const lockScreen = document.getElementById("pin-lock-screen");
    const appShell = document.getElementById("app-shell");
    const lockBtn = document.getElementById("btn-lock");
    const pinError = document.getElementById("pin-error");

    if (pinError) {
      pinError.textContent = "";
      pinError.hidden = true;
    }
    if (lockScreen) lockScreen.hidden = true;
    if (appShell) appShell.hidden = false;
    if (lockBtn) lockBtn.hidden = !state.pinRequired;
  }

  function lockApp(message = "") {
    setAuthToken("");
    resetMemoryCache();
    clearApiCaches();
    closeModal();
    showPinScreen(message);
  }

  function setSyncState(mode, label) {
    const pill = document.getElementById("sync-pill");
    const text = document.getElementById("sync-label");
    if (pill) pill.dataset.state = mode;
    if (text) text.textContent = label;
  }

  function showToast(message, isError = false) {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = isError ? "toast is-error" : "toast";
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 3400);
  }

  async function apiFetch(path, options = {}) {
    const { skipAuth = false, headers: customHeaders = {}, ...fetchOptions } = options;
    const headers = {
      "Content-Type": "application/json",
      ...customHeaders
    };
    const token = getAuthToken();
    if (!skipAuth && token) {
      headers.Authorization = `Bearer ${token}`;
    }

    setSyncState("syncing", "Sincronizando…");
    try {
      const res = await fetch(path, {
        headers,
        ...fetchOptions
      });

      const contentType = res.headers.get("content-type") || "";
      const body = contentType.includes("application/json")
        ? await res.json()
        : await res.text();

      if (res.status === 401 && !skipAuth) {
        setSyncState("offline", "Bloqueado");
        lockApp("Introduce tu PIN para continuar.");
        throw new Error((body && body.detail) || "Autenticación requerida.");
      }

      if (!res.ok) {
        const msg = (body && body.detail) ? body.detail : `Error HTTP ${res.status}`;
        throw new Error(msg);
      }

      setSyncState("synced", "Sincronizado");
      return body;
    } catch (err) {
      if (!navigator.onLine) {
        setSyncState("offline", "Sin conexión");
      } else {
        setSyncState("offline", "Error de red");
      }
      throw err;
    }
  }

  // --- NAVIGATION ---
  function renderTab(tab) {
    if (tab === "dashboard") {
      renderDashboard();
    } else if (tab === "horario") {
      renderHorario();
    } else if (tab === "calendario") {
      renderCalendario();
    } else if (tab === "todo") {
      renderTareas();
    }
  }

  function switchTab(tab, forceRefresh = false) {
    state.activeTab = tab;
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.tab === tab);
    });
    document.querySelectorAll(".view").forEach((sec) => {
      const match = sec.id === `view-${tab}`;
      sec.classList.toggle("is-active", match);
      sec.hidden = !match;
    });
    const sub = document.getElementById("topbar-subtitle");
    if (sub) sub.textContent = TAB_TITLES[tab] || "";

    if (state.loaded[tab]) {
      renderTab(tab);
    }
    if (forceRefresh || !isTabFresh(tab)) {
      loadTab(tab, forceRefresh).catch((err) => {
        if (!isAppLocked()) showToast(err.message, true);
      });
    } else {
      setSyncState("synced", "En caché");
    }
  }

  async function loadTab(tab, force = false) {
    if (tab === "dashboard") {
      await loadDashboard(force);
    } else if (tab === "horario") {
      await loadHorario(force);
    } else if (tab === "calendario") {
      await loadCalendario(force);
    } else if (tab === "todo") {
      await loadTareas(force);
    }
  }

  async function refreshAll(force = false, silent = false) {
    if (isAppLocked()) return;
    if (force) {
      invalidateTabs();
    }
    try {
      await loadTab(state.activeTab, force);
    } catch (err) {
      if (!silent && !isAppLocked()) showToast(err.message, true);
    }
  }

  // --- DASHBOARD ---
  async function loadDashboard(force = false) {
    if (!force && isTabFresh("dashboard")) {
      renderDashboard();
      return;
    }
    const data = await apiFetch("/api/dashboard");
    state.dashboard = data;
    state.loaded.dashboard = true;
    state.lastFetched.dashboard = Date.now();
    renderDashboard();
  }

  function renderDashboard() {
    const data = state.dashboard;
    if (!data) return;

    document.getElementById("dash-date").textContent = `📅 ${data.fecha_hoy}`;
    document.getElementById("dash-message").textContent = data.mensaje;

    const c = data.conteos || {};
    document.getElementById("dash-counts").innerHTML = `
      <span class="stat-chip">${c.examenes || 0} exámenes</span>
      <span class="stat-chip">${c.entregas || 0} entregas</span>
      <span class="stat-chip">${c.practicas || 0} prácticas</span>
      <span class="stat-chip">${c.tareas || 0} tareas</span>
    `;

    renderSummaryList(
      "sec-examenes",
      data.examenes,
      "exam",
      "Sin exámenes en el radar para esta semana. ¡Tranquilidad!",
      (ev) => ({ title: ev.titulo, meta: ev.info_tiempo })
    );
    renderSummaryList(
      "sec-entregas",
      data.entregas,
      "delivery",
      "No hay entregas pendientes para los próximos días.",
      (ev) => ({ title: ev.titulo, meta: ev.info_tiempo })
    );
    renderSummaryList(
      "sec-practicas",
      data.practicas,
      "practice",
      "No hay prácticas programadas esta semana.",
      (ev) => ({ title: ev.titulo, meta: ev.info_tiempo })
    );
    renderSummaryList(
      "sec-tareas",
      data.tareas,
      "task",
      "No tienes tareas pendientes que venzan pronto.",
      (t) => ({
        title: t.texto,
        meta: `${escapeHtml(t.fecha_formateada)}<span class="prio-badge">${escapeHtml(t.prioridad)}</span>`,
        rawMetaHtml: true
      })
    );
  }

  function renderSummaryList(containerId, items, accent, emptyText, mapper) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || items.length === 0) {
      el.innerHTML = `<p class="empty-state">${escapeHtml(emptyText)}</p>`;
      return;
    }
    el.innerHTML = items
      .map((item) => {
        const mapped = mapper(item);
        const metaHtml = mapped.rawMetaHtml ? mapped.meta : escapeHtml(mapped.meta);
        return `
          <div class="summary-item" data-accent="${accent}">
            <span class="summary-item-title">${escapeHtml(mapped.title)}</span>
            <span class="summary-item-meta">${metaHtml}</span>
          </div>
        `;
      })
      .join("");
  }

  // --- HORARIO ---
  async function loadHorario(force = false) {
    if (!force && isTabFresh("horario")) {
      renderHorario();
      return;
    }
    const data = await apiFetch("/api/horario");
    state.horario = data;
    state.loaded.horario = true;
    state.lastFetched.horario = Date.now();
    if (!data.dias.includes(state.selectedDay)) {
      state.selectedDay = data.dias[0] || "Lunes";
    }
    renderHorario();
  }

  function renderHorario() {
    const data = state.horario;
    if (!data) return;

    const editBtn = document.getElementById("btn-toggle-horario-edit");
    if (editBtn) {
      editBtn.textContent = state.horarioEditMode ? "✅ Terminar" : "✏️ Editar";
      editBtn.classList.toggle("btn-primary", state.horarioEditMode);
      editBtn.classList.toggle("btn-secondary", !state.horarioEditMode);
      editBtn.setAttribute("aria-pressed", String(state.horarioEditMode));
    }

    const hintEl = document.getElementById("horario-hint");
    if (hintEl) {
      hintEl.hidden = !state.horarioEditMode;
    }

    const dayTabs = document.getElementById("horario-day-tabs");
    dayTabs.hidden = state.horarioMode !== "day";
    dayTabs.innerHTML = data.dias
      .map((dia) => {
        const short = dia.slice(0, 3);
        const active = dia === state.selectedDay ? "is-active" : "";
        return `<button type="button" class="day-pill ${active}" data-day="${escapeHtml(dia)}" role="tab">${escapeHtml(short)}</button>`;
      })
      .join("");

    dayTabs.querySelectorAll(".day-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selectedDay = btn.dataset.day;
        renderHorario();
      });
    });

    const dayList = document.getElementById("horario-day-list");
    const weekWrap = document.getElementById("horario-week-wrap");
    dayList.hidden = state.horarioMode !== "day";
    weekWrap.hidden = state.horarioMode !== "week";

    document.getElementById("btn-view-day").classList.toggle("is-active", state.horarioMode === "day");
    document.getElementById("btn-view-week").classList.toggle("is-active", state.horarioMode === "week");

    if (state.horarioMode === "day") {
      const clasesDia = (data.clases && data.clases[state.selectedDay]) || {};
      dayList.innerHTML = data.franjas
        .map((franja) => {
          if (franja.es_descanso) {
            return `
              <div class="slot-row">
                <span class="slot-time">${escapeHtml(franja.etiqueta)}</span>
                <div class="slot-break">DESCANSO</div>
              </div>
            `;
          }
          const asig = clasesDia[franja.etiqueta] || "";
          let cellHtml;
          if (state.horarioEditMode) {
            const style = asig ? `style="background-color:${getSubjectColor(asig)}"` : "";
            const cls = asig ? "slot-cell-btn has-subject" : "slot-cell-btn";
            const label = asig || "+ Añadir clase";
            cellHtml = `
              <button type="button" class="${cls}" ${style} data-dia="${escapeHtml(state.selectedDay)}" data-hora="${escapeHtml(franja.etiqueta)}" data-asig="${escapeHtml(asig)}">
                ${escapeHtml(label)}
              </button>
            `;
          } else if (asig) {
            cellHtml = `
              <div class="slot-cell-display" style="background-color:${getSubjectColor(asig)}">
                ${escapeHtml(asig)}
              </div>
            `;
          } else {
            cellHtml = `<div class="slot-cell-empty" aria-hidden="true"></div>`;
          }

          return `
            <div class="slot-row">
              <span class="slot-time">${escapeHtml(franja.etiqueta)}</span>
              ${cellHtml}
            </div>
          `;
        })
        .join("");

      if (state.horarioEditMode) {
        dayList.querySelectorAll(".slot-cell-btn").forEach((btn) => {
          btn.addEventListener("click", () => openCellModal(btn.dataset.dia, btn.dataset.hora, btn.dataset.asig));
        });
      }
    } else {
      const weekGrid = document.getElementById("horario-week-grid");
      const headers = ["Hora", ...data.dias]
        .map((d) => `<div class="week-head">${escapeHtml(d)}</div>`)
        .join("");

      const rows = data.franjas
        .map((franja) => {
          const timeCol = `<div class="week-time">${escapeHtml(franja.etiqueta)}</div>`;
          if (franja.es_descanso) {
            return `${timeCol}<div class="week-break">DESCANSO</div>`;
          }
          const cells = data.dias
            .map((dia) => {
              const asig = (data.clases && data.clases[dia] && data.clases[dia][franja.etiqueta]) || "";
              if (state.horarioEditMode) {
                const style = asig ? `style="background-color:${getSubjectColor(asig)}"` : "";
                const cls = asig ? "slot-cell-btn has-subject" : "slot-cell-btn";
                return `
                  <button type="button" class="${cls}" ${style} data-dia="${escapeHtml(dia)}" data-hora="${escapeHtml(franja.etiqueta)}" data-asig="${escapeHtml(asig)}">
                    ${escapeHtml(asig || "+")}
                  </button>
                `;
              }
              if (asig) {
                return `
                  <div class="slot-cell-display" style="background-color:${getSubjectColor(asig)}">
                    ${escapeHtml(asig)}
                  </div>
                `;
              }
              return `<div class="slot-cell-empty" aria-hidden="true"></div>`;
            })
            .join("");
          return `${timeCol}${cells}`;
        })
        .join("");

      weekGrid.innerHTML = `${headers}${rows}`;
      if (state.horarioEditMode) {
        weekGrid.querySelectorAll(".slot-cell-btn").forEach((btn) => {
          btn.addEventListener("click", () => openCellModal(btn.dataset.dia, btn.dataset.hora, btn.dataset.asig));
        });
      }
    }
  }

  function openCellModal(dia, hora, actual) {
    const sugeridas = (state.horario && state.horario.asignaturas_sugeridas) || Object.keys(SUBJECT_COLORS);
    const body = document.createElement("div");
    body.innerHTML = `
      <p class="schedule-hint">${escapeHtml(dia)} · ${escapeHtml(hora)}</p>
      <div class="chip-grid" id="modal-subject-chips">
        ${sugeridas
          .map(
            (asig) => `
            <button type="button" class="subject-chip" data-asig="${escapeHtml(asig)}" style="background-color:${getSubjectColor(asig)}">
              ${escapeHtml(asig)}
            </button>
          `
          )
          .join("")}
      </div>
      <form id="modal-cell-form" class="todo-form">
        <label class="field-group">
          <span class="field-label">Asignatura personalizada</span>
          <input type="text" id="modal-cell-input" class="field-input" value="${escapeHtml(actual)}" placeholder="Ej: APMD" maxlength="32">
        </label>
        <div class="form-actions">
          ${actual ? `<button type="button" class="btn btn-danger" id="modal-cell-clear">Borrar clase</button>` : ""}
          <button type="submit" class="btn btn-primary">Guardar</button>
        </div>
      </form>
    `;

    openModal(`Editar clase`, body);

    const saveCell = async (valor) => {
      try {
        await apiFetch("/api/horario/celda", {
          method: "PUT",
          body: JSON.stringify({ dia, hora, asignatura: valor })
        });
        closeModal();
        invalidateTabs("horario");
        await loadHorario(true);
        showToast(valor.trim() ? "Clase guardada." : "Clase eliminada.");
      } catch (err) {
        showToast(err.message, true);
      }
    };

    body.querySelectorAll(".subject-chip").forEach((chip) => {
      chip.addEventListener("click", () => saveCell(chip.dataset.asig));
    });

    const clearBtn = body.querySelector("#modal-cell-clear");
    if (clearBtn) {
      clearBtn.addEventListener("click", () => saveCell(""));
    }

    body.querySelector("#modal-cell-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const val = body.querySelector("#modal-cell-input").value.trim().toUpperCase();
      saveCell(val);
    });
  }

  function openFranjasModal() {
    if (!state.horario) return;
    const originales = new Set(state.horario.franjas.map((f) => f.etiqueta));
    const draft = state.horario.franjas.map((f) => ({
      etiqueta: f.etiqueta,
      es_descanso: Boolean(f.es_descanso),
      etiqueta_anterior: f.etiqueta
    }));

    const wrapper = document.createElement("div");
    wrapper.innerHTML = `
      <p class="schedule-hint">Al renombrar o reordenar una franja se mantienen las asignaturas asignadas.</p>
      <div class="slot-editor-list" id="slot-editor-list"></div>
      <div class="toolbar">
        <button type="button" class="btn btn-secondary btn-sm" id="slot-add-btn">+ Añadir franja</button>
        <div class="form-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="slot-cancel-btn">Cancelar</button>
          <button type="button" class="btn btn-primary btn-sm" id="slot-save-btn">Guardar cambios</button>
        </div>
      </div>
    `;

    const listEl = wrapper.querySelector("#slot-editor-list");

    const renderDraft = () => {
      listEl.innerHTML = "";
      draft.forEach((item, idx) => {
        const row = document.createElement("div");
        row.className = "slot-editor-row";
        row.innerHTML = `
          <input type="text" class="field-input" value="${escapeHtml(item.etiqueta)}" placeholder="09:00-10:10" aria-label="Franja ${idx + 1}">
          <label class="slot-break-toggle">
            <input type="checkbox" ${item.es_descanso ? "checked" : ""}>
            <span>Descanso</span>
          </label>
          <button type="button" class="icon-btn" data-act="up" ${idx === 0 ? "disabled" : ""} aria-label="Subir">↑</button>
          <button type="button" class="icon-btn" data-act="down" ${idx === draft.length - 1 ? "disabled" : ""} aria-label="Bajar">↓</button>
          <button type="button" class="icon-btn" data-act="del" ${draft.length <= 1 ? "disabled" : ""} aria-label="Eliminar">🗑️</button>
        `;

        const input = row.querySelector('input[type="text"]');
        const chk = row.querySelector('input[type="checkbox"]');
        input.addEventListener("input", () => {
          item.etiqueta = input.value;
        });
        chk.addEventListener("change", () => {
          item.es_descanso = chk.checked;
        });

        row.querySelector('[data-act="up"]').addEventListener("click", () => {
          if (idx === 0) return;
          [draft[idx - 1], draft[idx]] = [draft[idx], draft[idx - 1]];
          renderDraft();
        });
        row.querySelector('[data-act="down"]').addEventListener("click", () => {
          if (idx >= draft.length - 1) return;
          [draft[idx + 1], draft[idx]] = [draft[idx], draft[idx + 1]];
          renderDraft();
        });
        row.querySelector('[data-act="del"]').addEventListener("click", () => {
          if (draft.length <= 1) return;
          draft.splice(idx, 1);
          renderDraft();
        });

        listEl.appendChild(row);
      });
    };

    renderDraft();
    openModal("Editar franjas horarias", wrapper);

    wrapper.querySelector("#slot-add-btn").addEventListener("click", () => {
      draft.push({ etiqueta: "", es_descanso: false, etiqueta_anterior: null });
      renderDraft();
      const inputs = listEl.querySelectorAll('input[type="text"]');
      if (inputs.length) inputs[inputs.length - 1].focus();
    });

    wrapper.querySelector("#slot-cancel-btn").addEventListener("click", closeModal);

    wrapper.querySelector("#slot-save-btn").addEventListener("click", async () => {
      const cleaned = draft.map((d) => ({
        etiqueta: d.etiqueta.trim(),
        es_descanso: Boolean(d.es_descanso),
        etiqueta_anterior: d.etiqueta_anterior
      }));

      if (cleaned.some((d) => !d.etiqueta)) {
        showToast("Ninguna franja puede quedar vacía.", true);
        return;
      }

      const seen = new Set();
      for (const d of cleaned) {
        if (seen.has(d.etiqueta)) {
          showToast(`La franja '${d.etiqueta}' está repetida.`, true);
          return;
        }
        seen.add(d.etiqueta);
      }

      const survivors = new Set(cleaned.map((d) => d.etiqueta_anterior).filter(Boolean));
      const deleted = [...originales].filter((e) => !survivors.has(e));
      if (deleted.length > 0 && state.horario && state.horario.clases) {
        let affected = 0;
        for (const dayClasses of Object.values(state.horario.clases)) {
          for (const h of deleted) {
            if (dayClasses[h]) affected += 1;
          }
        }
        if (affected > 0) {
          const ok = window.confirm(
            `Las franjas eliminadas (${deleted.join(", ")}) tienen ${affected} clase(s) asignada(s) que también se borrarán. ¿Continuar?`
          );
          if (!ok) return;
        }
      }

      try {
        await apiFetch("/api/horario/franjas", {
          method: "PUT",
          body: JSON.stringify({ franjas: cleaned })
        });
        closeModal();
        invalidateTabs("horario");
        await loadHorario(true);
        showToast("Franjas horarias actualizadas.");
      } catch (err) {
        showToast(err.message, true);
      }
    });
  }

  async function exportarPlantilla() {
    try {
      const plantilla = await apiFetch("/api/horario/plantilla");
      const blob = new Blob([JSON.stringify(plantilla, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "plantilla_horario_celebi.json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      showToast("Plantilla exportada (sin exámenes ni tareas).");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function handleImportFile(file) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      try {
        const parsed = JSON.parse(String(reader.result || "{}"));
        if (!parsed || !Array.isArray(parsed.franjas) || parsed.franjas.length === 0) {
          throw new Error("El JSON debe incluir una lista no vacía en 'franjas'.");
        }
        const ok = window.confirm(
          `Se importarán ${parsed.franjas.length} franja(s) horaria(s) reemplazando tu horario actual (tus exámenes y tareas no se tocarán). ¿Continuar?`
        );
        if (!ok) return;
        await apiFetch("/api/horario/plantilla", {
          method: "POST",
          body: JSON.stringify(parsed)
        });
        invalidateTabs("horario");
        await loadHorario(true);
        showToast("Plantilla de horario importada.");
      } catch (err) {
        showToast(err.message || "Archivo JSON inválido.", true);
      }
    };
    reader.readAsText(file);
  }

  // --- CALENDARIO ---
  async function loadCalendario(force = false) {
    if (!force && isTabFresh("calendario")) {
      renderCalendario();
      return;
    }
    const data = await apiFetch("/api/eventos");
    state.eventos = data.eventos || [];
    state.loaded.calendario = true;
    state.lastFetched.calendario = Date.now();
    const serverCats = data.categorias || CATEGORY_ORDER;

    for (const cat of serverCats) {
      if (!state.knownCategories.includes(cat)) {
        state.knownCategories.push(cat);
        state.activeCategories.add(cat);
      }
    }
    renderCalendario();
  }

  function renderCalendario() {
    const monthTitle = document.getElementById("cal-month-label");
    monthTitle.textContent = `${MONTH_NAMES[state.calMonth - 1]} ${state.calYear}`;

    const catOrderMap = new Map(CATEGORY_ORDER.map((c, idx) => [c, idx]));
    const eventosPorDia = new Map();
    for (const ev of state.eventos) {
      if (!state.activeCategories.has(ev.categoria)) continue;
      if (!eventosPorDia.has(ev.fecha)) eventosPorDia.set(ev.fecha, []);
      eventosPorDia.get(ev.fecha).push(ev.categoria);
    }
    for (const list of eventosPorDia.values()) {
      list.sort((a, b) => {
        const oa = catOrderMap.has(a) ? catOrderMap.get(a) : CATEGORY_ORDER.length;
        const ob = catOrderMap.has(b) ? catOrderMap.get(b) : CATEGORY_ORDER.length;
        return oa !== ob ? oa - ob : a.localeCompare(b);
      });
    }

    const firstDay = new Date(state.calYear, state.calMonth - 1, 1);
    const startOffset = (firstDay.getDay() + 6) % 7; // 0 = Lunes
    const gridStart = new Date(state.calYear, state.calMonth - 1, 1 - startOffset);
    const todayIso = formatDateIso(new Date());

    const grid = document.getElementById("cal-grid");
    grid.innerHTML = "";

    for (let i = 0; i < 42; i++) {
      const cellDate = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
      const iso = formatDateIso(cellDate);
      const isCurrentMonth = cellDate.getMonth() + 1 === state.calMonth;
      const isWeekend = cellDate.getDay() === 0 || cellDate.getDay() === 6;
      const isToday = iso === todayIso;
      const isSelected = iso === state.selectedDate;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "cal-cell";
      if (isWeekend) btn.classList.add("is-weekend");
      if (!isCurrentMonth) btn.classList.add("is-other-month");
      if (isToday) btn.classList.add("is-today");
      if (isSelected) btn.classList.add("is-selected");
      btn.dataset.date = iso;

      const numSpan = document.createElement("span");
      numSpan.className = "cal-day-num";
      numSpan.textContent = String(cellDate.getDate());
      btn.appendChild(numSpan);

      const dotsWrap = document.createElement("span");
      dotsWrap.className = "cal-dots";
      const cats = eventosPorDia.get(iso) || [];
      const maxDots = 9;
      const visibleCats = cats.length > maxDots ? cats.slice(0, maxDots - 1) : cats;
      const extra = cats.length - visibleCats.length;

      for (const cat of visibleCats) {
        const dot = document.createElement("span");
        dot.className = "cal-dot";
        dot.style.backgroundColor = getCategoryColor(cat);
        dot.title = cat;
        dotsWrap.appendChild(dot);
      }

      if (extra > 0) {
        const badge = document.createElement("span");
        badge.className = "cal-dot-extra";
        badge.textContent = `+${extra}`;
        dotsWrap.appendChild(badge);
      }

      btn.appendChild(dotsWrap);
      btn.addEventListener("click", () => {
        state.selectedDate = iso;
        if (!isCurrentMonth) {
          state.calYear = cellDate.getFullYear();
          state.calMonth = cellDate.getMonth() + 1;
        }
        renderCalendario();
      });

      grid.appendChild(btn);
    }

    // Filtros
    const filtersEl = document.getElementById("cal-filters");
    filtersEl.innerHTML = state.knownCategories
      .map((cat) => {
        const active = state.activeCategories.has(cat) ? "is-active" : "";
        return `
          <button type="button" class="filter-chip ${active}" data-cat="${escapeHtml(cat)}">
            <span class="cal-dot" style="background-color:${getCategoryColor(cat)}"></span>
            <span>${escapeHtml(cat)}</span>
          </button>
        `;
      })
      .join("");

    filtersEl.querySelectorAll(".filter-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const cat = chip.dataset.cat;
        if (state.activeCategories.has(cat)) {
          state.activeCategories.delete(cat);
        } else {
          state.activeCategories.add(cat);
        }
        renderCalendario();
      });
    });

    // Lista del día seleccionado
    document.getElementById("cal-selected-label").textContent = formatHumanDate(state.selectedDate);
    const listEl = document.getElementById("cal-events-list");
    const dayEvents = state.eventos.filter(
      (ev) => ev.fecha === state.selectedDate && state.activeCategories.has(ev.categoria)
    );

    if (dayEvents.length === 0) {
      listEl.innerHTML = `<p class="empty-state">No hay eventos visibles para este día.</p>`;
      return;
    }

    listEl.innerHTML = dayEvents
      .map((ev) => {
        const horaHtml = ev.hora ? `<strong>[${escapeHtml(ev.hora)}]</strong> ` : "";
        return `
          <div class="event-row">
            <span class="event-dot-lg" style="background-color:${getCategoryColor(ev.categoria)}"></span>
            <div class="event-info">
              <div class="event-title">${horaHtml}${escapeHtml(ev.titulo)}</div>
              <div class="event-meta">${escapeHtml(ev.categoria)}</div>
            </div>
            <div class="event-actions">
              <button type="button" class="icon-btn" data-edit="${escapeHtml(ev.id)}" aria-label="Editar evento">✏️</button>
              <button type="button" class="icon-btn" data-del="${escapeHtml(ev.id)}" aria-label="Eliminar evento">🗑️</button>
            </div>
          </div>
        `;
      })
      .join("");

    listEl.querySelectorAll("[data-edit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ev = state.eventos.find((e) => e.id === btn.dataset.edit);
        if (ev) openEventModal(ev);
      });
    });

    listEl.querySelectorAll("[data-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/eventos/${encodeURIComponent(btn.dataset.del)}`, { method: "DELETE" });
          invalidateTabs("calendario", "dashboard");
          await loadCalendario(true);
          showToast("Evento eliminado.");
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });
  }

  function openEventModal(evento = null) {
    const esEdicion = Boolean(evento);
    const fechaInicial = evento ? evento.fecha : state.selectedDate;
    const catInicial = evento ? evento.categoria : state.knownCategories[0];

    const form = document.createElement("form");
    form.className = "todo-form";
    form.innerHTML = `
      <label class="field-group">
        <span class="field-label">Título del evento</span>
        <input type="text" id="ev-titulo" class="field-input" value="${escapeHtml(evento ? evento.titulo : "")}" placeholder="Ej: Parcial BDNR" required maxlength="160">
      </label>
      <div class="form-row form-row-split">
        <label class="field-group">
          <span class="field-label">Fecha</span>
          <input type="date" id="ev-fecha" class="field-input" value="${escapeHtml(fechaInicial)}" required>
        </label>
        <label class="field-group">
          <span class="field-label">Hora (opcional)</span>
          <input type="text" id="ev-hora" class="field-input" value="${escapeHtml(evento ? evento.hora : "")}" placeholder="10:30" maxlength="20">
        </label>
      </div>
      <div class="form-row">
        <span class="field-label">Categoría</span>
        <div class="toolbar">
          <select id="ev-categoria" class="field-input" style="flex:1">
            ${state.knownCategories
              .map(
                (cat) =>
                  `<option value="${escapeHtml(cat)}" ${cat === catInicial ? "selected" : ""}>${escapeHtml(cat)}</option>`
              )
              .join("")}
          </select>
          <button type="button" class="btn btn-secondary" id="ev-add-cat">+ Categoría</button>
        </div>
      </div>
      <div class="form-actions">
        <button type="button" class="btn btn-secondary" id="ev-cancel">Cancelar</button>
        <button type="submit" class="btn btn-primary">${esEdicion ? "Guardar cambios" : "Guardar evento"}</button>
      </div>
    `;

    openModal(esEdicion ? "Editar evento" : "Nuevo evento", form);

    const selectCat = form.querySelector("#ev-categoria");
    form.querySelector("#ev-add-cat").addEventListener("click", () => {
      const nueva = window.prompt("Nombre de la nueva categoría:");
      if (!nueva) return;
      const limpia = nueva.trim();
      if (!limpia) return;
      if (!state.knownCategories.includes(limpia)) {
        state.knownCategories.push(limpia);
        state.activeCategories.add(limpia);
        const opt = document.createElement("option");
        opt.value = limpia;
        opt.textContent = limpia;
        selectCat.appendChild(opt);
      }
      selectCat.value = limpia;
    });

    form.querySelector("#ev-cancel").addEventListener("click", closeModal);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const titulo = form.querySelector("#ev-titulo").value.trim();
      const fecha = form.querySelector("#ev-fecha").value;
      const hora = form.querySelector("#ev-hora").value.trim();
      const categoria = selectCat.value;

      if (!titulo || !fecha) return;

      try {
        if (esEdicion) {
          await apiFetch(`/api/eventos/${encodeURIComponent(evento.id)}`, {
            method: "PUT",
            body: JSON.stringify({ fecha, titulo, hora, categoria })
          });
          showToast("Evento actualizado.");
        } else {
          await apiFetch("/api/eventos", {
            method: "POST",
            body: JSON.stringify({ fecha, titulo, hora, categoria })
          });
          showToast("Evento guardado.");
        }
        state.selectedDate = fecha;
        const [y, m] = fecha.split("-").map(Number);
        if (y && m) {
          state.calYear = y;
          state.calMonth = m;
        }
        closeModal();
        invalidateTabs("calendario", "dashboard");
        await loadCalendario(true);
      } catch (err) {
        showToast(err.message, true);
      }
    });
  }

  // --- TO-DO LIST ---
  async function loadTareas(force = false) {
    if (!force && isTabFresh("todo")) {
      renderTareas();
      return;
    }
    const data = await apiFetch("/api/tareas");
    state.tareas = data || { activas: [], archivadas: [] };
    state.loaded.todo = true;
    state.lastFetched.todo = Date.now();
    renderTareas();
  }

  function renderTareas() {
    const activas = state.tareas.activas || [];
    const archivadas = state.tareas.archivadas || [];

    const grupos = { Alta: [], Media: [], Baja: [] };
    for (const t of activas) {
      if (grupos[t.prioridad]) grupos[t.prioridad].push(t);
    }

    let totalVisibles = 0;
    for (const prio of ["Alta", "Media", "Baja"]) {
      const box = document.getElementById(`todo-box-${prio}`);
      const list = document.getElementById(`todo-list-${prio}`);
      const items = grupos[prio];
      totalVisibles += items.length;
      box.hidden = items.length === 0;
      list.innerHTML = items.map((t) => renderTareaRow(t, false)).join("");
    }

    document.getElementById("todo-empty").hidden = totalVisibles > 0;

    const archDetails = document.getElementById("todo-archived-details");
    const archList = document.getElementById("todo-list-Archivadas");
    document.getElementById("todo-archived-count").textContent = String(archivadas.length);
    archDetails.hidden = archivadas.length === 0;
    archList.innerHTML = archivadas.map((t) => renderTareaRow(t, true)).join("");

    document.querySelectorAll("#view-todo .todo-check").forEach((chk) => {
      chk.addEventListener("change", async () => {
        try {
          await apiFetch(`/api/tareas/${encodeURIComponent(chk.dataset.id)}`, {
            method: "PATCH",
            body: JSON.stringify({ tachada: chk.checked })
          });
          invalidateTabs("todo", "dashboard");
          await loadTareas(true);
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });

    document.querySelectorAll("#view-todo [data-archive]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/tareas/${encodeURIComponent(btn.dataset.archive)}`, {
            method: "PATCH",
            body: JSON.stringify({ archivada: true })
          });
          invalidateTabs("todo", "dashboard");
          await loadTareas(true);
          showToast("Tarea archivada.");
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });

    document.querySelectorAll("#view-todo [data-del-task]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/tareas/${encodeURIComponent(btn.dataset.delTask)}`, {
            method: "DELETE"
          });
          invalidateTabs("todo", "dashboard");
          await loadTareas(true);
          showToast("Tarea eliminada.");
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });
  }

  function renderTareaRow(t, archivada) {
    const doneClass = t.tachada || archivada ? "todo-text is-done" : "todo-text";
    const dateHtml = t.fecha_visual ? `<span class="todo-date">${escapeHtml(t.fecha_visual)}</span>` : "";
    const archiveBtn = !archivada && t.tachada
      ? `<button type="button" class="icon-btn" data-archive="${escapeHtml(t.id)}" title="Archivar tarea" aria-label="Archivar tarea">↓</button>`
      : "";

    return `
      <div class="todo-row">
        <input type="checkbox" class="todo-check" data-id="${escapeHtml(t.id)}" ${t.tachada ? "checked" : ""} ${archivada ? "disabled" : ""} aria-label="Marcar tarea">
        <span class="${doneClass}">${escapeHtml(t.texto)}</span>
        ${dateHtml}
        ${archiveBtn}
        <button type="button" class="icon-btn" data-del-task="${escapeHtml(t.id)}" title="Eliminar tarea" aria-label="Eliminar tarea">🗑️</button>
      </div>
    `;
  }

  // --- MODAL HELPERS ---
  function openModal(title, contentNode) {
    const backdrop = document.getElementById("modal-backdrop");
    document.getElementById("modal-title").textContent = title;
    const body = document.getElementById("modal-body");
    body.innerHTML = "";
    body.appendChild(contentNode);
    backdrop.hidden = false;
  }

  function closeModal() {
    document.getElementById("modal-backdrop").hidden = true;
    document.getElementById("modal-body").innerHTML = "";
  }

  function isUserEditing() {
    const modalOpen = !document.getElementById("modal-backdrop").hidden;
    const active = document.activeElement;
    const typing = active && ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName);
    return modalOpen || typing;
  }

  // --- INIT & EVENT WIRING ---
  function bindEvents() {
    const pinForm = document.getElementById("pin-form");
    if (pinForm) {
      pinForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const pinInput = document.getElementById("pin-input");
        const submitBtn = document.getElementById("pin-submit");
        const pin = (pinInput ? pinInput.value : "").trim();
        if (!pin) return;

        if (submitBtn) submitBtn.disabled = true;
        try {
          const res = await apiFetch("/api/auth/login", {
            method: "POST",
            body: JSON.stringify({ pin }),
            skipAuth: true
          });
          setAuthToken(res.token || "");
          if (pinInput) pinInput.value = "";
          unlockApp(res.pin_required);
          switchTab(state.activeTab, true);
        } catch (err) {
          showPinScreen(err.message || "PIN incorrecto.");
        } finally {
          if (submitBtn) submitBtn.disabled = false;
        }
      });
    }

    const lockBtn = document.getElementById("btn-lock");
    if (lockBtn) {
      lockBtn.addEventListener("click", () => lockApp());
    }

    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    document.getElementById("btn-refresh").addEventListener("click", () => refreshAll(true, false));

    document.getElementById("btn-view-day").addEventListener("click", () => {
      state.horarioMode = "day";
      renderHorario();
    });
    document.getElementById("btn-view-week").addEventListener("click", () => {
      state.horarioMode = "week";
      renderHorario();
    });
    const toggleEditBtn = document.getElementById("btn-toggle-horario-edit");
    if (toggleEditBtn) {
      toggleEditBtn.addEventListener("click", () => {
        state.horarioEditMode = !state.horarioEditMode;
        renderHorario();
      });
    }
    document.getElementById("btn-edit-franjas").addEventListener("click", openFranjasModal);
    document.getElementById("btn-export-plantilla").addEventListener("click", exportarPlantilla);

    const fileInput = document.getElementById("input-import-plantilla");
    document.getElementById("btn-import-plantilla").addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", () => {
      handleImportFile(fileInput.files[0]);
      fileInput.value = "";
    });

    document.getElementById("cal-prev").addEventListener("click", () => {
      state.calMonth -= 1;
      if (state.calMonth < 1) {
        state.calMonth = 12;
        state.calYear -= 1;
      }
      renderCalendario();
    });
    document.getElementById("cal-next").addEventListener("click", () => {
      state.calMonth += 1;
      if (state.calMonth > 12) {
        state.calMonth = 1;
        state.calYear += 1;
      }
      renderCalendario();
    });
    document.getElementById("cal-today").addEventListener("click", () => {
      const today = new Date();
      state.calYear = today.getFullYear();
      state.calMonth = today.getMonth() + 1;
      state.selectedDate = formatDateIso(today);
      renderCalendario();
    });
    document.getElementById("btn-new-event").addEventListener("click", () => openEventModal(null));

    const todoForm = document.getElementById("todo-form");
    const toggleTodoBtn = document.getElementById("btn-toggle-todo-form");
    const toggleTodoForm = (open) => {
      todoForm.hidden = !open;
      toggleTodoBtn.textContent = open ? "− Cancelar" : "+ Nueva tarea";
    };
    toggleTodoBtn.addEventListener("click", () => toggleTodoForm(todoForm.hidden));
    document.getElementById("btn-cancel-todo").addEventListener("click", () => toggleTodoForm(false));

    todoForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const texto = document.getElementById("todo-input-texto").value.trim();
      const fecha_limite = document.getElementById("todo-input-fecha").value;
      const prioridad = document.getElementById("todo-input-prioridad").value;
      if (!texto) return;

      try {
        await apiFetch("/api/tareas", {
          method: "POST",
          body: JSON.stringify({ texto, prioridad, fecha_limite })
        });
        todoForm.reset();
        document.getElementById("todo-input-prioridad").value = "Media";
        toggleTodoForm(false);
        invalidateTabs("todo", "dashboard");
        await loadTareas(true);
        showToast("Tarea guardada.");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("modal-close").addEventListener("click", closeModal);
    document.getElementById("modal-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "modal-backdrop") closeModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !document.getElementById("modal-backdrop").hidden) {
        closeModal();
      }
    });

    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && !isUserEditing() && !isAppLocked() && !isTabFresh(state.activeTab)) {
        refreshAll(false, true);
      }
    });
    window.addEventListener("online", () => {
      if (!isAppLocked() && !isTabFresh(state.activeTab)) {
        refreshAll(false, true);
      }
    });
    window.addEventListener("offline", () => setSyncState("offline", "Sin conexión"));
  }

  async function bootstrapAuth() {
    try {
      const status = await apiFetch("/api/auth/status");
      if (!status.pin_required || status.authenticated) {
        unlockApp(status.pin_required);
        switchTab(state.activeTab, true);
      } else {
        setAuthToken("");
        showPinScreen();
      }
    } catch {
      if (!navigator.onLine && getAuthToken()) {
        unlockApp(true);
        switchTab(state.activeTab, true);
      } else {
        showPinScreen("No se pudo conectar con el servidor.");
      }
    }
  }

  function registerServiceWorker() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    registerServiceWorker();
    bootstrapAuth();
  });
})();
