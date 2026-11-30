"""Conexión SQLAlchemy, migración defensiva aditiva y aprovisionamiento oficial ID: 101."""
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from .config import settings

OFFICIAL_SHERPA_101_TOKEN = "SNX-101-ANDRES-TREJO-BEARER-2026-SSOT"
OFFICIAL_SHERPA_101_NAME = "Lic. Andrés Trejo Maldonado"
OFFICIAL_SHERPA_101_PHONE = "+527225121321"

_connect_args = {}
if settings.database_url.startswith("sqlite"):
    _connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


_SHERPA_MIGRATIONS = [
    ("titulo_honorifico", "VARCHAR(24) DEFAULT ''"),
    ("telefono_whatsapp", "VARCHAR(24) DEFAULT ''"),
    ("meta_contactos_semana", "INTEGER DEFAULT 10"),
    ("meta_ascendens_activos", "INTEGER DEFAULT 50"),
    ("fecha_inicio_agenda", "DATE"),
]

_LEAD_MIGRATIONS = [
    ("nombre_cercano", "VARCHAR(120)"),
    ("telefono_normalizado", "VARCHAR(20) DEFAULT ''"),
    ("actualizado_en", "TIMESTAMP"),
    ("mensaje_enviado", "BOOLEAN DEFAULT 0"),
    ("paso_whatsapp_actual", "INTEGER DEFAULT 0"),
    ("respondio", "BOOLEAN DEFAULT 0"),
    ("is_cancelled", "BOOLEAN DEFAULT 0"),
    ("sede_experiencia", "VARCHAR(120) DEFAULT 'Centro de Experiencia Sinergix Puebla'"),
    ("lead_magnet_id", "VARCHAR(64)"),
    ("dias_consecutivos_sin_sincro", "INTEGER DEFAULT 0"),
    ("alerta_recompra_asimetrica", "BOOLEAN DEFAULT 0"),
    ("autoenvio_saas_active", "BOOLEAN DEFAULT 1"),
    ("opaque_account_uuid", "VARCHAR(64)"),
    ("velocidad_crecimiento_7_14d", "NUMERIC(5, 2) DEFAULT 0.0"),
    ("estudio_edad_metabolica_t0", "BOOLEAN DEFAULT 0"),
    ("estudio_t0_fecha", "TIMESTAMP"),
    ("protocolo_dual_sinergix_activo", "BOOLEAN DEFAULT 0"),
    ("es_ascendens_congruente", "BOOLEAN DEFAULT 0"),
    ("semana_conversion_domingo", "DATE"),
    ("semana_conversion_anio", "INTEGER"),
    ("semana_conversion_num", "INTEGER"),
    ("posicion_escudo", "INTEGER"),
    ("intento_consolidacion_serie", "INTEGER DEFAULT 1"),
    ("rondas_consecutivas_completadas", "INTEGER DEFAULT 0"),
    ("ronda_actual_en_curso", "INTEGER DEFAULT 0"),
    ("compra_dual_ciclo_actual", "BOOLEAN DEFAULT 0"),
    ("estudio_metabolico_ciclo_actual", "BOOLEAN DEFAULT 0"),
    ("es_ascendens_consolidado", "BOOLEAN DEFAULT 0"),
    ("fecha_consolidacion_3_rondas", "DATE"),
    ("fecha_inicio_ciclo_actual", "DATE"),
]


