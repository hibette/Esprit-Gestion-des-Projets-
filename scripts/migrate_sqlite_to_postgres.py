#!/usr/bin/env python3
"""
scripts/migrate_sqlite_to_postgres.py
======================================
ETL de migration de données : SQLite (instance/chatbot_auth.db) vers PostgreSQL.

Caractéristiques :
- Ouverture de SQLite en lecture seule (read-only mode) sans aucun impact sur la source.
- Ordre topologique strict respectant les contraintes de clés étrangères (FK).
- Normalisation des types : entiers 0/1 -> booléens Python, chaînes ISO -> datetime/date.
- Réalignement automatique des séquences PostgreSQL (setval) pour chaque table.
- Support du mode simulation (--dry-run) et de l'initialisation du schéma (--init-schema).
- Support optionnel de la troncature préalable avec cascade (--truncate).
- Transactions atomiques avec rollback en cas d'erreur.
"""

import os
import sys
import sqlite3
import argparse
import logging
from datetime import datetime, date
from typing import Dict, Any, List, Optional
from urllib.parse import quote_plus

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("sqlite_to_postgres")


# Ordre topologique strict des tables à migrer
TABLE_ORDER = [
    "user",
    "projet",
    "affectation_stagiaire_encadrant",
    "affectation_stagiaire_projet",
    "attestation_stage",
    "attestation_audit_log",
    "rapport_stage",
    "remarque_rapport",
    "phone_verifications",
    "registration_attempts",
    "password_change_verifications",
]

# Définition des colonnes booléennes pour conversion fiable
BOOLEAN_COLUMNS = {
    "user": ["is_verified"],
    "attestation_stage": ["is_deleted"],
    "phone_verifications": ["is_verified", "used"],
    "password_change_verifications": ["used"],
}

# Définition des colonnes de type DATE (sans heure)
DATE_COLUMNS = {
    "attestation_stage": ["date_debut", "date_fin"],
}

# Définition des colonnes DATETIME
DATETIME_COLUMNS = {
    "user": ["created_at"],
    "projet": ["created_at"],
    "affectation_stagiaire_encadrant": ["created_at"],
    "affectation_stagiaire_projet": ["created_at"],
    "attestation_stage": ["date", "deleted_at"],
    "attestation_audit_log": ["created_at"],
    "rapport_stage": ["date_depot"],
    "remarque_rapport": ["date_remarque"],
    "phone_verifications": ["created_at", "expires_at"],
    "registration_attempts": ["last_attempt", "blocked_until"],
    "password_change_verifications": ["created_at", "expires_at"],
}


def parse_date(val: Any) -> Optional[date]:
    """Convertit une valeur date ou chaîne ISO en datetime.date."""
    if val is None or val == "":
        return None
    if isinstance(val, date):
        return val
    if isinstance(val, datetime):
        return val.date()
    val_str = str(val).strip()
    # Gestion des formats YYYY-MM-DD
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(val_str, fmt).date()
        except ValueError:
            pass
    # Tentative ISO générique
    try:
        return datetime.fromisoformat(val_str).date()
    except Exception:
        logger.warning(f"Impossible de convertir la date : {val_str}")
        return None


def parse_datetime(val: Any) -> Optional[datetime]:
    """Convertit une valeur datetime ou chaîne ISO en datetime.datetime."""
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val
    if isinstance(val, date):
        return datetime(val.year, val.month, val.day)
    val_str = str(val).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(val_str, fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(val_str)
    except Exception:
        logger.warning(f"Impossible de convertir le datetime : {val_str}")
        return None


def parse_boolean(val: Any) -> Optional[bool]:
    """Convertit une valeur SQLite (0, 1, '1', 'true', etc.) en booléen strict."""
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    val_str = str(val).strip().lower()
    return val_str in ("1", "true", "t", "yes", "y", "vrai")


def get_sqlite_connection(db_path: str) -> sqlite3.Connection:
    """Ouvre une connexion SQLite en lecture seule stricte."""
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Base SQLite introuvable au chemin : {db_path}")
    # Utilisation du mode lecture seule via URI SQLite
    uri = f"file:{os.path.abspath(db_path)}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def extract_table_data(sqlite_conn: sqlite3.Connection, table_name: str) -> List[Dict[str, Any]]:
    """Extrait toutes les lignes d'une table SQLite sous forme de dictionnaires."""
    cursor = sqlite_conn.cursor()
    # Vérification de l'existence de la table
    cursor.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,)
    )
    if cursor.fetchone()[0] == 0:
        logger.info(f"Table '{table_name}' non présente dans SQLite source, ignorée.")
        return []

    cursor.execute(f'SELECT * FROM "{table_name}"')
    rows = cursor.fetchall()
    data = [dict(row) for row in rows]
    return data


