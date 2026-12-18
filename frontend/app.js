const API_URL = "http://127.0.0.1:8000";
let ultimoCorte = null;
let usuariosAdminCache = [];

function getToken() {
  return localStorage.getItem("token");
}

function authHeaders() {
  return {
    "Content-Type": "application/json",
    "Authorization": `Bearer ${getToken()}`,
  };
}

function money(n) {
  return Number(n || 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });
}

function manejarExpiracion(res) {
  if (res.status === 401) {
    localStorage.clear();
    alert("Tu sesión expiró. Por favor inicia sesión de nuevo.");
    mostrarVista();
    return true;
  }
  return false;
}

function actualizarDatalistUsuarios(usuarios) {
  usuariosAdminCache = usuarios || [];
  const datalist = document.getElementById("lista-usuarios-admin");
  if (!datalist) return;

  datalist.innerHTML = usuariosAdminCache
    .map((u) => {
      const socio = u.numero_socio ? ` · ${u.numero_socio}` : "";
      return `<option value="${u.nombre_completo} (ID: ${u.id_usuario})" label="${u.correo}${socio}"></option>`;
    })
    .join("");
}

function resolverIdUsuarioDesdeInput(valorInput) {
  const texto = String(valorInput || "").trim();
  if (!texto) return null;

  if (/^\d+$/.test(texto)) {
    return Number(texto);
  }

  const matchId = texto.match(/\(ID:\s*(\d+)\)/i);
  if (matchId) {
    return Number(matchId[1]);
  }

  const coincidencias = usuariosAdminCache.filter((u) =>
    u.nombre_completo.toLowerCase().includes(texto.toLowerCase())
  );
  return coincidencias.length === 1 ? Number(coincidencias[0].id_usuario) : null;
}

document.querySelectorAll(".pill-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const panelId = btn.dataset.panel;
    document.querySelectorAll(".pill-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".movimiento-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(panelId).classList.add("active");

    if (panelId === "panel-usuario" && localStorage.getItem("rol") === "ADMIN") {
      cargarPanelAdmin();
    }
  });
});

function mostrarVista() {
  const token = getToken();
  const rol = localStorage.getItem("rol");
  const nombre = localStorage.getItem("nombre");

  document.getElementById("login-view").classList.toggle("hidden", Boolean(token));
  document.getElementById("member-view").classList.toggle("hidden", !token || rol !== "MIEMBRO");
  document.getElementById("admin-view").classList.toggle("hidden", !token || rol !== "ADMIN");
  document.getElementById("user-info").classList.toggle("hidden", !token);

  if (token) {
    document.getElementById("user-label").textContent = `${nombre} (${rol})`;
    if (rol === "MIEMBRO") cargarEstadoCuenta();
    if (rol === "ADMIN") {
      document.getElementById("usuario-correo").value = "";
      document.getElementById("usuario-password").value = "";
      cargarPanelAdmin();
    }
  }
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  document.getElementById("login-error").textContent = "";

  const res = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      correo: document.getElementById("login-correo").value.trim(),
      password: document.getElementById("login-password").value,
    }),
  });

  const data = await res.json();
  if (!res.ok) {
    document.getElementById("login-error").textContent = data.detail || "Error al iniciar sesión";
    return;
  }

  localStorage.setItem("token", data.access_token);
  localStorage.setItem("rol", data.rol);
  localStorage.setItem("nombre", data.nombre_completo);
  mostrarVista();
});

document.getElementById("btn-logout").addEventListener("click", () => {
  localStorage.clear();
  mostrarVista();
});

async function cargarEstadoCuenta() {
  const res = await fetch(`${API_URL}/mi-estado-cuenta`, { headers: authHeaders() });
  if (manejarExpiracion(res)) return;
  const data = await res.json();
  document.getElementById("socio-titulo").textContent = `Estado de Cuenta — ${data.socio.nombre_completo}`;
  document.getElementById("socio-saldo").textContent = money(data.saldo_pendiente_total);

  document.getElementById("member-cargos-body").innerHTML = data.cargos.map((c) => `
    <tr>
      <td>${c.concepto}</td>
      <td>${money(c.monto_total)}</td>
      <td>${money(c.monto_pagado)}</td>
      <td>${money(c.saldo_pendiente)}</td>
      <td><span class="badge ${c.estatus}">${c.estatus}</span></td>
    </tr>
  `).join("");

  document.getElementById("member-abonos-body").innerHTML = data.abonos.map((a) => `
    <tr>
      <td>${a.fecha_pago}</td>
      <td>${a.concepto}</td>
      <td>${a.metodo_pago}</td>
      <td>${a.referencia || "-"}</td>
      <td>${money(a.monto_abonado)}</td>
    </tr>
  `).join("");
}

