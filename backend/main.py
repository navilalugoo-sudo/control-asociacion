from datetime import date
from decimal import Decimal
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from auth import create_access_token, get_current_user, hash_password, require_admin, verify_password
from cargos_service import registrar_pago_transaccional
from corte_service import generar_corte_caja, obtener_balance_global
from db import get_connection

app = FastAPI(title="Control Financiero de Asociación")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    correo: str
    password: str


class UsuarioCreateRequest(BaseModel):
    numero_socio: str | None = None
    nombre_completo: str
    correo: str
    password: str
    rol: str = "MIEMBRO"
    cuota_mensual_base: float = 0.00
    concepto_cargo: str | None = None
    tipo_cargo: str = "CUOTA_MENSUAL"
    periodo_mes: int | None = None
    periodo_anio: int | None = None
    monto_cargo_inicial: float = 0.00
    abono_inicial: float = 0.00
    metodo_pago: str = "EFECTIVO"
    referencia: str | None = None


class CargoMensualRequest(BaseModel):
    periodo_mes: int
    periodo_anio: int
    fecha_vencimiento: str | None = None


class CargoExtraordinarioRequest(BaseModel):
    id_usuario: int | None = None
    para_todos: bool = False
    concepto: str
    monto_total: float
    fecha_vencimiento: str | None = None


class AbonoItem(BaseModel):
    id_cargo: int
    monto_abonado: float


class PagoRequest(BaseModel):
    id_usuario: int
    monto_total_recibido: float
    metodo_pago: str
    referencia: str | None = None
    abonos: list[AbonoItem]


class EgresoRequest(BaseModel):
    concepto: str
    categoria: str
    monto: float
    comprobante_ref: str | None = None


@app.post("/auth/login")
def login(data: LoginRequest):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id_usuario, nombre_completo, correo, password_hash, rol, activo FROM usuarios WHERE correo = %s",
            (data.correo.strip(),),
        )
        user = cursor.fetchone()
        if not user or not user["activo"]:
            raise HTTPException(status_code=401, detail="Credenciales inválidas")

        if not verify_password(data.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Credenciales inválidas")

        token = create_access_token(user["id_usuario"], user["rol"])
        return {
            "access_token": token,
            "rol": user["rol"],
            "id_usuario": user["id_usuario"],
            "nombre_completo": user["nombre_completo"],
        }
    finally:
        cursor.close()
        conn.close()


@app.get("/mi-estado-cuenta")
def mi_estado_cuenta(id_usuario: int | None = Query(default=None), user: dict = Depends(get_current_user)):
    objetivo_id = user["id_usuario"] if user["rol"] == "MIEMBRO" else (id_usuario or user["id_usuario"])

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id_usuario, numero_socio, nombre_completo, cuota_mensual_base FROM usuarios WHERE id_usuario = %s",
            (objetivo_id,),
        )
        socio = cursor.fetchone()
        if not socio:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")

        cursor.execute(
            """
            SELECT id_cargo, tipo_cargo, concepto, periodo_mes, periodo_anio,
                   monto_total, monto_pagado, saldo_pendiente, estatus, fecha_emision, fecha_vencimiento
            FROM cargos
            WHERE id_usuario = %s
            ORDER BY fecha_emision DESC, id_cargo DESC
            """,
            (objetivo_id,),
        )
        cargos = cursor.fetchall()

        cursor.execute(
            """
            SELECT p.id_pago, p.fecha_pago, p.metodo_pago, p.referencia,
                   dp.id_cargo, c.concepto, dp.monto_abonado
            FROM pagos p
            JOIN detalle_pagos dp ON p.id_pago = dp.id_pago
            JOIN cargos c ON dp.id_cargo = c.id_cargo
            WHERE p.id_usuario = %s
            ORDER BY p.fecha_pago DESC
            """,
            (objetivo_id,),
        )
        abonos = cursor.fetchall()

        saldo_total = sum(Decimal(str(c["saldo_pendiente"])) for c in cargos)
        return {
            "socio": socio,
            "saldo_pendiente_total": float(saldo_total),
            "cargos": cargos,
            "abonos": abonos,
        }
    finally:
        cursor.close()
        conn.close()


@app.get("/admin/resumen")
def resumen_admin(admin: dict = Depends(require_admin)):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        balance = obtener_balance_global(cursor)
        cursor.execute(
            "SELECT id_usuario, numero_socio, nombre_completo, correo, rol, cuota_mensual_base, activo FROM usuarios ORDER BY id_usuario DESC"
        )
        usuarios = cursor.fetchall()
        cursor.execute(
            """
            SELECT c.id_cargo, c.id_usuario, u.nombre_completo, c.tipo_cargo, c.concepto,
                   c.monto_total, c.monto_pagado, c.saldo_pendiente, c.estatus
            FROM cargos c
            JOIN usuarios u ON c.id_usuario = u.id_usuario
            ORDER BY c.id_cargo DESC
            """
        )
        cargos = cursor.fetchall()
        return {"balance": balance, "usuarios": usuarios, "cargos": cargos}
    finally:
        cursor.close()
        conn.close()