def transform_rows(table_name: str, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Transforme les types de données d'une table pour compatibilité PostgreSQL."""
    transformed = []
    bool_cols = BOOLEAN_COLUMNS.get(table_name, [])
    date_cols = DATE_COLUMNS.get(table_name, [])
    datetime_cols = DATETIME_COLUMNS.get(table_name, [])

    for row in rows:
        item = dict(row)
        for col in bool_cols:
            if col in item:
                item[col] = parse_boolean(item[col])
        for col in date_cols:
            if col in item:
                item[col] = parse_date(item[col])
        for col in datetime_cols:
            if col in item:
                item[col] = parse_datetime(item[col])
        transformed.append(item)
    return transformed


def resolve_postgres_url(cli_url: Optional[str]) -> str:
    """Résout l'URL PostgreSQL cible depuis CLI ou variables d'environnement."""
    if cli_url:
        return cli_url

    raw = os.getenv("DATABASE_URL") or os.getenv("SQLALCHEMY_DATABASE_URI")
    if raw:
        if raw.startswith("postgres://"):
            raw = raw.replace("postgres://", "postgresql://", 1)
        return raw

    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    user = os.getenv("POSTGRES_USER", "appuser")
    password = os.getenv("POSTGRES_PASSWORD", "")
    db = os.getenv("POSTGRES_DB", "internship_mgmt")

    user_quoted = quote_plus(user)
    password_quoted = quote_plus(password)
    return f"postgresql://{user_quoted}:{password_quoted}@{host}:{port}/{db}"


def run_migration(
    sqlite_path: str,
    postgres_url: str,
    dry_run: bool = False,
    truncate: bool = False,
    init_schema: bool = False,
) -> bool:
    """Exécute l'ETL complet de SQLite vers PostgreSQL."""
    logger.info("=" * 70)
    logger.info("DÉMARRAGE DE LA MIGRATION SQLITE -> POSTGRESQL")
    logger.info(f"Source SQLite  : {os.path.abspath(sqlite_path)}")
    logger.info(f"Mode dry-run   : {dry_run}")
    logger.info(f"Troncature     : {truncate}")
    logger.info(f"Init schéma    : {init_schema}")
    logger.info("=" * 70)

    # 1. Connexion SQLite en lecture seule
    sqlite_conn = get_sqlite_connection(sqlite_path)

    # 2. Extraction et transformation des données en mémoire
    dataset: Dict[str, List[Dict[str, Any]]] = {}
    total_source_rows = 0

    for table in TABLE_ORDER:
        raw_rows = extract_table_data(sqlite_conn, table)
        clean_rows = transform_rows(table, raw_rows)
        dataset[table] = clean_rows
        count = len(clean_rows)
        total_source_rows += count
        logger.info(f"[EXTRACTION] Table '{table}': {count} lignes extraites et typées.")

    sqlite_conn.close()

    if dry_run:
        logger.info("-" * 70)
        logger.info(f"[DRY-RUN] Simulation terminée. Total de lignes sources : {total_source_rows}.")
        logger.info("[DRY-RUN] Aucune écriture n'a été effectuée sur la base PostgreSQL cible.")
        return True

    # 3. Import dans PostgreSQL via SQLAlchemy
    try:
        from sqlalchemy import create_engine, text, MetaData, Table
        from sqlalchemy.orm import sessionmaker
    except ImportError:
        logger.error("SQLAlchemy est requis pour exécuter la migration.")
        return False

    logger.info("[PG] Connexion au serveur PostgreSQL cible...")
    engine = create_engine(postgres_url, isolation_level="READ COMMITTED")

    # Initialisation optionnelle du schéma
    if init_schema:
        logger.info("[PG] Initialisation du schéma SQLAlchemy (create_all)...")
        sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
        try:
            from app import db, app as flask_app
            with flask_app.app_context():
                db.create_all()
            logger.info("[PG] Schéma initialisé avec succès.")
        except Exception as e:
            logger.warning(f"[PG] Impossible d'appeler db.create_all() directement ({e}), poursuite avec le schéma existant.")

    # 4. Troncature optionnelle si demandée
    metadata = MetaData()
    metadata.reflect(bind=engine)

    with engine.begin() as conn:
        if truncate:
            logger.info("[PG] Troncature des tables dans l'ordre inverse des dépendances...")
            for table in reversed(TABLE_ORDER):
                if table in metadata.tables:
                    logger.info(f"[PG] TRUNCATE TABLE \"{table}\" CASCADE...")
                    conn.execute(text(f'TRUNCATE TABLE "{table}" RESTART IDENTITY CASCADE;'))

        # 5. Insertion des données dans l'ordre topologique
        total_inserted = 0
        for table_name in TABLE_ORDER:
            rows = dataset.get(table_name, [])
            if not rows:
                logger.info(f"[PG] Table '{table_name}' vide, étape suivante.")
                continue

            if table_name not in metadata.tables:
                logger.error(f"[PG] ERREUR : La table cible '{table_name}' n'existe pas dans le schéma PostgreSQL !")
                raise RuntimeError(f"Table '{table_name}' manquante dans PostgreSQL.")

            table_obj = metadata.tables[table_name]
            logger.info(f"[PG] Insertion de {len(rows)} lignes dans '{table_name}'...")
            conn.execute(table_obj.insert(), rows)
            total_inserted += len(rows)

            # 6. Réalignement immédiat de la séquence SERIAL
            if "id" in [c.name for c in table_obj.columns]:
                seq_query = text(f"""
                    SELECT setval(
                        pg_get_serial_sequence('"{table_name}"', 'id'),
                        COALESCE(MAX(id), 1),
                        MAX(id) IS NOT NULL
                    )
                    FROM "{table_name}";
                """)
                try:
                    conn.execute(seq_query)
                    logger.info(f"[PG] Séquence id synchronisée pour '{table_name}'.")
                except Exception as seq_err:
                    logger.warning(f"[PG] Avertissement alignement séquence sur '{table_name}' : {seq_err}")

    logger.info("=" * 70)
    logger.info(f"[SUCCÈS] Migration terminée avec succès : {total_inserted} lignes insérées.")
    logger.info("Toutes les séquences SERIAL ont été synchronisées.")
    logger.info("=" * 70)
    return True


def main():
    parser = argparse.ArgumentParser(description="Migration ETL SQLite vers PostgreSQL")
    parser.add_argument(
        "--sqlite-path",
        default=os.path.join(os.path.dirname(__file__), "..", "instance", "chatbot_auth.db"),
        help="Chemin vers le fichier SQLite source (défaut: instance/chatbot_auth.db)"
    )
    parser.add_argument(
        "--postgres-url",
        default=None,
        help="URL de connexion PostgreSQL (défaut: calculée depuis variables d'environnement)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simuler l'extraction et le typage sans écrire dans PostgreSQL"
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Tronquer les tables PostgreSQL cibles avant insertion"
    )
    parser.add_argument(
        "--init-schema",
        action="store_true",
        help="Créer les tables manquantes dans PostgreSQL avant l'insertion"
    )

    args = parser.parse_args()
    sqlite_resolved = os.path.abspath(args.sqlite_path)
    pg_resolved = resolve_postgres_url(args.postgres_url)

    success = run_migration(
        sqlite_path=sqlite_resolved,
        postgres_url=pg_resolved,
        dry_run=args.dry_run,
        truncate=args.truncate,
        init_schema=args.init_schema,
    )

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
