import os

# Establish test mode before importing application or test modules
os.environ["TESTING"] = "1"

import json
from Tests.test_base import IsolatedDatabaseTestCase
from app import app, db, User, bcrypt, limiter

class TestE2EFullFlow(IsolatedDatabaseTestCase):
    
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if limiter is not None:
            limiter.enabled = False
        
        # Nettoyage pré-test défensif dans la base isolée
        test_usernames = [
            "e2e_stagiaire", "e2e_encadrant", "e2e_rh", "e2e_admin", "e2e_admin_created",
            "e2e_invalid_role", "e2e_admin_pub", "otp_encadrant", "otp_notype",
            "otp_badtype", "otp_incomplete", "otp_valid_stagiaire"
        ]
        User.query.filter(User.username.in_(test_usernames)).delete(synchronize_session=False)
        db.session.commit()
        
        # Création d'un administrateur système pour les tests d'admin
        admin_pwd = bcrypt.generate_password_hash("AdminPass123!").decode('utf-8')
        admin_user = User(
            username="e2e_admin",
            prenom="Admin",
            nom="System",
            email="admin.e2e@ooredoo.tn",
            password=admin_pwd,
            role="admin",
            is_verified=True
        )
        db.session.add(admin_user)
        db.session.commit()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()

    def test_01_registration_stagiaire(self):
        """Test Inscription d'un Stagiaire avec tous ses champs (CIN, Phone, Adresse, Type Stage)"""
        # A. Inscription valide avec type_stage autorisé
        payload = {
            "username": "e2e_stagiaire",
            "prenom": "Youssef",
            "nom": "Ben Salah",
            "email": "e2e.stagiaire@ooredoo.tn",
            "password": "Password123!",
            "role": "stagiaire",
            "type_stage": "PFE",
            "cin": "07112233",
            "phone": "+216 98 111 222",
            "adresse": "Tunis Lac 2",
            "departement": "IT",
            "fonction": "Stagiaire PFE"
        }
        res = self.client.post('/api/register', json=payload)
        self.assertEqual(res.status_code, 201, f"Échec inscription Stagiaire: {res.get_data(as_text=True)}")

        # B. Rejet si type_stage manquant
        bad_payload_notype = dict(payload, username="e2e_stagiaire_notype", email="notype@ooredoo.tn", type_stage="")
        res_notype = self.client.post('/api/register', json=bad_payload_notype)
        self.assertEqual(res_notype.status_code, 400)

        # C. Rejet si type_stage non reconnu
        bad_payload_badtype = dict(payload, username="e2e_stagiaire_badtype", email="badtype@ooredoo.tn", type_stage="Stage Inconnu")
        res_badtype = self.client.post('/api/register', json=bad_payload_badtype)
        self.assertEqual(res_badtype.status_code, 400)

    def test_02_registration_encadrant(self):
        """Test Inscription d'un Encadrant : refus public (403), refus rôle invalide (400) et succès administratif légitime"""
        payload = {
            "username": "e2e_encadrant",
            "prenom": "Sami",
            "nom": "Gharbi",
            "email": "e2e.encadrant@ooredoo.tn",
            "password": "Password123!",
            "role": "encadrant",
            "cin": "08223344",
            "phone": "+216 97 333 444",
            "adresse": "Ariana Center",
            "departement": "Télécommunication",
            "fonction": "Ingénieur Télécom"
        }
        # 1. Refus de l'inscription publique d'un encadrant (403 Forbidden)
        res = self.client.post('/api/register', json=payload)
        self.assertEqual(res.status_code, 403, f"L'inscription publique encadrant doit être rejetée (403): {res.get_data(as_text=True)}")
        data_err = res.get_json() or {}
        self.assertIn("Création non autorisée", data_err.get("error", ""))

        # 2. Vérification qu'aucun compte n'a été créé après la tentative refusée
        with app.app_context():
            self.assertIsNone(User.query.filter_by(username="e2e_encadrant").first())

        # 3. Refus des rôles arbitraires (400 Bad Request)
        invalid_payload = dict(payload, username="e2e_invalid_role", role="inconnu")
        res_invalid = self.client.post('/api/register', json=invalid_payload)
        self.assertEqual(res_invalid.status_code, 400)

        # 4. Création administrative légitime de l'encadrant via la route d'administration existante
        self.client.post('/api/login', json={"username": "e2e_admin", "password": "AdminPass123!"})
        res_admin = self.client.post('/api/admin/users', json=payload)
        self.assertIn(res_admin.status_code, (200, 201), f"Échec création administrative encadrant: {res_admin.get_data(as_text=True)}")
        self.client.post('/api/logout')

        with app.app_context():
            enc_user = User.query.filter_by(username="e2e_encadrant").first()
            self.assertIsNotNone(enc_user)
            self.assertEqual(enc_user.role, "encadrant")

    def test_03_registration_rh(self):
        """Test Inscription d'un RH : refus public (403), refus admin public (403) et succès administratif légitime"""
        payload = {
            "username": "e2e_rh",
            "prenom": "Leila",
            "nom": "Trabelsi",
            "email": "e2e.rh@ooredoo.tn",
            "password": "Password123!",
            "role": "RH",
            "cin": "09334455",
            "phone": "+216 96 555 666",
            "adresse": "Ben Arous",
            "departement": "RH",
            "fonction": "Responsable Recrutement"
        }
        # 1. Refus de l'inscription publique d'un rôle RH (403 Forbidden)
        res = self.client.post('/api/register', json=payload)
        self.assertEqual(res.status_code, 403, f"L'inscription publique RH doit être rejetée (403): {res.get_data(as_text=True)}")
        data_err = res.get_json() or {}
        self.assertIn("Création non autorisée", data_err.get("error", ""))

        # 2. Refus de l'inscription publique d'un rôle admin (403 Forbidden)
        admin_payload = dict(payload, username="e2e_admin_pub", role="admin")
        res_admin_pub = self.client.post('/api/register', json=admin_payload)
        self.assertEqual(res_admin_pub.status_code, 403)

        # 3. Vérification qu'aucun compte n'a été créé après ces tentatives
        with app.app_context():
            self.assertIsNone(User.query.filter_by(username="e2e_rh").first())
            self.assertIsNone(User.query.filter_by(username="e2e_admin_pub").first())

        # 4. Création administrative légitime du compte RH via la route d'administration existante
        self.client.post('/api/login', json={"username": "e2e_admin", "password": "AdminPass123!"})
        res_admin = self.client.post('/api/admin/users', json=payload)
        self.assertIn(res_admin.status_code, (200, 201), f"Échec création administrative RH: {res_admin.get_data(as_text=True)}")
        self.client.post('/api/logout')

        with app.app_context():
            rh_user = User.query.filter_by(username="e2e_rh").first()
            self.assertIsNotNone(rh_user)
            self.assertEqual(rh_user.role, "RH")

    def test_03b_otp_registration_security(self):
        """Test du parcours d'inscription OTP: refus encadrant, validation type_stage et rôle stagiaire garanti"""
        from app import PhoneVerification
        from datetime import datetime, timedelta

        # A. Tentative /api/register/init avec rôle encadrant -> refusé (400)
        res_init_enc = self.client.post('/api/register/init', json={
            "username": "otp_encadrant",
            "prenom": "Ali",
            "nom": "Ben Ali",
            "email": "otp.encadrant@ooredoo.tn",
            "password": "Password123!",
            "role": "encadrant",
            "cin": "07445566",
            "phone": "+216 95 123 456"
        })
        self.assertEqual(res_init_enc.status_code, 400)
        self.assertTrue(any("ne peut pas être attribué" in e for e in res_init_enc.get_json().get("errors", [])))

        # B. Tentative /api/register/init stagiaire sans type_stage -> refusé (400)
        res_init_notype = self.client.post('/api/register/init', json={
            "username": "otp_notype",
            "prenom": "Ali",
            "nom": "Ben Ali",
            "email": "otp.notype@ooredoo.tn",
            "password": "Password123!",
            "role": "stagiaire",
            "type_stage": "",
            "cin": "07445567",
            "phone": "+216 95 123 457"
        })
        self.assertEqual(res_init_notype.status_code, 400)

        # C. Rejet si finalisation OTP avec type_stage manquant
        with app.app_context():
            verif_incompl = PhoneVerification(
                phone="+21695123499",
                code="654321",
                username="otp_incomplete",
                prenom="Test",
                nom="Incomplet",
                email="otp.incomplete@ooredoo.tn",
                cin="07445599",
                password="hashed_dummy_pwd",
                type_stage=None,
                expires_at=datetime.utcnow() + timedelta(minutes=10)
            )
            db.session.add(verif_incompl)
            db.session.commit()
            incompl_id = verif_incompl.id

        res_verify_incompl = self.client.post('/api/register/verify', json={
            "verification_id": incompl_id,
            "code": "654321"
        })
        self.assertEqual(res_verify_incompl.status_code, 400)
        with app.app_context():
            self.assertIsNone(User.query.filter_by(username="otp_incomplete").first())

        # D. Finalisation OTP valide : garantit que le compte créé a strictement le rôle 'stagiaire'
        with app.app_context():
            verif_ok = PhoneVerification(
                phone="+21695123488",
                code="112233",
                username="otp_valid_stagiaire",
                prenom="Farah",
                nom="Mejri",
                email="farah.mejri@ooredoo.tn",
                cin="07445588",
                password="hashed_dummy_pwd",
                type_stage="Stage été",
                expires_at=datetime.utcnow() + timedelta(minutes=10)
            )
            db.session.add(verif_ok)
            db.session.commit()
            valid_id = verif_ok.id

        res_verify_ok = self.client.post('/api/register/verify', json={
            "verification_id": valid_id,
            "code": "112233"
        })
        self.assertEqual(res_verify_ok.status_code, 200)
        with app.app_context():
            created_user = User.query.filter_by(username="otp_valid_stagiaire").first()
            self.assertIsNotNone(created_user)
            self.assertEqual(created_user.role, "stagiaire")
            self.assertEqual(created_user.type_stage, "Stage été")
            self.assertEqual(created_user.fonction, "Stagiaire")

    def test_04_login_and_profile_stagiaire(self):
        """Test Login Stagiaire et vérification des informations du profil"""
        res_login = self.client.post('/api/login', json={
            "username": "e2e_stagiaire",
            "password": "Password123!"
        })
        self.assertEqual(res_login.status_code, 200, f"Échec connexion Stagiaire: {res_login.get_data(as_text=True)}")
        
        res_prof = self.client.get('/api/user')
        self.assertEqual(res_prof.status_code, 200)
        data = res_prof.get_json()
        self.assertTrue(data.get("authenticated"))
        user = data["user"]
        
        self.assertEqual(user["username"], "e2e_stagiaire")
        self.assertEqual(user["role"], "stagiaire")
        self.assertEqual(user["cin"], "07112233")
        self.assertEqual(user["phone"], "+216 98 111 222")
        self.assertEqual(user["adresse"], "Tunis Lac 2")
        self.assertEqual(user["type_stage"], "PFE")

    def test_05_login_and_profile_encadrant(self):
        """Test Login Encadrant et vérification des informations du profil"""
        res_login = self.client.post('/api/login', json={
            "username": "e2e_encadrant",
            "password": "Password123!"
        })
        self.assertEqual(res_login.status_code, 200)
        
        res_prof = self.client.get('/api/user')
        self.assertEqual(res_prof.status_code, 200)
        data = res_prof.get_json()
        self.assertTrue(data.get("authenticated"))
        user = data["user"]
        
        self.assertEqual(user["username"], "e2e_encadrant")
        self.assertEqual(user["role"], "encadrant")
        self.assertEqual(user["cin"], "08223344")
        self.assertEqual(user["phone"], "+216 97 333 444")
        self.assertEqual(user["adresse"], "Ariana Center")
        self.assertEqual(user["departement"], "Télécommunication")

    def test_06_login_and_profile_rh(self):
        """Test Login RH et vérification des informations du profil"""
        res_login = self.client.post('/api/login', json={
            "username": "e2e_rh",
            "password": "Password123!"
        })
        self.assertEqual(res_login.status_code, 200)
        
        res_prof = self.client.get('/api/user')
        self.assertEqual(res_prof.status_code, 200)
        data = res_prof.get_json()
        self.assertTrue(data.get("authenticated"))
        user = data["user"]
        
        self.assertEqual(user["username"], "e2e_rh")
        self.assertEqual(user["role"], "RH")
        self.assertEqual(user["cin"], "09334455")
        self.assertEqual(user["phone"], "+216 96 555 666")
        self.assertEqual(user["adresse"], "Ben Arous")
        self.assertEqual(user["departement"], "RH")

    def test_07_chatbot_interaction_all_roles(self):
        """Test de l'assistant IA / Chatbot pour les 3 rôles avec identités authentifiées"""
        roles_users = [
            ("e2e_stagiaire", "stagiaire", "Quelles sont les étapes pour valider mon rapport de stage?"),
            ("e2e_encadrant", "encadrant", "Comment évaluer les compétences d'un stagiaire?"),
            ("e2e_rh", "RH", "Quel est le quota de stagiaires autorisés par département?")
        ]
        
        for username, role, q in roles_users:
            login_res = self.client.post('/api/login', json={"username": username, "password": "Password123!"})
            self.assertEqual(login_res.status_code, 200, f"Échec login pour {username}")
            res = self.client.post('/api/ask', json={
                "role": role,
                "question": q
            })
            self.assertEqual(res.status_code, 200, f"Erreur Chatbot pour {role}: {res.get_data(as_text=True)}")
            data = res.get_json()
            self.assertIn("response", data, f"Champ 'response' manquant pour rôle {role}")

    def test_08_admin_user_creation_and_management(self):
        """Test d'administration: Création d'un utilisateur par l'Admin avec CIN, Phone, Adresse"""
        # Connexion préalable en tant qu'admin
        res_login = self.client.post('/api/login', json={
            "username": "e2e_admin",
            "password": "AdminPass123!"
        })
        self.assertEqual(res_login.status_code, 200)
        
        payload = {
            "username": "e2e_admin_created",
            "prenom": "Salma",
            "nom": "Karray",
            "email": "e2e.admincreated@ooredoo.tn",
            "password": "AdminPassword123!",
            "role": "stagiaire",
            "type_stage": "Stage été",
            "cin": "01010101",
            "phone": "+216 22 111 000",
            "adresse": "Sousse Ville",
            "departement": "Marketing",
            "fonction": "Stagiaire Marketing"
        }
        res_create = self.client.post('/api/admin/users', json=payload)
        self.assertIn(res_create.status_code, (200, 201), f"Échec création Admin: {res_create.get_data(as_text=True)}")
        
        with app.app_context():
            db_user = User.query.filter_by(username="e2e_admin_created").first()
            self.assertIsNotNone(db_user)
            self.assertEqual(db_user.cin, "01010101")
            self.assertEqual(db_user.phone, "+216 22 111 000")
            self.assertEqual(db_user.adresse, "Sousse Ville")
            self.assertEqual(db_user.departement, "Marketing")

    def test_09_admin_edit_user_profile(self):
        """Test de modification d'un profil utilisateur par l'Admin"""
        # Connexion préalable en tant qu'admin
        res_login = self.client.post('/api/login', json={
            "username": "e2e_admin",
            "password": "AdminPass123!"
        })
        self.assertEqual(res_login.status_code, 200)

        with app.app_context():
            db_user = User.query.filter_by(username="e2e_admin_created").first()
            self.assertIsNotNone(db_user)
            user_id = db_user.id
            
        update_payload = {
            "prenom": "Salma Modifiée",
            "nom": "Karray Modifiée",
            "email": "e2e.admincreated@ooredoo.tn",
            "role": "stagiaire",
            "type_stage": "Stage technicien",
            "cin": "01019999",
            "phone": "+216 22 999 888",
            "adresse": "Sousse Corniche",
            "departement": "IT",
            "fonction": "Stagiaire IT"
        }
        
        res_update = self.client.put(f'/api/users/{user_id}', json=update_payload)
        self.assertEqual(res_update.status_code, 200, f"Échec modification utilisateur: {res_update.get_data(as_text=True)}")
        
        with app.app_context():
            updated_user = db.session.get(User, user_id)
            self.assertEqual(updated_user.prenom, "Salma Modifiée")
            self.assertEqual(updated_user.cin, "01019999")
            self.assertEqual(updated_user.phone, "+216 22 999 888")
            self.assertEqual(updated_user.adresse, "Sousse Corniche")

if __name__ == "__main__":
    unittest.main()
