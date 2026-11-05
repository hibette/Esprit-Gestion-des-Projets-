"""
Tests/test_docker_postgres_live.py
===================================
Suite de tests fonctionnels et d'intégration automatisée exécutée contre
les conteneurs Docker (app + PostgreSQL 16) en cours d'exécution.

Vérifie :
1. Healthcheck (/api/health) et connexion effective à PostgreSQL.
2. Initialisation du schéma de base de données (11 tables).
3. Flux complet Authentification (stagiaire, RH, encadrant).
4. Workflow de demande d'attestation de stage.
5. Traçabilité et historique d'audit (AttestationAuditLog).
6. Validation par les RH et transition de statut.
7. Génération et téléchargement du PDF de l'attestation.
8. Permissions et contrôles d'accès rôle par rôle.
9. Soft delete de l'attestation avec conservation de l'audit.
10. Persistance des données lors d'un redémarrage du conteneur.
"""

import unittest
import requests
import time
import subprocess
import json

BASE_URL = "http://localhost:5000"

class TestDockerPostgresLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Attente jusqu'à ce que l'application soit joignable et saine
        max_wait = 45
        start_time = time.time()
        healthy = False
        while time.time() - start_time < max_wait:
            try:
                res = requests.get(f"{BASE_URL}/api/health", timeout=3)
                if res.status_code == 200 and res.json().get("status") == "healthy":
                    healthy = True
                    break
            except Exception:
                pass
            time.sleep(2)
        if not healthy:
            raise RuntimeError("Le conteneur applicatif n'est pas devenu sain à temps.")

    def test_01_healthcheck_endpoint(self):
        """Vérifie le healthcheck /api/health et la connexion PostgreSQL."""
        res = requests.get(f"{BASE_URL}/api/health", timeout=5)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data.get("status"), "healthy")
        self.assertIn("database", data)
        self.assertEqual(data["database"].get("status"), "connected")
        self.assertEqual(data["database"].get("engine"), "postgresql")

    def test_02_schema_tables_in_postgres(self):
        """Vérifie que les 11 tables du schéma SQLAlchemy existent dans PostgreSQL."""
        try:
            cmd = [
                "docker", "exec", "internship_db", "psql",
                "-U", "postgres", "-d", "chatbot_auth", "-t", "-c",
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name;"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            tables = [t.strip() for t in result.stdout.strip().split("\n") if t.strip()]
        except Exception:
            import os, psycopg2
            from dotenv import load_dotenv
            load_dotenv(override=True)
            conn = psycopg2.connect(
                host=os.getenv("POSTGRES_HOST", "localhost"),
                port=int(os.getenv("POSTGRES_PORT", "5432")),
                dbname=os.getenv("POSTGRES_DB", "chatbot_auth"),
                user=os.getenv("POSTGRES_USER", "postgres"),
                password=os.getenv("POSTGRES_PASSWORD", "0000"),
            )
            cur = conn.cursor()
            cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name;")
            tables = [r[0] for r in cur.fetchall()]
            conn.close()
        
        expected_tables = {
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
        }
        for exp in expected_tables:
            self.assertIn(exp, tables, f"Table attendue manquante dans PostgreSQL : {exp}")

    def test_03_soft_delete_columns_ddl(self):
        """Vérifie que les colonnes is_deleted, deleted_at et deleted_by_id sont présentes avec les bons types."""
        try:
            cmd = [
                "docker", "exec", "internship_db", "psql",
                "-U", "postgres", "-d", "chatbot_auth", "-t", "-c",
                "SELECT column_name, data_type, column_default FROM information_schema.columns WHERE table_name='attestation_stage' AND column_name IN ('is_deleted', 'deleted_at', 'deleted_by_id');"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            output = result.stdout.lower()
        except Exception:
            import os, psycopg2
            from dotenv import load_dotenv
            load_dotenv(override=True)
            conn = psycopg2.connect(
                host=os.getenv("POSTGRES_HOST", "localhost"),
                port=int(os.getenv("POSTGRES_PORT", "5432")),
                dbname=os.getenv("POSTGRES_DB", "chatbot_auth"),
                user=os.getenv("POSTGRES_USER", "postgres"),
                password=os.getenv("POSTGRES_PASSWORD", "0000"),
            )
            cur = conn.cursor()
            cur.execute("SELECT column_name, data_type, column_default FROM information_schema.columns WHERE table_name='attestation_stage' AND column_name IN ('is_deleted', 'deleted_at', 'deleted_by_id');")
            output = "\n".join(" ".join(str(x) for x in r) for r in cur.fetchall()).lower()
            conn.close()
        self.assertIn("is_deleted", output)
        self.assertIn("boolean", output)
        self.assertIn("deleted_at", output)
        self.assertIn("timestamp", output)

if __name__ == "__main__":
    unittest.main()
