import os

# Establish test mode before importing application or test modules
os.environ["TESTING"] = "1"

import json
from datetime import date
from Tests.test_base import IsolatedDatabaseTestCase
from app import app, db, User, bcrypt, AttestationStage, RapportStage, Projet, AffectationStagiaireEncadrant, limiter

class TestRoleSpecificActions(IsolatedDatabaseTestCase):
    
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if limiter is not None:
            limiter.enabled = False
        
        # Nettoyage pré-test défensif dans la base isolée
        test_usernames = ["test_stagiaire_role", "test_encadrant_role", "test_rh_role", "test_admin_role"]
        User.query.filter(User.username.in_(test_usernames)).delete(synchronize_session=False)
        db.session.commit()
        pwd_hash = bcrypt.generate_password_hash("Password123!").decode('utf-8')
        
        # 1. Stagiaire
        cls.stagiaire = User(
            username="test_stagiaire_role",
            prenom="Amine",
            nom="Triki",
            email="amine.triki@ooredoo.tn",
            password=pwd_hash,
            role="stagiaire",
            type_stage="PFE",
            cin="07998877",
            phone="+216 98 777 666",
            adresse="Tunis",
            departement="IT",
            is_verified=True
        )
        # 2. Encadrant
        cls.encadrant = User(
            username="test_encadrant_role",
            prenom="Karim",
            nom="Dridi",
            email="karim.dridi@ooredoo.tn",
            password=pwd_hash,
            role="encadrant",
            cin="08887766",
            phone="+216 97 666 555",
            adresse="Ariana",
            departement="IT",
            fonction="Chef de projet",
            is_verified=True
        )
        # 3. RH
        cls.rh = User(
            username="test_rh_role",
            prenom="Sonia",
            nom="Ayari",
            email="sonia.ayari@ooredoo.tn",
            password=pwd_hash,
            role="RH",
            cin="09776655",
            phone="+216 96 555 444",
            adresse="Ben Arous",
            departement="RH",
            fonction="Responsable RH",
            is_verified=True
        )
        # 4. Admin
        cls.admin = User(
            username="test_admin_role",
            prenom="Super",
            nom="Admin",
            email="admin.role@ooredoo.tn",
            password=pwd_hash,
            role="admin",
            is_verified=True
        )
        
        db.session.add_all([cls.stagiaire, cls.encadrant, cls.rh, cls.admin])
        db.session.commit()
        
        cls.stagiaire_id = cls.stagiaire.id
        cls.encadrant_id = cls.encadrant.id
        cls.rh_id = cls.rh.id
        cls.admin_id = cls.admin.id

        # Affecter l'encadrant au stagiaire via la table d'affectation
        aff = AffectationStagiaireEncadrant(stagiaire_id=cls.stagiaire_id, encadrant_id=cls.encadrant_id)
        db.session.add(aff)
        
        # Créer un rapport de stage initial pour les tests de remarque
        rapport = RapportStage(
            stagiaire_id=cls.stagiaire_id,
            titre="Rapport de Stage PFE Ooredoo",
            pdf_path="pdfs/rapport_test.pdf",
            version=1
        )
        db.session.add(rapport)
        db.session.commit()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()

    # ============================================================
    # 1. TESTS SPÉCIFIQUES RÔLE : STAGIAIRE
    # ============================================================
    def test_01_stagiaire_consult_profile(self):
        """[STAGIAIRE] Consultation de son propre profil"""
        self.client.post('/api/login', json={"username": "test_stagiaire_role", "password": "Password123!"})
        res = self.client.get('/api/user')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()['user']
        self.assertEqual(data['role'], 'stagiaire')
        self.assertEqual(data['cin'], '07998877')

    def test_02_stagiaire_dossier_status(self):
        """[STAGIAIRE] Consultation du statut du dossier administratif"""
        self.client.post('/api/login', json={"username": "test_stagiaire_role", "password": "Password123!"})
        res = self.client.get(f'/api/user/{self.stagiaire_id}/dossier-status')
        self.assertEqual(res.status_code, 200)

    def test_03_stagiaire_demande_attestation(self):
        """[STAGIAIRE] Soumission d'une demande d'attestation de stage (Durée PFE = 6 mois)"""
        self.client.post('/api/login', json={"username": "test_stagiaire_role", "password": "Password123!"})
        payload = {
            "organisation": "Ooredoo Tunisia",
            "type_stage": "PFE",
            "sujet": "Développement Application Web",
            "date_debut": "2026-02-01",
            "date_fin": "2026-08-01",
            "cin": "07998877"
        }
        res = self.client.post('/api/attestation-stage', json=payload)
        self.assertIn(res.status_code, (200, 201), f"Erreur demande attestation: {res.get_data(as_text=True)}")

    def test_04_stagiaire_ask_chatbot(self):
        """[STAGIAIRE] Interaction avec le chatbot sur la FAQ stagiaire"""
        self.client.post('/api/login', json={"username": "test_stagiaire_role", "password": "Password123!"})
        res = self.client.post('/api/ask', json={
            "role": "stagiaire",
            "question": "Quels sont les documents à fournir pour la convention?"
        })
        self.assertEqual(res.status_code, 200)

    # ============================================================
    # 2. TESTS SPÉCIFIQUES RÔLE : ENCADRANT
    # ============================================================
    def test_05_encadrant_consult_profile(self):
        """[ENCADRANT] Consultation de son propre profil"""
        self.client.post('/api/login', json={"username": "test_encadrant_role", "password": "Password123!"})
        res = self.client.get('/api/user')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()['user']
        self.assertEqual(data['role'], 'encadrant')
        self.assertEqual(data['fonction'], 'Chef de projet')

    def test_06_encadrant_add_remarque_rapport(self):
        """[ENCADRANT] Évaluation / Ajout de remarques sur le rapport du stagiaire affecté"""
        self.client.post('/api/login', json={"username": "test_encadrant_role", "password": "Password123!"})
        payload = {
            "contenu": "Excellent travail sur la partie architecture microservices.",
            "version": 1
        }
        res = self.client.post(f'/api/rapport-stage/{self.stagiaire_id}/remarque', json=payload)
        self.assertIn(res.status_code, (200, 201), f"Erreur ajout remarque: {res.get_data(as_text=True)}")

    def test_07_encadrant_consult_remarques(self):
        """[ENCADRANT] Consultation de la liste des remarques d'un stagiaire"""
        self.client.post('/api/login', json={"username": "test_encadrant_role", "password": "Password123!"})
        res = self.client.get(f'/api/rapport-stage/{self.stagiaire_id}/remarques')
        self.assertEqual(res.status_code, 200)

    def test_08_encadrant_projets(self):
        """[ENCADRANT] Consultation et gestion des projets de stage"""
        self.client.post('/api/login', json={"username": "test_encadrant_role", "password": "Password123!"})
        res_get = self.client.get('/api/projets')
        self.assertEqual(res_get.status_code, 200)

    # ============================================================
    # 3. TESTS SPÉCIFIQUES RÔLE : RH
    # ============================================================
    def test_09_rh_consult_attestations(self):
        """[RH] Consultation de l'ensemble des demandes d'attestations de stage"""
        self.client.post('/api/login', json={"username": "test_rh_role", "password": "Password123!"})
        res = self.client.get('/api/attestations-stage')
        self.assertEqual(res.status_code, 200)

    def test_10_rh_stagiaires_disponibles(self):
        """[RH] Consultation des stagiaires disponibles pour affectation"""
        self.client.post('/api/login', json={"username": "test_rh_role", "password": "Password123!"})
        res = self.client.get('/api/stagiaires/disponibles')
        self.assertEqual(res.status_code, 200)

    def test_11_rh_validate_attestation(self):
        """[RH] Approbation / Validation d'une attestation de stage"""
        self.client.post('/api/login', json={"username": "test_rh_role", "password": "Password123!"})
        
        with app.app_context():
            attestation = AttestationStage.query.filter_by(stagiaire_id=self.stagiaire_id).first()
            att_id = attestation.id if attestation else None
            
        if att_id:
            res = self.client.put(f'/api/attestation-stage/{att_id}', json={"statut": "traitée"})
            self.assertEqual(res.status_code, 200)

    # ============================================================
    # 4. TESTS SPÉCIFIQUES RÔLE : ADMIN
    # ============================================================
    def test_12_admin_overview(self):
        """[ADMIN] Vue d'ensemble du tableau de bord d'administration"""
        self.client.post('/api/login', json={"username": "test_admin_role", "password": "Password123!"})
        res = self.client.get('/api/admin/overview')
        self.assertEqual(res.status_code, 200)

    def test_13_admin_missing_rapports(self):
        """[ADMIN] Consultation de la liste des rapports de stage manquants"""
        self.client.post('/api/login', json={"username": "test_admin_role", "password": "Password123!"})
        res = self.client.get('/api/admin/missing-rapports')
        self.assertEqual(res.status_code, 200)

    def test_14_admin_change_user_role(self):
        """[ADMIN] Modification du rôle d'un utilisateur par l'Admin"""
        self.client.post('/api/login', json={"username": "test_admin_role", "password": "Password123!"})
        res = self.client.put(f'/api/admin/users/{self.stagiaire_id}/role', json={"role": "stagiaire"})
        self.assertEqual(res.status_code, 200)

    def test_15_admin_create_rh_user_success(self):
        """[ADMIN] Création réussie d'un compte RH via POST /api/admin/users avec département et fonction"""
        self.client.post('/api/login', json={"username": "test_admin_role", "password": "Password123!"})
        payload = {
            "username": "rh_nouveau",
            "prenom": "Ines",
            "nom": "Ben Mahmoud",
            "email": "ines.benmahmoud@esprit.tn",
            "password": "Password123!",
            "role": "RH",
            "departement": "RH",
            "fonction": "Responsable Recrutement",
            "cin": "08123456",
            "phone": "+216 22 111 222",
            "adresse": "Tunis"
        }
        res = self.client.post('/api/admin/users', json=payload)
        self.assertEqual(res.status_code, 201)
        data = res.get_json() or {}
        self.assertEqual(data.get('message'), 'Compte créé')

        with app.app_context():
            u = User.query.filter_by(username="rh_nouveau").first()
            self.assertIsNotNone(u)
            self.assertEqual(u.role, "RH")
            self.assertEqual(u.departement, "RH")
            self.assertEqual(u.fonction, "Responsable Recrutement")

    def test_16_admin_create_stagiaire_user_success(self):
        """[ADMIN] Création réussie d'un stagiaire via POST /api/admin/users"""
        self.client.post('/api/login', json={"username": "test_admin_role", "password": "Password123!"})
        payload = {
            "username": "stagiaire_nouveau",
            "prenom": "Sami",
            "nom": "Khemir",
            "email": "sami.khemir@esprit.tn",
            "password": "Password123!",
            "role": "stagiaire",
            "type_stage": "Stage PFE",
            "cin": "09876543",
            "phone": "+216 20 333 444",
            "adresse": "Ariana"
        }
        res = self.client.post('/api/admin/users', json=payload)
        self.assertEqual(res.status_code, 201)

        with app.app_context():
            u = User.query.filter_by(username="stagiaire_nouveau").first()
            self.assertIsNotNone(u)
            self.assertEqual(u.role, "stagiaire")
            self.assertEqual(u.type_stage, "Stage PFE")
            self.assertEqual(u.fonction, "Stagiaire")

    def test_17_admin_create_user_unauthorized_and_forbidden(self):
        """[ADMIN] Refus de création d'utilisateur si non authentifié ou rôle non-admin"""
        payload = {
            "username": "rh_hack",
            "prenom": "Hack",
            "nom": "User",
            "email": "rh.hack@esprit.tn",
            "password": "Password123!",
            "role": "RH",
            "departement": "RH",
            "fonction": "Manager"
        }
        # 1. Non authentifié -> 401 ou 403
        self.client.post('/api/logout')
        res_unauth = self.client.post('/api/admin/users', json=payload)
        self.assertIn(res_unauth.status_code, (401, 403))

        # 2. Utilisateur non-admin (stagiaire) -> 403
        self.client.post('/api/login', json={"username": "test_stagiaire_role", "password": "Password123!"})
        res_forbidden = self.client.post('/api/admin/users', json=payload)
        self.assertEqual(res_forbidden.status_code, 403)

        # 3. Utilisateur non-admin (RH) -> 403
        self.client.post('/api/login', json={"username": "test_rh_role", "password": "Password123!"})
        res_rh_forbidden = self.client.post('/api/admin/users', json=payload)
        self.assertEqual(res_rh_forbidden.status_code, 403)

    def test_18_verify_admin_rh_route_not_allowed(self):
        """[ADMIN] Confirme que POST /api/admin/rh retourne 405 Method Not Allowed"""
        self.client.post('/api/login', json={"username": "test_admin_role", "password": "Password123!"})
        res = self.client.post('/api/admin/rh', json={"username": "dummy"})
        self.assertEqual(res.status_code, 405)

if __name__ == "__main__":
    unittest.main()