async function cargarPanelAdmin() {
  const res = await fetch(`${API_URL}/admin/resumen`, { headers: authHeaders() });
  if (manejarExpiracion(res)) return;
  const data = await res.json();

  document.getElementById("kpi-recaudado").textContent = money(data.balance.total_recaudado);
  document.getElementById("kpi-gastado").textContent = money(data.balance.total_gastado);
  document.getElementById("kpi-neto").textContent = money(data.balance.saldo_neto_disponible);

  actualizarDatalistUsuarios(data.usuarios);

  document.getElementById("admin-usuarios-body").innerHTML = data.usuarios.map((u) => `
    <tr>
      <td>${u.id_usuario}</td>
      <td>${u.numero_socio || "-"}</td>
      <td>${u.nombre_completo}</td>
      <td>${u.correo}</td>
      <td>${u.rol}</td>
      <td>${money(u.cuota_mensual_base)}</td>
    </tr>
  `).join("");

  document.getElementById("admin-cargos-body").innerHTML = data.cargos.map((c) => `
    <tr>
      <td>${c.id_cargo}</td>
      <td>${c.nombre_completo}</td>
      <td>${c.tipo_cargo}</td>
      <td>${c.concepto}</td>
      <td>${money(c.monto_total)}</td>
      <td>${money(c.monto_pagado)}</td>
      <td>${money(c.saldo_pendiente)}</td>
      <td><span class="badge ${c.estatus}">${c.estatus}</span></td>
    </tr>
  `).join("");
}

document.getElementById("pago-usuario").addEventListener("input", async (e) => {
  const idUsuario = resolverIdUsuarioDesdeInput(e.target.value);
  const ayuda = document.getElementById("pago-cargos-ayuda");
  if (!idUsuario) {
    ayuda.textContent = "";
    return;
  }

  const res = await fetch(`${API_URL}/admin/cargos/${idUsuario}`, { headers: authHeaders() });
  if (manejarExpiracion(res)) return;
  if (!res.ok) {
    ayuda.textContent = "No se pudieron consultar los cargos del usuario.";
    return;
  }
  const data = await res.json();
  const pendientes = data.cargos.filter((c) => Number(c.saldo_pendiente) > 0);
  if (pendientes.length === 0) {
    ayuda.textContent = "Este usuario no tiene cargos con saldo pendiente.";
    return;
  }
  document.getElementById("pago-cargo").value = pendientes[0].id_cargo;
  ayuda.textContent = pendientes
    .map((c) => `Cargo #${c.id_cargo} (${c.concepto}): saldo ${money(c.saldo_pendiente)}`)
    .join(" | ");
});

document.getElementById("usuario-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const numeroSocioVal = document.getElementById("usuario-numero-socio").value.trim();
  const conceptoVal = document.getElementById("usuario-concepto-cargo").value.trim();
  const refVal = document.getElementById("usuario-referencia").value.trim();

  const res = await fetch(`${API_URL}/admin/miembros`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      numero_socio: numeroSocioVal || null,
      nombre_completo: document.getElementById("usuario-nombre").value.trim(),
      correo: document.getElementById("usuario-correo").value.trim(),
      password: document.getElementById("usuario-password").value,
      rol: document.getElementById("usuario-rol").value,
      cuota_mensual_base: Number(document.getElementById("usuario-cuota").value),
      tipo_cargo: document.getElementById("usuario-tipo-cargo").value,
      concepto_cargo: conceptoVal || null,
      periodo_mes: Number(document.getElementById("usuario-mes-cargo").value) || null,
      periodo_anio: Number(document.getElementById("usuario-anio-cargo").value) || null,
      monto_cargo_inicial: Number(document.getElementById("usuario-monto-cargo").value),
      abono_inicial: Number(document.getElementById("usuario-abono-inicial").value),
      metodo_pago: document.getElementById("usuario-metodo-pago").value,
      referencia: refVal || null,
    }),
  });

  if (manejarExpiracion(res)) return;
  const data = await res.json();
  if (!res.ok) return alert(data.detail || "Error al registrar usuario");
  alert(`Usuario creado con ID: ${data.id_usuario}${data.id_cargo ? ` y Cargo ID: ${data.id_cargo}` : ""}`);
  e.target.reset();
  cargarPanelAdmin();
});

document.getElementById("cuota-mensual-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const venc = document.getElementById("cuota-vencimiento").value;
  const res = await fetch(`${API_URL}/admin/cargos/mensuales`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      periodo_mes: Number(document.getElementById("cuota-mes").value),
      periodo_anio: Number(document.getElementById("cuota-anio").value),
      fecha_vencimiento: venc || null,
    }),
  });
  if (manejarExpiracion(res)) return;
  const data = await res.json();
  if (!res.ok) return alert(data.detail || "Error al generar cuotas");
  alert(`Cuotas generadas: ${data.cargos_generados}`);
  cargarPanelAdmin();
});