@app.get("/admin/cargos/{id_usuario}")
def cargos_por_usuario(id_usuario: int, admin: dict = Depends(require_admin)):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id_cargo, tipo_cargo, concepto, monto_total, monto_pagado, saldo_pendiente, estatus
            FROM cargos
            WHERE id_usuario = %s
            ORDER BY id_cargo DESC
            """,
            (id_usuario,),
        )
        return {"cargos": cursor.fetchall()}
    finally:
        cursor.close()
        conn.close()


@app.post("/admin/miembros")
def crear_usuario(payload: UsuarioCreateRequest, admin: dict = Depends(require_admin)):
    if payload.rol not in ("ADMIN", "MIEMBRO"):
        raise HTTPException(status_code=400, detail="Rol inválido (use ADMIN o MIEMBRO)")
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="La contraseña debe tener al menos 6 caracteres")
    if payload.cuota_mensual_base < 0 or payload.monto_cargo_inicial < 0 or payload.abono_inicial < 0:
        raise HTTPException(status_code=400, detail="Los montos no pueden ser negativos")
    if payload.abono_inicial > payload.monto_cargo_inicial:
        raise HTTPException(status_code=400, detail="El abono inicial no puede ser mayor al monto del cargo")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()

        cursor.execute("SELECT id_usuario FROM usuarios WHERE correo = %s", (payload.correo.strip(),))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="Ya existe un usuario con ese correo")

        numero_socio_limpio = payload.numero_socio.strip() if payload.numero_socio else None
        if numero_socio_limpio:
            cursor.execute("SELECT id_usuario FROM usuarios WHERE numero_socio = %s", (numero_socio_limpio,))
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail="Ya existe un usuario con ese número de socio")

        clave_hash = hash_password(payload.password)

        cursor.execute(
            """
            INSERT INTO usuarios (numero_socio, nombre_completo, correo, password_hash, rol, cuota_mensual_base, activo)
            VALUES (%s, %s, %s, %s, %s, %s, TRUE)
            """,
            (
                numero_socio_limpio,
                payload.nombre_completo.strip(),
                payload.correo.strip(),
                clave_hash,
                payload.rol,
                Decimal(str(payload.cuota_mensual_base)),
            ),
        )
        nuevo_id = cursor.lastrowid
        id_cargo_creado = None

        monto_cargo = Decimal(str(payload.monto_cargo_inicial))
        abono = Decimal(str(payload.abono_inicial))

        if monto_cargo > Decimal("0.00"):
            if not payload.concepto_cargo or not payload.concepto_cargo.strip():
                raise HTTPException(status_code=400, detail="Indica el concepto del cargo inicial")

            saldo_pendiente = monto_cargo - abono
            if saldo_pendiente == Decimal("0.00"):
                estatus = "LIQUIDADO"
            elif abono > Decimal("0.00"):
                estatus = "PARCIAL"
            else:
                estatus = "PENDIENTE"

            hoy = date.today().isoformat()
            cursor.execute(
                """
                INSERT INTO cargos (id_usuario, tipo_cargo, concepto, periodo_mes, periodo_anio,
                                    monto_total, monto_pagado, saldo_pendiente, estatus, fecha_emision)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    nuevo_id,
                    payload.tipo_cargo,
                    payload.concepto_cargo.strip(),
                    payload.periodo_mes if payload.tipo_cargo == "CUOTA_MENSUAL" else None,
                    payload.periodo_anio if payload.tipo_cargo == "CUOTA_MENSUAL" else None,
                    monto_cargo,
                    abono,
                    saldo_pendiente,
                    estatus,
                    hoy,
                ),
            )
            id_cargo_creado = cursor.lastrowid

            if abono > Decimal("0.00"):
                cursor.execute(
                    """
                    INSERT INTO pagos (id_usuario, registrado_por, fecha_pago, monto_total_recibido, metodo_pago, referencia)
                    VALUES (%s, %s, NOW(), %s, %s, %s)
                    """,
                    (nuevo_id, admin["id_usuario"], abono, payload.metodo_pago, payload.referencia),
                )
                id_pago = cursor.lastrowid
                cursor.execute(
                    "INSERT INTO detalle_pagos (id_pago, id_cargo, monto_abonado) VALUES (%s, %s, %s)",
                    (id_pago, id_cargo_creado, abono),
                )

        conn.commit()
        return {"id_usuario": nuevo_id, "id_cargo": id_cargo_creado, "estatus": "CREADO"}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"No se pudo crear el usuario: {exc}")
    finally:
        cursor.close()
        conn.close()


