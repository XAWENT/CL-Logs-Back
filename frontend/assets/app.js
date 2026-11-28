(() => {
  const $ = (id) => document.getElementById(id);
  const API = "/api/v1";
  let token = sessionStorage.getItem("cl_logs_session") || "";
  let mode = "login";
  let pendingContact = "";
  let pendingType = "email";

  function feedback(message, error = false) {
    const el = $("authFeedback");
    el.textContent = message || "";
    el.classList.toggle("error", error);
  }
  async function api(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (token) headers.Authorization = `Bearer ${token}`;
    const response = await fetch(API + path, { ...options, headers, cache: "no-store" });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(body.error || `Ошибка ${response.status}`);
      error.status = response.status;
      throw error;
    }
    return body;
  }
  function authMode(next) {
    mode = next;
    $("loginTab").classList.toggle("active", next === "login");
    $("registerTab").classList.toggle("active", next === "register");
    $("passwordGroup").classList.remove("hidden");
    $("passwordInput").autocomplete = next === "register" ? "new-password" : "current-password";
    $("codeGroup").classList.add("hidden");
    $("resendCode").classList.add("hidden");
    $("passwordInput").required = true;
    $("authSubmit").innerHTML = next === "login" ? 'Войти <span>→</span>' : 'Создать аккаунт <span>→</span>';
    $("authStep").textContent = next === "login" ? "01 / ВХОД" : "01 / РЕГИСТРАЦИЯ";
    feedback("");
  }
  function showVerify() {
    mode = "verify";
    $("passwordInput").value = "";
    $("passwordGroup").classList.add("hidden");
    $("codeGroup").classList.remove("hidden");
    $("passwordInput").required = false;
    $("resendCode").classList.remove("hidden");
    $("authSubmit").textContent = "Подтвердить код";
    $("authStep").textContent = "02 / ПОДТВЕРЖДЕНИЕ";
    feedback("Введите 6-значный код из письма или SMS.");
  }
  async function startDashboard() {
    $("authView").classList.add("hidden");
    $("dashboardView").classList.remove("hidden");
    try {
      const me = await api("/me");
      $("accountLabel").textContent = `Аккаунт: ${me.account.contact}`;
      await Promise.all([loadDevices(), loadLogs()]);
    } catch (error) {
      token = ""; sessionStorage.removeItem("cl_logs_session");
      $("dashboardView").classList.add("hidden"); $("authView").classList.remove("hidden");
      feedback("Сессия истекла. Войдите снова.", true);
    }
  }
  function saveSession(data) {
    $("passwordInput").value = "";
    $("codeInput").value = "";
    token = data.access_token;
    sessionStorage.setItem("cl_logs_session", token);
    startDashboard();
  }
  $("loginTab").addEventListener("click", () => authMode("login"));
  $("registerTab").addEventListener("click", () => authMode("register"));
  $("contactType").addEventListener("change", () => {
    $("contactInput").placeholder = $("contactType").value === "phone" ? "+371 2XXXXXXX" : "name@example.com";
  });
  $("authForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const contact_type = $("contactType").value;
    const contact = $("contactInput").value.trim();
    try {
      if (mode === "verify") {
        const result = await api("/auth/verify", { method: "POST", body: JSON.stringify({ contact_type: pendingType, contact: pendingContact, code: $("codeInput").value.trim() }) });
        saveSession(result); return;
      }
      if (mode === "register") {
        await api("/auth/register", { method: "POST", body: JSON.stringify({ contact_type, contact, password: $("passwordInput").value }) });
        pendingContact = contact; pendingType = contact_type; showVerify(); return;
      }
      const result = await api("/auth/login", { method: "POST", body: JSON.stringify({ contact_type, contact, password: $("passwordInput").value }) });
      saveSession(result);
    } catch (error) {
      if (mode === "register" && error.status === 503) {
        pendingContact = contact; pendingType = contact_type; showVerify();
      }
      feedback(error.message, true);
    }
  });
  $("resendCode").addEventListener("click", async () => {
    try { await api("/auth/resend", { method: "POST", body: JSON.stringify({ contact_type: pendingType, contact: pendingContact }) }); feedback("Код отправлен повторно."); }
    catch (error) { feedback(error.message, true); }
  });
  async function loadDevices() {
    const box = $("devicesList"); box.replaceChildren();
    try {
      const data = await api("/devices");
      if (!data.devices.length) { box.textContent = "Устройства ещё не подключены."; box.className = "device-list muted"; return; }
      box.className = "device-list";
      data.devices.forEach((device) => {
        const row = document.createElement("div"); row.className = "device-row";
        const info = document.createElement("div");
        const title = document.createElement("strong"); title.textContent = device.label;
        const meta = document.createElement("small");
        meta.textContent = device.revoked_at ? "Отозван" : `Добавлен: ${new Date(device.created_at * 1000).toLocaleString()} · истекает: ${new Date(device.expires_at * 1000).toLocaleDateString()}`;
        info.append(title, meta);
        row.append(info);
        if (!device.revoked_at) {
          const revoke = document.createElement("button"); revoke.className = "btn outline"; revoke.textContent = "Отозвать";
          revoke.addEventListener("click", async () => { if (!confirm(`Отозвать ключ устройства «${device.label}»?`)) return; try { await api(`/devices/${device.id}`, { method: "DELETE" }); await loadDevices(); } catch (e) { alert(e.message); } });
          row.append(revoke);
        }
        box.append(row);
      });
    } catch (error) { box.textContent = error.message; }
  }
  $("createDeviceBtn").addEventListener("click", async () => {
    const button = $("createDeviceBtn"); button.disabled = true;
    try {
      const data = await api("/devices", { method: "POST", body: JSON.stringify({ label: $("deviceLabel").value.trim() || "Рабочий компьютер" }) });
      $("newDeviceKey").textContent = data.device_key;
      $("newKeyBox").classList.remove("hidden");
      await loadDevices();
    } catch (error) { alert(error.message); }
    finally { button.disabled = false; }
  });
  $("copyKeyBtn").addEventListener("click", async () => { try { await navigator.clipboard.writeText($("newDeviceKey").textContent); $("copyKeyBtn").textContent = "Скопировано"; } catch { alert("Браузер заблокировал копирование. Выделите ключ вручную."); } });
  $("hideKeyBtn").addEventListener("click", () => { $("newDeviceKey").textContent = "Ключ скрыт"; $("newKeyBox").classList.add("hidden"); });
  $("refreshDevicesBtn").addEventListener("click", loadDevices);
  async function loadLogs() {
    const box = $("logsList"); box.replaceChildren();
    try {
      const data = await api("/logs?limit=100");
      if (!data.logs.length) { box.textContent = "Пока нет входящих событий."; box.className = "logs-list muted"; return; }
      box.className = "logs-list";
      data.logs.forEach((log) => {
        const row = document.createElement("article"); row.className = "log-row " + log.level.toLowerCase();
        const meta = document.createElement("div"); meta.className = "log-meta";
        const level = document.createElement("strong"); level.textContent = log.level;
        const time = document.createElement("span"); time.textContent = log.event_time || new Date(log.created_at * 1000).toLocaleString();
        meta.append(level, time);
        const message = document.createElement("p"); message.textContent = log.message;
        row.append(meta, message);
        if (log.source) { const source = document.createElement("div"); source.className = "log-meta log-source";  source.textContent = "Источник: " + log.source; row.append(source); }
        box.append(row);
      });
    } catch (error) { box.textContent = error.message; }
  }
  $("refreshLogsBtn").addEventListener("click", loadLogs);
  $("logoutBtn").addEventListener("click", async () => { try { await api("/auth/logout", { method: "POST" }); } catch {} token = ""; sessionStorage.removeItem("cl_logs_session"); $("dashboardView").classList.add("hidden"); $("authView").classList.remove("hidden"); authMode("login"); });
  document.querySelectorAll(".dash-tab").forEach((tab) => tab.addEventListener("click", () => {
    document.querySelectorAll(".dash-tab").forEach((item) => item.classList.toggle("active", item === tab));
    document.querySelectorAll(".dash-view").forEach((view) => view.classList.toggle("hidden", view.id !== tab.dataset.view));
    if (tab.dataset.view === "logsView") loadLogs();
    if (tab.dataset.view === "devicesView") loadDevices();
  }));
  $("year").textContent = new Date().getFullYear();
  const badge = document.querySelector(".security-pill");
  if (!window.isSecureContext) {
    badge.textContent = "Небезопасное соединение";
    badge.classList.add("insecure");
  }
  if (token) startDashboard(); else authMode("login");
})();