document.getElementById("cargo-extra-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const textoExtraUsuario = document.getElementById("extra-usuario").value.trim();
  const uidVal = textoExtraUsuario ? resolverIdUsuarioDesdeInput(textoExtraUsuario) : null;
  if (textoExtraUsuario && !uidVal) {
    return alert("Selecciona o escribe un miembro válido.");
  }

  const res = await fetch(`${API_URL}/admin/cargos/extraordinarios`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      concepto: document.getElementById("extra-concepto").value.trim(),
      monto_total: Number(document.getElementById("extra-monto").value),
      id_usuario: uidVal,
      para_todos: document.getElementById("extra-todos").checked,
    }),
  });
  if (manejarExpiracion(res)) return;
  const data = await res.json();
  if (!res.ok) return alert(data.detail || "Error al crear cargo extraordinario");
  alert(`Cargos creados: ${data.cargos_creados}`);
  e.target.reset();
  cargarPanelAdmin();
});

document.getElementById("pago-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const idUsuarioPago = resolverIdUsuarioDesdeInput(document.getElementById("pago-usuario").value);
  if (!idUsuarioPago) {
    return alert("Selecciona o escribe un usuario válido.");
  }

  const monto = Number(document.getElementById("pago-monto").value);
  const res = await fetch(`${API_URL}/admin/pagos`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      id_usuario: idUsuarioPago,
      monto_total_recibido: monto,
      metodo_pago: document.getElementById("pago-metodo").value,
      referencia: document.getElementById("pago-ref").value || null,
      abonos: [{
        id_cargo: Number(document.getElementById("pago-cargo").value),
        monto_abonado: monto,
      }],
    }),
  });
  if (manejarExpiracion(res)) return;
  const data = await res.json();
  if (!res.ok) return alert(data.detail || "Error al registrar pago");
  document.getElementById("pago-cargos-ayuda").textContent = "";
  e.target.reset();
  cargarPanelAdmin();
});

document.getElementById("egreso-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch(`${API_URL}/admin/egresos`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      concepto: document.getElementById("egreso-concepto").value,
      categoria: document.getElementById("egreso-categoria").value,
      monto: Number(document.getElementById("egreso-monto").value),
      comprobante_ref: document.getElementById("egreso-ref").value || null,
    }),
  });
  if (manejarExpiracion(res)) return;
  const data = await res.json();
  if (!res.ok) return alert(data.detail || "Error al registrar egreso");
  e.target.reset();
  cargarPanelAdmin();
});

document.getElementById("btn-corte").addEventListener("click", async () => {
  const fi = document.getElementById("corte-inicio").value;
  const ff = document.getElementById("corte-fin").value;
  const res = await fetch(`${API_URL}/admin/corte-caja?fecha_inicio=${fi}&fecha_fin=${ff}`, {
    headers: authHeaders(),
  });
  if (manejarExpiracion(res)) return;
  const data = await res.json();
  ultimoCorte = data;

  document.getElementById("corte-resultado").innerHTML = `
    <p><strong>Rango:</strong> ${data.rango.fecha_inicio} al ${data.rango.fecha_fin}</p>
    <p><strong>Saldo inicial acumulado:</strong> ${money(data.saldo_inicial_acumulado)}</p>
    <p><strong>Total ingresos del periodo:</strong> ${money(data.total_ingresos_periodo)}</p>
    <p><strong>Total egresos del periodo:</strong> ${money(data.total_egresos_periodo)}</p>
    <p><strong>Balance neto del periodo:</strong> ${money(data.balance_neto_periodo)}</p>
    <p><strong>Saldo final en caja:</strong> ${money(data.saldo_final_caja)}</p>
  `;
});

document.getElementById("btn-csv").addEventListener("click", () => {
  if (!ultimoCorte) return alert("Primero genera un corte de caja.");
  const lineas = [
    "Concepto,Valor",
    `Fecha Inicio,${ultimoCorte.rango.fecha_inicio}`,
    `Fecha Fin,${ultimoCorte.rango.fecha_fin}`,
    `Saldo Inicial Acumulado,${ultimoCorte.saldo_inicial_acumulado}`,
    `Total Ingresos Periodo,${ultimoCorte.total_ingresos_periodo}`,
    `Total Egresos Periodo,${ultimoCorte.total_egresos_periodo}`,
    `Balance Neto Periodo,${ultimoCorte.balance_neto_periodo}`,
    `Saldo Final Caja,${ultimoCorte.saldo_final_caja}`,
  ];
  const blob = new Blob([lineas.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `corte_caja_${ultimoCorte.rango.fecha_inicio}_${ultimoCorte.rango.fecha_fin}.csv`;
  a.click();
  URL.revokeObjectURL(url);
});

document.getElementById("btn-pdf").addEventListener("click", () => {
  window.print();
});

mostrarVista();