from decimal import Decimal
from fastapi import HTTPException

def registrar_pago_transaccional(conn, id_admin: int, datos: dict) -> dict:
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()

        total_recibido = Decimal(str(datos["monto_total_recibido"]))
        abonos = datos["abonos"]  # Lista de {"id_cargo": int, "monto_abonado": float}

        suma_abonos = sum(Decimal(str(item["monto_abonado"])) for item in abonos)
        if suma_abonos <= Decimal("0.00") or suma_abonos != total_recibido:
            raise HTTPException(
                status_code=400,
                detail="La suma de los abonos debe ser mayor a 0 y coincidir con monto_total_recibido",
            )

        cursor.execute(
            """
            INSERT INTO pagos (id_usuario, registrado_por, fecha_pago, monto_total_recibido, metodo_pago, referencia)
            VALUES (%s, %s, NOW(), %s, %s, %s)
            """,
            (
                datos["id_usuario"],
                id_admin,
                total_recibido,
                datos["metodo_pago"],
                datos.get("referencia"),
            ),
        )
        id_pago = cursor.lastrowid

        for item in abonos:
            id_cargo = item["id_cargo"]
            monto_abono = Decimal(str(item["monto_abonado"]))

            cursor.execute(
                """
                SELECT id_usuario, monto_total, monto_pagado, saldo_pendiente
                FROM cargos
                WHERE id_cargo = %s
                FOR UPDATE
                """,
                (id_cargo,),
            )
            cargo = cursor.fetchone()
            if not cargo:
                raise HTTPException(status_code=404, detail=f"Cargo {id_cargo} no encontrado")
            if cargo["id_usuario"] != datos["id_usuario"]:
                raise HTTPException(status_code=400, detail="El cargo no pertenece al miembro indicado")

            saldo_actual = Decimal(str(cargo["saldo_pendiente"]))
            if monto_abono <= Decimal("0.00") or monto_abono > saldo_actual:
                raise HTTPException(
                    status_code=400,
                    detail=f"El abono ({monto_abono}) excede el saldo pendiente ({saldo_actual}) del cargo {id_cargo}",
                )

            nuevo_pagado = Decimal(str(cargo["monto_pagado"])) + monto_abono
            nuevo_saldo = Decimal(str(cargo["monto_total"])) - nuevo_pagado

            if nuevo_saldo == Decimal("0.00"):
                nuevo_estatus = "LIQUIDADO"
            elif nuevo_pagado > Decimal("0.00"):
                nuevo_estatus = "PARCIAL"
            else:
                nuevo_estatus = "PENDIENTE"

            cursor.execute(
                """
                INSERT INTO detalle_pagos (id_pago, id_cargo, monto_abonado)
                VALUES (%s, %s, %s)
                """,
                (id_pago, id_cargo, monto_abono),
            )

            cursor.execute(
                """
                UPDATE cargos
                SET monto_pagado = %s,
                    saldo_pendiente = %s,
                    estatus = %s
                WHERE id_cargo = %s
                """,
                (nuevo_pagado, nuevo_saldo, nuevo_estatus, id_cargo),
            )

        conn.commit()
        return {"id_pago": id_pago, "estatus": "REGISTRADO"}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()