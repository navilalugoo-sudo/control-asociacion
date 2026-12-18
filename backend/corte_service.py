
from decimal import Decimal

def obtener_balance_global(cursor) -> dict:
    cursor.execute("SELECT COALESCE(SUM(monto_total_recibido), 0.00) AS total FROM pagos")
    ingresos = Decimal(str(cursor.fetchone()["total"]))

    cursor.execute("SELECT COALESCE(SUM(monto), 0.00) AS total FROM egresos")
    egresos = Decimal(str(cursor.fetchone()["total"]))

    return {
        "total_recaudado": float(ingresos),
        "total_gastado": float(egresos),
        "saldo_neto_disponible": float(ingresos - egresos),
    }

def generar_corte_caja(cursor, fecha_inicio: str, fecha_fin: str) -> dict:
    # Saldo inicial previo a fecha_inicio (00:00:00 de fecha_inicio)
    cursor.execute(
        "SELECT COALESCE(SUM(monto_total_recibido), 0.00) AS total FROM pagos WHERE fecha_pago < %s",
        (f"{fecha_inicio} 00:00:00",),
    )
    ingresos_previos = Decimal(str(cursor.fetchone()["total"]))

    cursor.execute(
        "SELECT COALESCE(SUM(monto), 0.00) AS total FROM egresos WHERE fecha_egreso < %s",
        (f"{fecha_inicio} 00:00:00",),
    )
    egresos_previos = Decimal(str(cursor.fetchone()["total"]))
    saldo_inicial = ingresos_previos - egresos_previos

    # Ingresos del periodo [fecha_inicio, fecha_fin]
    cursor.execute(
        """
        SELECT p.id_pago, p.fecha_pago, u.nombre_completo, u.numero_socio,
               p.metodo_pago, p.referencia, p.monto_total_recibido,
               GROUP_CONCAT(c.concepto SEPARATOR ' | ') AS conceptos
        FROM pagos p
        JOIN usuarios u ON p.id_usuario = u.id_usuario
        LEFT JOIN detalle_pagos dp ON p.id_pago = dp.id_pago
        LEFT JOIN cargos c ON dp.id_cargo = c.id_cargo
        WHERE DATE(p.fecha_pago) BETWEEN %s AND %s
        GROUP BY p.id_pago
        ORDER BY p.fecha_pago ASC
        """,
        (fecha_inicio, fecha_fin),
    )
    lista_ingresos = cursor.fetchall()
    total_ingresos = sum(Decimal(str(row["monto_total_recibido"])) for row in lista_ingresos)

    # Egresos del periodo [fecha_inicio, fecha_fin]
    cursor.execute(
        """
        SELECT id_egreso, fecha_egreso, concepto, categoria, monto, comprobante_ref
        FROM egresos
        WHERE DATE(fecha_egreso) BETWEEN %s AND %s
        ORDER BY fecha_egreso ASC
        """,
        (fecha_inicio, fecha_fin),
    )
    lista_egresos = cursor.fetchall()
    total_egresos = sum(Decimal(str(row["monto"])) for row in lista_egresos)

    flujo_neto = total_ingresos - total_egresos
    saldo_final = saldo_inicial + flujo_neto

    return {
        "rango": {"fecha_inicio": fecha_inicio, "fecha_fin": fecha_fin},
        "saldo_inicial_acumulado": float(saldo_inicial),
        "total_ingresos_periodo": float(total_ingresos),
        "total_egresos_periodo": float(total_egresos),
        "balance_neto_periodo": float(flujo_neto),
        "saldo_final_caja": float(saldo_final),
        "ingresos": lista_ingresos,
        "egresos": lista_egresos,
    }