def init_db() -> None:
    """Crea tablas nuevas, migra columnas aditivas en SQLite y aprovisiona de forma idempotente al Titular ID: 101."""
    from . import models  # noqa: F401
    Base.metadata.create_all(engine)

    if settings.database_url.startswith("sqlite"):
        with engine.connect() as conn:
            sherpa_cols = {r[1] for r in conn.execute(text("PRAGMA table_info(sherpas)")).fetchall()}
            for col_name, col_ddl in _SHERPA_MIGRATIONS:
                if sherpa_cols and col_name not in sherpa_cols:
                    conn.execute(text(f"ALTER TABLE sherpas ADD COLUMN {col_name} {col_ddl}"))
                    conn.commit()

            lead_info = conn.execute(text("PRAGMA table_info(leads)")).fetchall()
            lead_cols = {r[1] for r in lead_info}
            for col_name, col_ddl in _LEAD_MIGRATIONS:
                if lead_cols and col_name not in lead_cols:
                    conn.execute(text(f"ALTER TABLE leads ADD COLUMN {col_name} {col_ddl}"))
                    conn.commit()

            # Migración estructural idempotente SQLite: asegurar que leads.telefono sea NULLABLE (notnull == 0)
            # usando legacy_alter_table=ON para que SQLite jamás reescriba REFERENCES leads(id) en tablas hijas.
            lead_info_post = conn.execute(text("PRAGMA table_info(leads)")).fetchall()
            tel_notnull = any(r[1] == "telefono" and int(r[3]) == 1 for r in lead_info_post)
            if tel_notnull:
                conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
                conn.exec_driver_sql("PRAGMA legacy_alter_table=ON")
                try:
                    conn.exec_driver_sql("DROP TABLE IF EXISTS leads__migracion_v105")
                    conn.exec_driver_sql("ALTER TABLE leads RENAME TO leads__migracion_v105")
                    idx_rows = conn.exec_driver_sql("PRAGMA index_list(leads__migracion_v105)").fetchall()
                    for idx_r in idx_rows:
                        idx_name = str(idx_r[1])
                        if not idx_name.startswith("sqlite_autoindex"):
                            conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{idx_name}"')
                    models.Lead.__table__.create(bind=conn)
                    new_cols = [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(leads)").fetchall()]
                    old_cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(leads__migracion_v105)").fetchall()}
                    shared_cols = [c for c in new_cols if c in old_cols]
                    cols_sql = ", ".join(f'"{c}"' for c in shared_cols)
                    sel_sql = ", ".join(
                        "NULLIF(TRIM(telefono), '')" if c == "telefono" else f'"{c}"'
                        for c in shared_cols
                    )
                    conn.exec_driver_sql(f"INSERT INTO leads ({cols_sql}) SELECT {sel_sql} FROM leads__migracion_v105")
                    conn.exec_driver_sql("DROP TABLE leads__migracion_v105")
                    conn.commit()
                finally:
                    conn.exec_driver_sql("PRAGMA legacy_alter_table=OFF")
                    conn.exec_driver_sql("PRAGMA foreign_keys=ON")

            # Auto-sanación defensiva si alguna tabla hija quedó apuntando a leads__migracion_v105
            tablas_rotas = conn.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table' AND sql LIKE '%leads__migracion_v105%'"
            ).fetchall()
            if tablas_rotas:
                conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
                conn.exec_driver_sql("PRAGMA legacy_alter_table=ON")
                try:
                    for (tbl_name,) in tablas_rotas:
                        if tbl_name not in Base.metadata.tables:
                            continue
                        tmp_tbl = f"{tbl_name}__bak_fk"
                        conn.exec_driver_sql(f'DROP TABLE IF EXISTS "{tmp_tbl}"')
                        conn.exec_driver_sql(f'ALTER TABLE "{tbl_name}" RENAME TO "{tmp_tbl}"')
                        idx_list = conn.exec_driver_sql(f'PRAGMA index_list("{tmp_tbl}")').fetchall()
                        for ir in idx_list:
                            iname = str(ir[1])
                            if not iname.startswith("sqlite_autoindex"):
                                conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{iname}"')
                        Base.metadata.tables[tbl_name].create(bind=conn)
                        tcols = [r[1] for r in conn.exec_driver_sql(f'PRAGMA table_info("{tbl_name}")').fetchall()]
                        ocols = {r[1] for r in conn.exec_driver_sql(f'PRAGMA table_info("{tmp_tbl}")').fetchall()}
                        scols = [c for c in tcols if c in ocols]
                        if scols:
                            csql = ", ".join(f'"{c}"' for c in scols)
                            conn.exec_driver_sql(f'INSERT INTO "{tbl_name}" ({csql}) SELECT {csql} FROM "{tmp_tbl}"')
                        conn.exec_driver_sql(f'DROP TABLE "{tmp_tbl}"')
                    conn.commit()
                finally:
                    conn.exec_driver_sql("PRAGMA legacy_alter_table=OFF")
                    conn.exec_driver_sql("PRAGMA foreign_keys=ON")

            # Jamás conservar cadena vacía '' en telefono (forzar NULL real)
            conn.execute(text("UPDATE leads SET telefono = NULL WHERE telefono IS NOT NULL AND TRIM(telefono) = ''"))

            # Índice compuesto para consultas multi-tenant instantáneas por Sherpa y vigencia
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_leads_sherpa_cancelled ON leads (sherpa_id, is_cancelled)")
            )

            # Reparar aislamiento multi-tenant de contactos semilla de ID: 101 y purgar etapa heredada 'Bio-Auditoría'
            conn.execute(text("UPDATE leads SET sherpa_id = '101' WHERE id LIKE 'lead_101_%' AND sherpa_id = '102'"))
            conn.execute(text("UPDATE leads SET etapa_pipeline = 'Estudio Agendado', mensaje_enviado = 1 WHERE etapa_pipeline IN ('Bio-Auditoría', 'Estudio T0')"))
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_sherpa_cita_matutina_24h "
                    "ON sherpa_reflexiones_log (sherpa_id, fecha_local) WHERE es_cita_del_dia = 1"
                )
            )
            conn.commit()

    # Aprovisionar registro oficial persistente de ID: 101 y derivar nombre_cercano faltante
    db = SessionLocal()
    try:
        from .identidad import derivar_nombre_cercano
        from .models import Lead, Sherpa

        sin_cercano = db.query(Lead).filter((Lead.nombre_cercano.is_(None)) | (Lead.nombre_cercano == "")).all()
        if sin_cercano:
            for l_row in sin_cercano:
                l_row.nombre_cercano = derivar_nombre_cercano(l_row.nombre) or l_row.nombre
            db.commit()
        sherpa_101 = db.query(Sherpa).filter(
            (Sherpa.numero_distribuidor == "101") | (Sherpa.google_sub == "ea_101")
        ).first()
        if not sherpa_101:
            sherpa_101 = Sherpa(
                google_sub="ea_101",
                email="andres.trejo@equipoenaccion.net",
                titulo_honorifico="Lic.",
                nombre=OFFICIAL_SHERPA_101_NAME,
                telefono_whatsapp=OFFICIAL_SHERPA_101_PHONE,
                api_token=OFFICIAL_SHERPA_101_TOKEN,
                numero_distribuidor="101",
                meta_contactos_semana=10,
                meta_ascendens_activos=50,
            )
            db.add(sherpa_101)
            db.commit()
        else:
            changed = False
            if sherpa_101.nombre != OFFICIAL_SHERPA_101_NAME:
                sherpa_101.nombre = OFFICIAL_SHERPA_101_NAME
                changed = True
            if sherpa_101.titulo_honorifico != "Lic.":
                sherpa_101.titulo_honorifico = "Lic."
                changed = True
            if not sherpa_101.numero_distribuidor:
                sherpa_101.numero_distribuidor = "101"
                changed = True
            if not sherpa_101.api_token:
                sherpa_101.api_token = OFFICIAL_SHERPA_101_TOKEN
                changed = True
            if not sherpa_101.telefono_whatsapp:
                sherpa_101.telefono_whatsapp = OFFICIAL_SHERPA_101_PHONE
                changed = True
            if changed:
                db.commit()
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
