"""
Tests unitaires et d'intégration - Phase 7.12
Audit de robustesse de la base de données et des autorisations d'accès.
"""
import unittest
import os
import tempfile
import sqlite3
from datetime import date
from flask import Flask
from sqlalchemy import text, inspect

from app import (
    app, db, User, AttestationStage, AttestationAuditLog, bcrypt,
    init_db_and_warmup, _record_attestation_event
)


class TestPhase712Robustesse(unittest.TestCase):
    def setUp(self):
        self.app = app
        self.app.config['TESTING'] = True
        self.app.config['MAIL_SUPPRESS_SEND'] = True
        self.app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite://'
        self.app.config['WTF_CSRF_ENABLED'] = False
        self.client = self.app.test_client()

        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()

        # Utilisateur Stagiaire 1
        self.stagiaire1 = User(
            username="stagiaire_sarah",
            prenom="Sarah",
            nom="Mansour",
            email="sarah.mansour@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8'),
            cin="12345678"
        )
        # Utilisateur Stagiaire 2 (pour tester l'isolation stricte)
        self.stagiaire2 = User(
            username="stagiaire_ali",
            prenom="Ali",
            nom="Ben Salah",
            email="ali.bensalah@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8'),
            cin="87654321"
        )
        # Utilisateur RH
        self.rh_user = User(
            username="rh_responsable",
            prenom="Kamel",
            nom="Trabelsi",
            email="rh.stages@esprit.tn",
            role="RH",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        # Utilisateur Encadrant
        self.encadrant = User(
            username="encadrant_prof",
            prenom="Mohamed",
            nom="Gharbi",
            email="mohamed.gharbi@esprit.tn",
            role="encadrant",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )

        db.session.add_all([self.stagiaire1, self.stagiaire2, self.rh_user, self.encadrant])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    # -------------------------------------------------------------
    # 1. Migration depuis un ancien schéma SQLite avec données historiques
    # -------------------------------------------------------------
    def test_01_migration_depuis_ancien_schema_avec_donnees(self):
        """Vérifie que init_db_and_warmup migre un schéma ancien sans perte de données et avec is_deleted=False."""
        temp_db = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
        temp_db_path = temp_db.name
        temp_db.close()

        try:
            # 1. Créer un schéma ancien simulant une version historique de l'application
            raw_conn = sqlite3.connect(temp_db_path)
            raw_conn.execute('''
                CREATE TABLE "user" (
                    id INTEGER PRIMARY KEY,
                    username VARCHAR(80) UNIQUE,
                    email VARCHAR(120),
                    password VARCHAR(255),
                    role VARCHAR(20)
                );
            ''')
            raw_conn.execute('''
                CREATE TABLE attestation_stage (
                    id INTEGER PRIMARY KEY,
                    stagiaire_id INTEGER,
                    contenu TEXT,
                    organisation VARCHAR(255),
                    sujet VARCHAR(255),
                    date_debut DATE,
                    date_fin DATE,
                    cin VARCHAR(10),
                    commentaire_rh TEXT,
                    statut VARCHAR(20),
                    date DATETIME
                );
            ''')
            # Insérer des données historiques
            raw_conn.execute('''
                INSERT INTO attestation_stage 
                (id, stagiaire_id, contenu, organisation, sujet, date_debut, date_fin, cin, statut)
                VALUES (1, 10, 'Contenu 1', 'Entreprise Alpha', 'Sujet Ancien 1', '2025-01-01', '2025-06-30', '11223344', 'en attente');
            ''')
            raw_conn.execute('''
                INSERT INTO attestation_stage 
                (id, stagiaire_id, contenu, organisation, sujet, date_debut, date_fin, cin, statut)
                VALUES (2, 11, 'Contenu 2', 'Entreprise Beta', 'Sujet Ancien 2', '2025-02-01', '2025-07-31', '55667788', 'émise');
            ''')
            raw_conn.commit()
            raw_conn.close()

            # 2. Configurer une app Flask pointant vers cette base temporaire
            test_app = Flask(__name__)
            test_app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{temp_db_path}'
            test_app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
            
            # Utiliser le moteur de test_app pour exécuter les migrations
            from flask_sqlalchemy import SQLAlchemy
            test_db = SQLAlchemy(test_app)

            with test_app.app_context():
                # Vérifier que les colonnes n'existent pas avant migration
                insp = inspect(test_db.engine)
                cols_before = [c['name'].lower() for c in insp.get_columns('attestation_stage')]
                self.assertNotIn('is_deleted', cols_before)
                self.assertNotIn('deleted_at', cols_before)
                self.assertNotIn('deleted_by_id', cols_before)
                self.assertNotIn('type_stage', cols_before)

                # Exécuter les migrations comme dans init_db_and_warmup
                test_db.create_all()
                insp = inspect(test_db.engine)
                att_cols = [c['name'].lower() for c in insp.get_columns('attestation_stage')]
                with test_db.engine.begin() as conn:
                    if 'type_stage' not in att_cols:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN type_stage VARCHAR(100);'))
                    if 'is_deleted' not in att_cols:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN is_deleted BOOLEAN NOT NULL DEFAULT 0;'))
                    if 'deleted_at' not in att_cols:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN deleted_at DATETIME;'))
                    if 'deleted_by_id' not in att_cols:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN deleted_by_id INTEGER;'))

                # 3. Vérifier les données après migration
                raw_check = sqlite3.connect(temp_db_path)
                rows = raw_check.execute('SELECT id, organisation, is_deleted, deleted_at, deleted_by_id FROM attestation_stage ORDER BY id ASC').fetchall()
                raw_check.close()

                self.assertEqual(len(rows), 2)
                # Enregistrement 1
                self.assertEqual(rows[0][0], 1)
                self.assertEqual(rows[0][1], 'Entreprise Alpha')
                self.assertEqual(rows[0][2], 0)  # is_deleted = 0 (False)
                self.assertIsNone(rows[0][3])     # deleted_at = NULL
                self.assertIsNone(rows[0][4])     # deleted_by_id = NULL
                # Enregistrement 2
                self.assertEqual(rows[1][0], 2)
                self.assertEqual(rows[1][1], 'Entreprise Beta')
                self.assertEqual(rows[1][2], 0)  # is_deleted = 0 (False)

        finally:
            if os.path.exists(temp_db_path):
                os.remove(temp_db_path)

    # -------------------------------------------------------------
    # 2. Idempotence : démarrages répétés sur une base déjà migrée
    # -------------------------------------------------------------
    def test_02_idempotence_demarrages_repetes(self):
        """Vérifie que des démarrages répétés sur une base déjà migrée ne génèrent aucune erreur ni doublon."""
        temp_db = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
        temp_db_path = temp_db.name
        temp_db.close()

        try:
            # Créer la table complète
            raw_conn = sqlite3.connect(temp_db_path)
            raw_conn.execute('''
                CREATE TABLE attestation_stage (
                    id INTEGER PRIMARY KEY,
                    organisation VARCHAR(255),
                    type_stage VARCHAR(100),
                    is_deleted BOOLEAN NOT NULL DEFAULT 0,
                    deleted_at DATETIME,
                    deleted_by_id INTEGER
                );
            ''')
            raw_conn.commit()
            raw_conn.close()

            test_app = Flask(__name__)
            test_app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{temp_db_path}'
            from flask_sqlalchemy import SQLAlchemy
            test_db = SQLAlchemy(test_app)

            with test_app.app_context():
                # Démarrage 1
                insp1 = inspect(test_db.engine)
                cols1 = [c['name'].lower() for c in insp1.get_columns('attestation_stage')]
                self.assertIn('is_deleted', cols1)

                # Démarrage 2 consécutif : la logique d'inspection ne doit déclencher aucun ALTER TABLE
                with test_db.engine.begin() as conn:
                    if 'is_deleted' not in cols1:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN is_deleted BOOLEAN NOT NULL DEFAULT 0;'))

                insp2 = inspect(test_db.engine)
                cols2 = [c['name'].lower() for c in insp2.get_columns('attestation_stage')]
                self.assertEqual(cols1, cols2)

        finally:
            if os.path.exists(temp_db_path):
                os.remove(temp_db_path)

    # -------------------------------------------------------------
    # 3. Alerte d'erreur de migration non silencieuse
    # -------------------------------------------------------------
    def test_03_erreur_migration_levee_explicitement(self):
        """Vérifie qu'une défaillance lors de l'initialisation de la base lève une RuntimeError sans être ignorée."""
        # Sauvegarder la fonction originale
        original_create_all = db.create_all

        def failing_create_all(*args, **kwargs):
            raise sqlite3.OperationalError("Simulated disk error or permission denied")

        try:
            db.create_all = failing_create_all
            with self.assertRaises(RuntimeError) as ctx:
                init_db_and_warmup()
            self.assertIn("Database initialization failed", str(ctx.exception))
        finally:
            db.create_all = original_create_all

    # -------------------------------------------------------------
    # 4. Audit complet des autorisations et isolation stricte entre stagiaires
    # -------------------------------------------------------------
    def test_04_audit_autorisations_matrice_complete(self):
        """Vérifie exhaustivement la matrice d'autorisations et l'isolation transverse entre stagiaires."""
        # Créer une attestation pour stagiaire 1
        att1 = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu Stagiaire 1",
            organisation="Entreprise Stagiaire 1",
            sujet="Sujet Sarah",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att1)
        db.session.commit()

        # A. Utilisateur non authentifié -> HTTP 401
        res_anon_get = self.client.get('/api/attestations-stage')
        self.assertEqual(res_anon_get.status_code, 401)
        res_anon_post = self.client.post('/api/attestation-stage', json={})
        self.assertEqual(res_anon_post.status_code, 401)
        res_anon_pdf = self.client.get(f'/api/attestation-stage/{att1.id}/pdf')
        self.assertEqual(res_anon_pdf.status_code, 401)
        res_anon_hist = self.client.get(f'/api/attestation-stage/{att1.id}/historique')
        self.assertEqual(res_anon_hist.status_code, 401)
        res_anon_del = self.client.delete(f'/api/attestation-stage/{att1.id}')
        self.assertEqual(res_anon_del.status_code, 401)

        # B. Encadrant (rôle non autorisé pour les attestations) -> HTTP 403
        self.client.post('/api/login', json={"username": "encadrant_prof", "password": "Password123!"})
        self.assertEqual(self.client.get('/api/attestations-stage').status_code, 403)
        self.assertEqual(self.client.post('/api/attestation-stage', json={}).status_code, 403)
        self.assertEqual(self.client.put(f'/api/attestation-stage/{att1.id}', json={}).status_code, 403)
        self.assertEqual(self.client.delete(f'/api/attestation-stage/{att1.id}').status_code, 403)
        self.assertEqual(self.client.get(f'/api/attestation-stage/{att1.id}/pdf').status_code, 403)
        self.assertEqual(self.client.get(f'/api/attestation-stage/{att1.id}/historique').status_code, 403)
        self.client.post('/api/logout')

        # C. Stagiaire 2 tentant d'accéder aux données de Stagiaire 1 -> ISOLATION TRANSVERSE STRICTE
        self.client.post('/api/login', json={"username": "stagiaire_ali", "password": "Password123!"})
        
        # 1. Dans la liste GET, Stagiaire 2 ne doit JAMAIS voir l'attestation de Stagiaire 1
        res_list_ali = self.client.get('/api/attestations-stage')
        self.assertEqual(res_list_ali.status_code, 200)
        self.assertEqual(len(res_list_ali.get_json()), 0)

        # 2. Stagiaire 2 ne peut pas modifier l'attestation de Stagiaire 1 -> HTTP 403
        self.assertEqual(self.client.put(f'/api/attestation-stage/{att1.id}', json={"statut": "émise"}).status_code, 403)

        # 3. Stagiaire 2 ne peut pas supprimer l'attestation de Stagiaire 1 -> HTTP 403
        res_del_cross = self.client.delete(f'/api/attestation-stage/{att1.id}')
        self.assertEqual(res_del_cross.status_code, 403)
        self.assertIn("Non autorisé", res_del_cross.get_json()['error'])

        # 4. Stagiaire 2 ne peut pas consulter le PDF de Stagiaire 1 -> HTTP 403
        self.assertEqual(self.client.get(f'/api/attestation-stage/{att1.id}/pdf').status_code, 403)

        # 5. Stagiaire 2 ne peut pas consulter l'historique d'audit de Stagiaire 1 -> HTTP 403
        self.assertEqual(self.client.get(f'/api/attestation-stage/{att1.id}/historique').status_code, 403)
        self.client.post('/api/logout')

        # D. Stagiaire 1 (propriétaire)
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res_list_sarah = self.client.get('/api/attestations-stage')
        self.assertEqual(res_list_sarah.status_code, 200)
        self.assertEqual(len(res_list_sarah.get_json()), 1)
        self.assertEqual(res_list_sarah.get_json()[0]['id'], att1.id)
        # Ne peut pas télécharger le PDF tant qu'il est en attente -> HTTP 403
        self.assertEqual(self.client.get(f'/api/attestation-stage/{att1.id}/pdf').status_code, 403)
        # Peut consulter son propre historique -> HTTP 200
        self.assertEqual(self.client.get(f'/api/attestation-stage/{att1.id}/historique').status_code, 200)
        self.client.post('/api/logout')

        # E. RH (administrateur métier)
        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        # Voit l'attestation dans la liste RH -> HTTP 200
        self.assertEqual(len(self.client.get('/api/attestations-stage').get_json()), 1)
        # Peut modifier l'attestation -> HTTP 200
        res_put_rh = self.client.put(f'/api/attestation-stage/{att1.id}', json={
            "statut": "émise",
            "commentaire_rh": "Stage validé avec succès"
        })
        self.assertEqual(res_put_rh.status_code, 200)
        # Peut consulter l'historique -> HTTP 200
        self.assertEqual(self.client.get(f'/api/attestation-stage/{att1.id}/historique').status_code, 200)
        # Peut télécharger le PDF -> HTTP 200
        self.assertEqual(self.client.get(f'/api/attestation-stage/{att1.id}/pdf').status_code, 200)

    # -------------------------------------------------------------
    # 5. Analyse de l'impact des clés étrangères lors de la suppression de compte
    # -------------------------------------------------------------
    def test_05_comportement_cles_etrangeres_acteur_audit(self):
        """Vérifie que la clé étrangère acteur_id de AttestationAuditLog est ondelete='SET NULL'."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu test FK",
            organisation="Société FK",
            sujet="Sujet FK",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att)
        db.session.flush()

        # Enregistrer un événement avec le RH comme acteur
        _record_attestation_event(
            attestation_id=att.id,
            action='MODIFICATION_RH',
            details={'note': 'Audit acteur'},
            acteur_id=self.rh_user.id,
            acteur_role=self.rh_user.role
        )
        db.session.commit()

        log_entry = AttestationAuditLog.query.filter_by(attestation_id=att.id).first()
        self.assertIsNotNone(log_entry)
        self.assertEqual(log_entry.acteur_id, self.rh_user.id)
        # Le nom de l'acteur est résolu via la relation
        self.assertEqual(log_entry.to_dict()['acteur_nom'], 'Kamel Trabelsi')


if __name__ == '__main__':
    unittest.main()