@app.post("/admin/cargos/mensuales")
def generar_cuotas_mensuales(payload: CargoMensualRequest, admin: dict = Depends(require_admin)):
    if not (1 <= payload.periodo_mes <= 12):
        raise HTTPException(status_code=400, detail="Mes inválido (1-12)")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute(
            """
            SELECT id_usuario, cuota_mensual_base
            FROM usuarios
            WHERE rol = 'MIEMBRO' AND activo = TRUE AND cuota_mensual_base > 0
            """
        )
        socios = cursor.fetchall()
        concepto = f"Cuota Ordinaria {payload.periodo_mes:02d}/{payload.periodo_anio}"
        hoy = date.today().isoformat()
        creados = 0

        for s in socios:
            cursor.execute(
                """
                SELECT id_cargo FROM cargos
                WHERE id_usuario = %s AND tipo_cargo = 'CUOTA_MENSUAL'
                  AND periodo_mes = %s AND periodo_anio = %s
                """,
                (s["id_usuario"], payload.periodo_mes, payload.periodo_anio),
            )
            if cursor.fetchone():
                continue

            monto = Decimal(str(s["cuota_mensual_base"]))
            cursor.execute(
                """
                INSERT INTO cargos (id_usuario, tipo_cargo, concepto, periodo_mes, periodo_anio,
                                    monto_total, monto_pagado, saldo_pendiente, estatus, fecha_emision, fecha_vencimiento)
                VALUES (%s, 'CUOTA_MENSUAL', %s, %s, %s, %s, 0.00, %s, 'PENDIENTE', %s, %s)
                """,
                (s["id_usuario"], concepto, payload.periodo_mes, payload.periodo_anio, monto, monto, hoy, payload.fecha_vencimiento),
            )
            creados += 1

        conn.commit()
        return {"cargos_generados": creados}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@app.post("/admin/cargos/extraordinarios")
def crear_cargo_extraordinario(payload: CargoExtraordinarioRequest, admin: dict = Depends(require_admin)):
    if payload.monto_total <= 0:
        raise HTTPException(status_code=400, detail="El monto debe ser mayor a 0")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        hoy = date.today().isoformat()
        monto = Decimal(str(payload.monto_total))

        if payload.para_todos:
            cursor.execute("SELECT id_usuario FROM usuarios WHERE rol = 'MIEMBRO' AND activo = TRUE")
            destinatarios = [row["id_usuario"] for row in cursor.fetchall()]
        else:
            if not payload.id_usuario:
                raise HTTPException(status_code=400, detail="Indica id_usuario o marca para_todos")
            destinatarios = [payload.id_usuario]

        for uid in destinatarios:
            cursor.execute(
                """
                INSERT INTO cargos (id_usuario, tipo_cargo, concepto, periodo_mes, periodo_anio,
                                    monto_total, monto_pagado, saldo_pendiente, estatus, fecha_emision, fecha_vencimiento)
                VALUES (%s, 'EXTRAORDINARIO', %s, NULL, NULL, %s, 0.00, %s, 'PENDIENTE', %s, %s)
                """,
                (uid, payload.concepto.strip(), monto, monto, hoy, payload.fecha_vencimiento),
            )

        conn.commit()
        return {"cargos_creados": len(destinatarios)}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@app.post("/admin/pagos")
def crear_pago(payload: PagoRequest, admin: dict = Depends(require_admin)):
    conn = get_connection()
    try:
        return registrar_pago_transaccional(conn, admin["id_usuario"], payload.model_dump())
    finally:
        conn.close()


@app.post("/admin/egresos")
def crear_egreso(payload: EgresoRequest, admin: dict = Depends(require_admin)):
    if payload.monto <= 0:
        raise HTTPException(status_code=400, detail="El monto del egreso debe ser mayor a 0")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute(
            """
            INSERT INTO egresos (registrado_por, concepto, categoria, monto, fecha_egreso, comprobante_ref)
            VALUES (%s, %s, %s, %s, NOW(), %s)
            """,
            (admin["id_usuario"], payload.concepto.strip(), payload.categoria.strip(), Decimal(str(payload.monto)), payload.comprobante_ref),
        )
        nuevo_id = cursor.lastrowid
        conn.commit()
        balance = obtener_balance_global(cursor)
        return {"id_egreso": nuevo_id, "balance": balance}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@app.get("/admin/corte-caja")
def corte_caja(
    fecha_inicio: str = Query(..., description="YYYY-MM-DD"),
    fecha_fin: str = Query(..., description="YYYY-MM-DD"),
    admin: dict = Depends(require_admin),
):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        return generar_corte_caja(cursor, fecha_inicio, fecha_fin)
    finally:
        cursor.close()
        conn.close()