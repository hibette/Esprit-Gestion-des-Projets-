import os
os.environ["TESTING"] = "1"

import io
from datetime import datetime, timedelta
from app import (
    app, db, mail, bcrypt, serializer,
    User, PhoneVerification, PasswordChangeVerification,
    AffectationStagiaireEncadrant, RapportStage,
    send_verification_email,
    _send_welcome_email,
    _send_self_registration_email,
    _send_affectation_email,
    _send_remarque_email,
    _notify_rh_dossier_numérique,
    _send_profile_update_email,
    send_password_change_email,
)
from Tests.test_base import IsolatedDatabaseTestCase

class TestEspritFunctionalEmails(IsolatedDatabaseTestCase):
    """
    Tests fonctionnels ciblés sur les e-mails après la migration ESPRIT.
    Capture l'ensemble des e-mails émis via outbox (Flask-Mail) sans envoi réseau réel.
    """

    def setUp(self):
        super().setUp()
        self.client = app.test_client()

    def tearDown(self):
        db.session.rollback()
        super().tearDown()

    def test_01_mail_suppress_send_active(self):
        """Vérifie que le mode TESTING interdit formellement l'envoi d'e-mails réels."""
        self.assertTrue(app.config.get('TESTING'))
        self.assertTrue(app.config.get('MAIL_SUPPRESS_SEND'))

    def test_02_send_verification_email_otp(self):
        """Vérifie l'e-mail d'OTP pour l'inscription (sujet, variables, identité ESPRIT)."""
        with mail.record_messages() as outbox:
            sent = send_verification_email("etudiant.test@esprit.tn", "456789", prenom="Farah", nom="Mejri")
            self.assertTrue(sent)
            self.assertEqual(len(outbox), 1)

            msg = outbox[0]
            self.assertEqual(msg.subject, "🔐 Code de vérification — ESPRIT Gestion des stages")
            self.assertIn("etudiant.test@esprit.tn", msg.recipients)
            # Vérification du contenu textuel et HTML
            self.assertIn("456789", msg.body)
            self.assertIn("ESPRIT — Gestion des stages", msg.body)
            self.assertIn("Le Service des stages — ESPRIT", msg.body)
            self.assertIn("ESPRIT", msg.html)
            self.assertIn("Gestion des stages", msg.html)
            self.assertIn("ESPRIT — Gestion des stages", msg.html)
            # Absence stricte d'Ooredoo et d'adresses inventées
            self.assertNotIn("Ooredoo", msg.body)
            self.assertNotIn("Ooredoo", msg.html)
            self.assertNotIn("Avenue Hedi Nouira", msg.html)

    def test_03_send_welcome_email(self):
        """Vérifie l'e-mail de bienvenue après création administrative."""
        with mail.record_messages() as outbox:
            _send_welcome_email("enseignant1", "enseignant1@esprit.tn", "TempPass#2026", "encadrant")
            self.assertEqual(len(outbox), 1)

            msg = outbox[0]
            self.assertEqual(msg.subject, "Bienvenue sur la plateforme ESPRIT — Gestion des stages — Votre compte Encadrant")
            self.assertIn("enseignant1@esprit.tn", msg.recipients)
            self.assertIn("enseignant1", msg.body)
            self.assertIn("Le Service des stages — ESPRIT", msg.body)
            self.assertNotIn("Ooredoo", msg.body)

    def test_04_send_self_registration_email_stagiaire(self):
        """Vérifie l'e-mail de bienvenue après auto-inscription d'un stagiaire."""
        with mail.record_messages() as outbox:
            sent = _send_self_registration_email("etudiant_inscrit", "etudiant.inscrit@esprit.tn", "stagiaire")
            self.assertTrue(sent)
            self.assertEqual(len(outbox), 1)

            msg = outbox[0]
            self.assertEqual(msg.subject, "🎉 Bienvenue dans votre espace Stagiaire — ESPRIT")
            self.assertIn("etudiant.inscrit@esprit.tn", msg.recipients)
            self.assertIn("<h2>ESPRIT</h2>", msg.html)
            self.assertIn("ESPRIT — Gestion des stages", msg.html)
            self.assertNotIn("Ooredoo", msg.html)

    def test_05_send_affectation_emails_stagiaire_and_encadrant(self):
        """Vérifie la double notification d'affectation stagiaire-encadrant."""
        stagiaire = User(
            username="stagiaire_aff_test",
            email="stagiaire.aff.test@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        encadrant = User(
            username="encadrant_aff_test",
            email="encadrant.aff.test@esprit.tn",
            role="encadrant",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        db.session.add_all([stagiaire, encadrant])
        db.session.commit()

        with mail.record_messages() as outbox:
            _send_affectation_email(stagiaire.id, encadrant.id)
            self.assertEqual(len(outbox), 2)

            msg_stagiaire = outbox[0]
            self.assertEqual(msg_stagiaire.subject, "📋 Affectation à un encadrant — ESPRIT Gestion des stages")
            self.assertIn("stagiaire.aff.test@esprit.tn", msg_stagiaire.recipients)
            self.assertIn("pour le suivi de votre stage", msg_stagiaire.body)
            self.assertIn("encadrant_aff_test", msg_stagiaire.body)
            self.assertIn("encadrant.aff.test@esprit.tn", msg_stagiaire.body)
            self.assertIn("Le Service des stages — ESPRIT", msg_stagiaire.body)
            self.assertNotIn("Ooredoo", msg_stagiaire.body)

            msg_encadrant = outbox[1]
            self.assertEqual(msg_encadrant.subject, "📋 Nouveau stagiaire affecté — ESPRIT Gestion des stages")
            self.assertIn("encadrant.aff.test@esprit.tn", msg_encadrant.recipients)
            self.assertIn("pour le suivi de son stage", msg_encadrant.body)
            self.assertIn("stagiaire_aff_test", msg_encadrant.body)
            self.assertIn("stagiaire.aff.test@esprit.tn", msg_encadrant.body)
            self.assertIn("Le Service des stages — ESPRIT", msg_encadrant.body)
            self.assertNotIn("Ooredoo", msg_encadrant.body)

    def test_06_send_remarque_emails(self):
        """Vérifie les notifications de remarque sur un rapport dans les deux sens."""
        stagiaire = User.query.filter_by(username="stagiaire_aff_test").first()
        encadrant = User.query.filter_by(username="encadrant_aff_test").first()

        # Remarque de l'encadrant vers le stagiaire
        with mail.record_messages() as outbox:
            _send_remarque_email(stagiaire.id, encadrant.id, "Mettre à jour la section architecture", "encadrant", 1)
            self.assertEqual(len(outbox), 1)
            msg = outbox[0]
            self.assertEqual(msg.subject, "📝 Nouvelle remarque sur votre rapport de stage — ESPRIT")
            self.assertIn(stagiaire.email, msg.recipients)
            self.assertIn("Version 1", msg.body)
            self.assertIn("Mettre à jour la section architecture", msg.body)
            self.assertIn("ESPRIT — Gestion des stages", msg.body)
            self.assertNotIn("Ooredoo", msg.body)

        # Réponse du stagiaire vers l'encadrant
        with mail.record_messages() as outbox:
            _send_remarque_email(stagiaire.id, encadrant.id, "Architecture mise à jour", "stagiaire", 1)
            self.assertEqual(len(outbox), 1)
            msg = outbox[0]
            self.assertEqual(msg.subject, "📝 Nouvelle réponse de votre stagiaire — ESPRIT Gestion des stages")
            self.assertIn(encadrant.email, msg.recipients)
            self.assertIn("Version 1", msg.body)
            self.assertIn("Architecture mise à jour", msg.body)
            self.assertIn("ESPRIT — Gestion des stages", msg.body)
            self.assertNotIn("Ooredoo", msg.body)

    def test_07_notify_rh_dossier_numerique(self):
        """Vérifie la notification envoyée aux RH lors du dépôt d'un dossier numérique."""
        rh1 = User(
            username="rh_officer1",
            email="rh1.test@esprit.tn",
            role="RH",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        rh2 = User(
            username="rh_officer2",
            email="rh2.test@esprit.tn",
            role="RH",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        db.session.add_all([rh1, rh2])
        db.session.commit()

        stagiaire = User.query.filter_by(username="stagiaire_aff_test").first()

        with mail.record_messages() as outbox:
            _notify_rh_dossier_numérique(stagiaire.id)
            self.assertEqual(len(outbox), 2)
            for msg in outbox:
                self.assertEqual(msg.subject, f"📁 Dossier numérique déposé — {stagiaire.username} — ESPRIT Gestion des stages")
                self.assertIn("Le Service des stages — ESPRIT", msg.body)
                self.assertNotIn("Ooredoo", msg.body)

    def test_08_send_profile_update_notification(self):
        """Vérifie la notification de modification de profil."""
        stagiaire = User.query.filter_by(username="stagiaire_aff_test").first()
        changes = {
            "departement": ("Informatique", "Télécommunications"),
            "password": ("old", "new")
        }

        with mail.record_messages() as outbox:
            sent = _send_profile_update_email(stagiaire, changes, "admin_user", "admin")
            self.assertTrue(sent)
            self.assertEqual(len(outbox), 1)

            msg = outbox[0]
            self.assertEqual(msg.subject, "📝 Notification de modification de profil — ESPRIT Gestion des stages")
            self.assertIn(stagiaire.email, msg.recipients)
            self.assertIn("<h2>ESPRIT</h2>", msg.html)
            self.assertIn("ESPRIT — Gestion des stages", msg.html)
            self.assertIn("Le Service des stages — ESPRIT", msg.body)
            self.assertNotIn("Ooredoo", msg.body)
            self.assertNotIn("Ooredoo", msg.html)

    def test_09_http_change_password_direct_email(self):
        """Vérifie l'e-mail de confirmation émis par POST /api/change-password."""
        user = User(
            username="pwd_direct_user",
            email="pwd.direct@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("OldPassword123!").decode('utf-8')
        )
        db.session.add(user)
        db.session.commit()

        # Login
        self.client.post('/api/login', json={"username": "pwd_direct_user", "password": "OldPassword123!"})

        with mail.record_messages() as outbox:
            resp = self.client.post('/api/change-password', json={
                "new_password": "NewSecurePassword456!",
                "confirm_password": "NewSecurePassword456!"
            })
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(len(outbox), 1)

            msg = outbox[0]
            self.assertEqual(msg.subject, "Confirmation de changement de mot de passe — ESPRIT Gestion des stages")
            self.assertIn("pwd.direct@esprit.tn", msg.recipients)
            self.assertIn("Le Service des stages — ESPRIT", msg.body)
            self.assertNotIn("Ooredoo", msg.body)

    def test_10_http_change_password_otp_flow(self):
        """Vérifie les e-mails émis lors du flux 2FA de changement de mot de passe."""
        user = User(
            username="pwd_otp_user",
            email="pwd.otp@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("CurrentPassword123!").decode('utf-8')
        )
        db.session.add(user)
        db.session.commit()

        # Login
        self.client.post('/api/login', json={"username": "pwd_otp_user", "password": "CurrentPassword123!"})

        # Étape 1: Init OTP
        with mail.record_messages() as outbox:
            resp = self.client.post('/api/change-password/init', json={
                "old_password": "CurrentPassword123!",
                "new_password": "NewOtpPassword789!",
                "confirm_password": "NewOtpPassword789!"
            })
            self.assertEqual(resp.status_code, 200)
            verif_id = resp.get_json().get('verification_id')
            self.assertIsNotNone(verif_id)
            self.assertEqual(len(outbox), 1)

            msg_step1 = outbox[0]
            self.assertEqual(msg_step1.subject, "🔐 Code de vérification — Changement de mot de passe — ESPRIT Gestion des stages")
            self.assertIn("pwd.otp@esprit.tn", msg_step1.recipients)
            self.assertIn("<h2 style=\"margin:0;\">ESPRIT</h2>", msg_step1.html)
            self.assertIn("ESPRIT — Gestion des stages", msg_step1.html)
            self.assertNotIn("Ooredoo", msg_step1.html)

        # Récupération sécurisée du code en base
        verif = db.session.get(PasswordChangeVerification, verif_id)
        self.assertIsNotNone(verif)

        # Étape 2: Verify OTP
        with mail.record_messages() as outbox:
            resp_verify = self.client.post('/api/change-password/verify', json={
                "verification_id": verif_id,
                "code": verif.code,
                "new_password": "NewOtpPassword789!"
            })
            self.assertEqual(resp_verify.status_code, 200)
            self.assertEqual(len(outbox), 1)

            msg_step2 = outbox[0]
            self.assertEqual(msg_step2.subject, "Confirmation de changement de mot de passe — ESPRIT Gestion des stages")
            self.assertIn("pwd.otp@esprit.tn", msg_step2.recipients)
            self.assertIn("<h2>ESPRIT</h2>", msg_step2.html)
            self.assertIn("Le Service des stages — ESPRIT", msg_step2.body)
            self.assertNotIn("Ooredoo", msg_step2.body)
            self.assertNotIn("Ooredoo", msg_step2.html)

    def test_11_http_forgot_and_reset_password_tokens(self):
        """Vérifie les e-mails lors de la réinitialisation de mot de passe par jeton."""
        user = User(
            username="forgot_pwd_user",
            email="forgot.pwd@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        db.session.add(user)
        db.session.commit()

        # En mode test avec capture outbox, configurer temporairement des identifiants mock pour passer la vérification SMTP
        orig_user = app.config.get('MAIL_USERNAME')
        orig_pass = app.config.get('MAIL_PASSWORD')
        app.config['MAIL_USERNAME'] = 'mock_smtp_user'
        app.config['MAIL_PASSWORD'] = 'mock_smtp_pass'

        try:
            # Demande de réinitialisation (forgot-password)
            with mail.record_messages() as outbox:
                resp = self.client.post('/api/forgot-password', json={"email": "forgot.pwd@esprit.tn"})
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(len(outbox), 1)

                msg_forgot = outbox[0]
                self.assertEqual(msg_forgot.subject, "Réinitialisation de vos identifiants — ESPRIT Gestion des stages")
                self.assertIn("forgot.pwd@esprit.tn", msg_forgot.recipients)
                self.assertIn("<h2 style=\"margin:0;\">ESPRIT</h2>", msg_forgot.html)
                self.assertIn("ESPRIT — Gestion des stages", msg_forgot.html)
                self.assertNotIn("Ooredoo", msg_forgot.html)
                self.assertNotIn("Ooredoo", msg_forgot.body)

            token = serializer.dumps(user.email, salt='password-reset-salt')
            with mail.record_messages() as outbox:
                resp_reset = self.client.post(f'/api/reset-password/{token}', json={
                    "password": "BrandNewPassword123!"
                })
                self.assertEqual(resp_reset.status_code, 200)
                self.assertEqual(len(outbox), 1)

                msg_confirm = outbox[0]
                self.assertEqual(msg_confirm.subject, "Confirmation de modification d'identifiants — ESPRIT Gestion des stages")
                self.assertIn("forgot.pwd@esprit.tn", msg_confirm.recipients)
                self.assertIn("Le Service des stages — ESPRIT", msg_confirm.body)
                self.assertNotIn("Ooredoo", msg_confirm.body)
        finally:
            app.config['MAIL_USERNAME'] = orig_user
            app.config['MAIL_PASSWORD'] = orig_pass

    def test_12_http_depot_rapport_notification(self):
        """Vérifie la notification envoyée à l'encadrant lors du dépôt d'un rapport de stage."""
        stagiaire = User(
            username="etudiant_rapporteur",
            email="etudiant.rapporteur@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        encadrant = User(
            username="encadrant_rapporteur",
            email="encadrant.rapporteur@esprit.tn",
            role="encadrant",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        db.session.add_all([stagiaire, encadrant])
        db.session.commit()

        # Affectation
        aff = AffectationStagiaireEncadrant(stagiaire_id=stagiaire.id, encadrant_id=encadrant.id)
        db.session.add(aff)
        db.session.commit()

        # Login stagiaire
        self.client.post('/api/login', json={"username": "etudiant_rapporteur", "password": "Password123!"})

        # Dépôt de rapport
        pdf_content = b"%PDF-1.4 test report content"
        data = {
            'pdf': (io.BytesIO(pdf_content), 'rapport_pfe.pdf'),
            'titre': 'Rapport Final PFE ESPRIT',
            'version': '0'
        }

        with mail.record_messages() as outbox:
            resp = self.client.post('/api/rapport-stage', data=data, content_type='multipart/form-data')
            self.assertEqual(resp.status_code, 201)
            self.assertEqual(len(outbox), 1)

            msg = outbox[0]
            self.assertEqual(msg.subject, "📄 Nouveau rapport déposé — etudiant_rapporteur (Version 0) — ESPRIT")
            self.assertIn("encadrant.rapporteur@esprit.tn", msg.recipients)
            self.assertIn("etudiant_rapporteur", msg.body)
            self.assertIn("Rapport Final PFE ESPRIT", msg.body)
            self.assertIn("ESPRIT — Gestion des stages", msg.body)
            self.assertNotIn("Ooredoo", msg.body)

if __name__ == '__main__':
    import unittest
    unittest.main()
