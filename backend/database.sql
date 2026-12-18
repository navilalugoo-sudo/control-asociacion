CREATE DATABASE IF NOT EXISTS control_asociacion
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE control_asociacion;

-- 1. Usuarios
CREATE TABLE usuarios (
    id_usuario INT AUTO_INCREMENT PRIMARY KEY,
    numero_socio VARCHAR(20) UNIQUE NULL,
    nombre_completo VARCHAR(120) NOT NULL,
    correo VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    rol ENUM('ADMIN', 'MIEMBRO') NOT NULL,
    cuota_mensual_base DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_registro DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_cuota_base_no_negativa CHECK (cuota_mensual_base >= 0.00)
);

-- 2. Cargos 
CREATE TABLE cargos (
    id_cargo INT AUTO_INCREMENT PRIMARY KEY,
    id_usuario INT NOT NULL,
    tipo_cargo ENUM('CUOTA_MENSUAL', 'EXTRAORDINARIO') NOT NULL,
    concepto VARCHAR(150) NOT NULL,
    periodo_mes TINYINT NULL,
    periodo_anio SMALLINT NULL,
    monto_total DECIMAL(10,2) NOT NULL,
    monto_pagado DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    saldo_pendiente DECIMAL(10,2) NOT NULL,
    estatus ENUM('PENDIENTE', 'PARCIAL', 'LIQUIDADO') NOT NULL DEFAULT 'PENDIENTE',
    fecha_emision DATE NOT NULL,
    fecha_vencimiento DATE NULL,
    CONSTRAINT fk_cargos_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario),
    CONSTRAINT chk_mes_valido CHECK (periodo_mes IS NULL OR (periodo_mes BETWEEN 1 AND 12)),
    CONSTRAINT chk_monto_total_pos CHECK (monto_total > 0.00),
    CONSTRAINT chk_monto_pagado_valido CHECK (monto_pagado >= 0.00 AND monto_pagado <= monto_total),
    CONSTRAINT chk_saldo_pendiente_valido CHECK (saldo_pendiente >= 0.00)
);

-- 3. Pagos
CREATE TABLE pagos (
    id_pago INT AUTO_INCREMENT PRIMARY KEY,
    id_usuario INT NOT NULL,
    registrado_por INT NOT NULL,
    fecha_pago DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    monto_total_recibido DECIMAL(10,2) NOT NULL,
    metodo_pago ENUM('EFECTIVO', 'TRANSFERENCIA', 'TARJETA') NOT NULL,
    referencia VARCHAR(80) NULL,
    CONSTRAINT fk_pagos_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario),
    CONSTRAINT fk_pagos_admin FOREIGN KEY (registrado_por) REFERENCES usuarios(id_usuario),
    CONSTRAINT chk_pago_recibido_pos CHECK (monto_total_recibido > 0.00)
);

-- 4. Detalle de pagos 
CREATE TABLE detalle_pagos (
    id_detalle INT AUTO_INCREMENT PRIMARY KEY,
    id_pago INT NOT NULL,
    id_cargo INT NOT NULL,
    monto_abonado DECIMAL(10,2) NOT NULL,
    CONSTRAINT fk_detalle_pago FOREIGN KEY (id_pago) REFERENCES pagos(id_pago),
    CONSTRAINT fk_detalle_cargo FOREIGN KEY (id_cargo) REFERENCES cargos(id_cargo),
    CONSTRAINT chk_monto_abonado_pos CHECK (monto_abonado > 0.00)
);

-- 5. Egresos
CREATE TABLE egresos (
    id_egreso INT AUTO_INCREMENT PRIMARY KEY,
    registrado_por INT NOT NULL,
    concepto VARCHAR(150) NOT NULL,
    categoria VARCHAR(60) NOT NULL,
    monto DECIMAL(10,2) NOT NULL,
    fecha_egreso DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    comprobante_ref VARCHAR(100) NULL,
    CONSTRAINT fk_egresos_admin FOREIGN KEY (registrado_por) REFERENCES usuarios(id_usuario),
    CONSTRAINT chk_egreso_monto_pos CHECK (monto > 0.00)
);




-- Datos semilla (reemplaza password_hash por hashes generados con bcrypt)
INSERT INTO usuarios (numero_socio, nombre_completo, correo, password_hash, rol, cuota_mensual_base, activo)
VALUES
(NULL, 'Admin General', 'admin@asociacion.org', '$2b$12$ejemplo1234567890123456789012345678901234567890', 'ADMIN', 0.00, TRUE),