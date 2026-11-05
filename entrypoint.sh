#!/bin/sh
set -e

echo "[ENTRYPOINT] Démarrage du conteneur..."

# Vérification de la disponibilité de PostgreSQL
if [ -n "$POSTGRES_HOST" ] || [ -n "$DATABASE_URL" ]; then
    echo "[ENTRYPOINT] Vérification de la connectivité PostgreSQL..."
    max_retries=30
    counter=0
    until python -c "
import os, sys, psycopg2
from sqlalchemy.engine.url import make_url

url = os.getenv('DATABASE_URL')
if url:
    try:
        u = make_url(url)
        dbname = u.database
        user = u.username
        password = u.password
        host = u.host or 'localhost'
        port = int(u.port or 5432)
    except Exception:
        sys.exit(1)
else:
    host = os.getenv('POSTGRES_HOST', 'db')
    port = int(os.getenv('POSTGRES_PORT', '5432'))
    user = os.getenv('POSTGRES_USER', 'appuser')
    password = os.getenv('POSTGRES_PASSWORD', '')
    dbname = os.getenv('POSTGRES_DB', 'internship_mgmt')

try:
    conn = psycopg2.connect(
        dbname=dbname,
        user=user,
        password=password,
        host=host,
        port=port,
        connect_timeout=2
    )
    conn.close()
    sys.exit(0)
except Exception:
    sys.exit(1)
" > /dev/null 2>&1; do
        counter=$((counter + 1))
        if [ $counter -ge $max_retries ]; then
            echo "[ENTRYPOINT] ERREUR: Délai dépassé en attendant PostgreSQL."
            exit 1
        fi
        echo "[ENTRYPOINT] En attente de PostgreSQL ($counter/$max_retries)..."
        sleep 1
    done
    echo "[ENTRYPOINT] Connexion PostgreSQL établie avec succès."
fi

# Initialisation du schéma SQLAlchemy et warmup
echo "[ENTRYPOINT] Initialisation du schéma de données..."
python -c "
import sys
from app import init_db_and_warmup
success = init_db_and_warmup()
if not success:
    print('[ENTRYPOINT] ERREUR CRITIQUE: Échec de l\'initialisation de la base de données (init_db_and_warmup a retourné False).', file=sys.stderr)
    sys.exit(1)
"

echo "[ENTRYPOINT] Lancement de la commande principale..."
exec "$@"
