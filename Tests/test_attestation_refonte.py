"""
Tests unitaires et d'intégration - Phase 7.4
Refonte contrôlée de l'attestation de fin de stage délivrée par l'entreprise d'accueil.
"""
import os
os.environ["TESTING"] = "1"

import unittest
from datetime import date
from app import (
    app, db, User, AttestationStage, AttestationAuditLog, bcrypt, mail, limiter,
    _generate_attestation_stage_pdf, _send_attestation_traitee_email,
    _notify_rh_attestation_demande
)


class TestAttestationRefonte(unittest.TestCase):
    def setUp(self):
        self.app = app
        self.app.config['TESTING'] = True
        self.app.config['MAIL_SUPPRESS_SEND'] = True
        self.app.config['MAIL_DEFAULT_SENDER'] = 'contact@esprit.tn'
        self.app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite://'
        self.app.config['WTF_CSRF_ENABLED'] = False
        if limiter is not None:
            limiter.enabled = False
        self.client = self.app.test_client()

        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()

        # Utilisateur Stagiaire 1 (avec prénom et nom)
        self.stagiaire1 = User(
            username="stagiaire_sarah",
            prenom="Sarah",
            nom="Mansour",
            email="sarah.mansour@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8'),
            cin="12345678",
            departement="Génie Logiciel",
            is_verified=True
        )
        # Utilisateur Stagiaire 2 (autre stagiaire)
        self.stagiaire2 = User(
            username="stagiaire_ali",
            prenom="Ali",
            nom="Gharbi",
            email="ali.gharbi@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8'),
            cin="87654321",
            departement="Télécom",
            is_verified=True
        )
        # Utilisateur RH
        self.rh_user = User(
            username="rh_responsable",
            prenom="Khadija",
            nom="Ben Ali",
            email="khadija.rh@esprit.tn",
            role="RH",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8'),
            is_verified=True
        )
        # Utilisateur Encadrant
        self.encadrant_user = User(
            username="encadrant_prof",
            prenom="Mounir",
            nom="Driss",
            email="mounir.prof@esprit.tn",
            role="encadrant",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8'),
            is_verified=True
        )
        db.session.add_all([self.stagiaire1, self.stagiaire2, self.rh_user, self.encadrant_user])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    # -------------------------------------------------------------
    # 1. Génération PDF avec données complètes et extraction texte
    # -------------------------------------------------------------
    def test_01_pdf_generation_donnees_completes(self):
        """Vérifie la génération PDF avec données complètes, dates et accents."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Attestation complète",
            organisation="Société Générale d'Ingénierie",
            type_stage="PFE",
            sujet="Conception et implémentation d'une plateforme sécurisée",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="émise"
        )
        db.session.add(att)
        db.session.commit()

        pdf_bytes = _generate_attestation_stage_pdf(att, self.stagiaire1)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b'%PDF-'))
        self.assertGreater(len(pdf_bytes), 5000)

        # Vérification des mentions textuelles dans le stream uncompressed
        self.assertIn(b"ATTESTATION DE STAGE", pdf_bytes)
        self.assertIn(b"ECOLE", pdf_bytes)
        self.assertIn(b"Sarah Mansour", pdf_bytes)
        self.assertIn(b"12345678", pdf_bytes)
        self.assertIn(b"01/02/2026", pdf_bytes)
        self.assertIn(b"31/07/2026", pdf_bytes)
        self.assertIn(b"Tahar BEN LAKHDAR", pdf_bytes)
        self.assertIn(b"Directeur Fondateur", pdf_bytes)
        self.assertIn(b"Esprit", pdf_bytes)

        # Absence formelle d'Ooredoo
        self.assertNotIn(b"Ooredoo", pdf_bytes)
        self.assertNotIn(b"ooredoo", pdf_bytes.lower())

    # -------------------------------------------------------------
    # 2. Gestion des champs facultatifs manquants (fallback robuste)
    # -------------------------------------------------------------
    def test_02_pdf_generation_champs_facultatifs_absents(self):
        """Vérifie que l'absence de champs facultatifs ne fait pas crasher la génération."""
        stagiaire_sans_nom = User(
            username="stagiaire_simple",
            email="simple@esprit.tn",
            role="stagiaire",
            password=bcrypt.generate_password_hash("Password123!").decode('utf-8')
        )
        db.session.add(stagiaire_sans_nom)
        db.session.commit()

        att_vide = AttestationStage(
            stagiaire_id=stagiaire_sans_nom.id,
            contenu="Attestation minimale",
            organisation=None,
            type_stage=None,
            sujet=None,
            date_debut=None,
            date_fin=None,
            cin=None,
            statut="en attente"
        )
        db.session.add(att_vide)
        db.session.commit()

        pdf_bytes = _generate_attestation_stage_pdf(att_vide, stagiaire_sans_nom)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b'%PDF-'))
        self.assertGreater(len(pdf_bytes), 3000)

        self.assertIn(b"stagiaire_simple", pdf_bytes)
        self.assertTrue(b"non" in pdf_bytes.lower())
        self.assertNotIn(b"Ooredoo", pdf_bytes)

    # -------------------------------------------------------------
    # 3. Sécurité des accès au téléchargement du PDF
    # -------------------------------------------------------------
    def test_03_securite_acces_telechargement_pdf(self):
        """Vérifie le respect strict du cloisonnement des téléchargements de PDF."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Attestation test",
            organisation="Entreprise Alpha",
            type_stage="PFE",
            sujet="Audit cybersécurité",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="émise"
        )
        db.session.add(att)
        db.session.commit()

        # Non authentifié -> 401
        res = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res.status_code, 401)

        # Autre stagiaire (stagiaire 2) -> 403
        self.client.post('/api/login', json={"username": "stagiaire_ali", "password": "Password123!"})
        res_other = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_other.status_code, 403)
        self.client.post('/api/logout')

        # Encadrant -> 403
        self.client.post('/api/login', json={"username": "encadrant_prof", "password": "Password123!"})
        res_enc = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_enc.status_code, 403)
        self.client.post('/api/logout')

        # Propriétaire légitime (stagiaire 1) -> 200 et PDF valide
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res_owner = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_owner.status_code, 200)
        self.assertEqual(res_owner.mimetype, 'application/pdf')
        self.assertIn('attestation_stage_stagiaire_sarah', res_owner.headers.get('Content-Disposition', ''))
        self.assertNotIn('ooredoo', res_owner.headers.get('Content-Disposition', '').lower())
        self.client.post('/api/logout')

        # RH -> 200 et PDF valide
        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        res_rh = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_rh.status_code, 200)
        self.assertEqual(res_rh.mimetype, 'application/pdf')
        self.client.post('/api/logout')

    # -------------------------------------------------------------
    # 4. Attestation refusée non téléchargeable
    # -------------------------------------------------------------
    def test_04_attestation_refusee_interdite_de_telechargement(self):
        """Une attestation refusée ne peut pas être téléchargée en PDF."""
        att_refusee = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Demande refusée",
            organisation="Entreprise Bêta",
            type_stage="PFE",
            sujet="Stage non conforme",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="refusée",
            commentaire_rh="Dossier incomplet"
        )
        db.session.add(att_refusee)
        db.session.commit()

        # Même le propriétaire reçoit un 403
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res = self.client.get(f'/api/attestation-stage/{att_refusee.id}/pdf')
        self.assertEqual(res.status_code, 403)
        self.assertIn("Impossible de générer le PDF", res.get_json().get('error', ''))
        self.client.post('/api/logout')

    def test_04b_attestation_en_attente_interdite_de_telechargement(self):
        """Un stagiaire propriétaire ne peut pas télécharger une attestation en attente (HTTP 403)."""
        att_attente = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Demande en attente",
            organisation="Entreprise Future",
            type_stage="PFE",
            sujet="Stage en cours d'examen",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att_attente)
        db.session.commit()

        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res = self.client.get(f'/api/attestation-stage/{att_attente.id}/pdf')
        self.assertEqual(res.status_code, 403)
        self.assertNotEqual(res.mimetype, 'application/pdf')
        data = res.get_json()
        self.assertIn("en attente de validation", data.get('error', ''))
        self.assertNotIn(b'%PDF-', res.data)
        self.client.post('/api/logout')

    def test_04c_attestation_inexistante_renvoie_404(self):
        """Une demande de téléchargement pour un identifiant inexistant renvoie 404."""
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res = self.client.get('/api/attestation-stage/999999/pdf')
        self.assertEqual(res.status_code, 404)
        data = res.get_json()
        self.assertIn("Attestation non trouvée", data.get('error', ''))
        self.client.post('/api/logout')

    def test_04d_statuts_autorises_explicites_emise_et_traitee(self):
        """Seuls les statuts de validation explicite ('émise' et 'traitée') autorisent le téléchargement."""
        att_emise = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Attestation émise",
            organisation="Entreprise Validée",
            type_stage="PFE",
            sujet="Stage validé",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="émise"
        )
        att_traitee = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Attestation traitée",
            organisation="Entreprise Validée Legacy",
            type_stage="PFE",
            sujet="Stage traité",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="traitée"
        )
        db.session.add_all([att_emise, att_traitee])
        db.session.commit()

        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        
        # Test statut 'émise'
        res1 = self.client.get(f'/api/attestation-stage/{att_emise.id}/pdf')
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res1.mimetype, 'application/pdf')
        self.assertTrue(res1.data.startswith(b'%PDF-'))

        # Test statut 'traitée'
        res2 = self.client.get(f'/api/attestation-stage/{att_traitee.id}/pdf')
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.mimetype, 'application/pdf')
        self.assertTrue(res2.data.startswith(b'%PDF-'))
        
        self.client.post('/api/logout')

    def test_04e_statuts_intermediaires_ou_inconnus_rejetes_par_defaut(self):
        """Les statuts inconnus ou intermédiaires sont strictement rejetés par défaut (HTTP 403)."""
        att_inconnu = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Attestation statut atypique",
            organisation="Entreprise Test",
            type_stage="PFE",
            sujet="Stage statut atypique",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="brouillon"
        )
        att_none = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Attestation statut None",
            organisation="Entreprise Test",
            type_stage="PFE",
            sujet="Stage statut None",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut=None
        )
        db.session.add_all([att_inconnu, att_none])
        db.session.commit()

        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        
        res1 = self.client.get(f'/api/attestation-stage/{att_inconnu.id}/pdf')
        self.assertEqual(res1.status_code, 403)
        self.assertNotEqual(res1.mimetype, 'application/pdf')

        res2 = self.client.get(f'/api/attestation-stage/{att_none.id}/pdf')
        self.assertEqual(res2.status_code, 403)
        self.assertNotEqual(res2.mimetype, 'application/pdf')

        self.client.post('/api/logout')

    # -------------------------------------------------------------
    # 5. Workflow complet : Soumission, Notification RH, Approbation et E-mail
    # -------------------------------------------------------------
    def test_05_workflow_demande_et_approbation_rh_emails(self):
        """Vérifie le cycle complet de demande et d'approbation avec capture d'e-mails outbox."""
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})

        # Étape 1 : Demande par le stagiaire
        with mail.record_messages() as outbox:
            res_creer = self.client.post('/api/attestation-stage', json={
                "organisation": "Entreprise Partenaire Tech",
                "type_stage": "PFE",
                "sujet": "Développement Cloud & DevOps",
                "date_debut": "2026-02-01",
                "date_fin": "2026-07-31",
                "cin": "12345678",
                "prenom": "Sarah",
                "nom": "Mansour"
            })
            self.assertIn(res_creer.status_code, (200, 201))
            self.assertEqual(len(outbox), 1)

            # Notification adressée au RH
            msg_rh = outbox[0]
            self.assertIn("khadija.rh@esprit.tn", msg_rh.recipients)
            self.assertIn("Demande d'attestation de stage", msg_rh.subject)
            self.assertIn("ESPRIT Gestion des stages", msg_rh.subject)
            self.assertNotIn("Ooredoo", msg_rh.subject)
            self.assertNotIn("Ooredoo", msg_rh.body)
            self.assertIn("Le Service des stages — ESPRIT", msg_rh.body)

        att_creee = AttestationStage.query.filter_by(stagiaire_id=self.stagiaire1.id).first()
        self.assertIsNotNone(att_creee)
        self.assertEqual(att_creee.statut, 'en attente')
        self.client.post('/api/logout')

        # Étape 2 : Approbation par le RH
        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        with mail.record_messages() as outbox:
            res_valider = self.client.put(f'/api/attestation-stage/{att_creee.id}', json={
                "statut": "émise"
            })
            self.assertEqual(res_valider.status_code, 200)
            self.assertEqual(len(outbox), 1)

            msg_stagiaire = outbox[0]
            self.assertIn("sarah.mansour@esprit.tn", msg_stagiaire.recipients)
            self.assertIn("Attestation de fin de stage disponible — ESPRIT Gestion des stages", msg_stagiaire.subject)
            self.assertNotIn("Ooredoo", msg_stagiaire.subject)
            self.assertNotIn("Ooredoo", msg_stagiaire.body)
            self.assertIn("Entreprise Partenaire Tech", msg_stagiaire.body)
            self.assertIn("Le Service des stages — ESPRIT", msg_stagiaire.body)

            # Pièce jointe PDF vérifiée
            self.assertEqual(len(msg_stagiaire.attachments), 1)
            att_file = msg_stagiaire.attachments[0]
            self.assertIn("attestation_stage_stagiaire_sarah", att_file.filename)
            self.assertNotIn("Ooredoo", att_file.filename)
            self.assertEqual(att_file.content_type, "application/pdf")
            self.assertNotIn(b"Ooredoo", att_file.data)

        self.client.post('/api/logout')

    # -------------------------------------------------------------
    # 6. Workflow de refus avec motif obligatoire et e-mail
    # -------------------------------------------------------------
    def test_06_workflow_refus_attestation_rh(self):
        """Vérifie le refus d'une attestation avec motif obligatoire et notification e-mail."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Demande initiale",
            organisation="Société Audit & Conseil",
            type_stage="PFE",
            sujet="Stage Big Data",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att)
        db.session.commit()

        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})

        # Refus sans commentaire -> 400
        res_invalide = self.client.put(f'/api/attestation-stage/{att.id}', json={
            "statut": "refusée",
            "commentaire_rh": "   "
        })
        self.assertEqual(res_invalide.status_code, 400)

        # Refus valide avec commentaire
        with mail.record_messages() as outbox:
            res_refus = self.client.put(f'/api/attestation-stage/{att.id}', json={
                "statut": "refusée",
                "commentaire_rh": "Période déclarée non conforme à la convention de stage"
            })
            self.assertEqual(res_refus.status_code, 200)
            self.assertEqual(len(outbox), 1)

            msg_refus = outbox[0]
            self.assertIn("sarah.mansour@esprit.tn", msg_refus.recipients)
            self.assertIn("Demande refusée", msg_refus.subject)
            self.assertNotIn("Ooredoo", msg_refus.subject)
            self.assertNotIn("Ooredoo", msg_refus.body)
            self.assertIn("Période déclarée non conforme", msg_refus.body)
            self.assertIn("Le Service des stages — ESPRIT", msg_refus.body)

        self.client.post('/api/logout')

    # -------------------------------------------------------------
    # 7. Cohérence du contenu stocké dans attestation.contenu
    # -------------------------------------------------------------
    def test_07_coherence_contenu_modele_entreprise(self):
        """Vérifie que attestation.contenu suit la formulation neutre de l'entreprise d'accueil."""
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res = self.client.post('/api/attestation-stage', json={
            "organisation": "Tech Innovation Labs",
            "type_stage": "Stage été",
            "sujet": "Analyse de données",
            "date_debut": "2026-07-01",
            "date_fin": "2026-08-31",
            "cin": "12345678",
            "prenom": "Sarah",
            "nom": "Mansour"
        })
        self.assertIn(res.status_code, (200, 201))

        att = AttestationStage.query.filter_by(stagiaire_id=self.stagiaire1.id).first()
        self.assertIsNotNone(att)
        self.assertIn("ATTESTATION DE FIN DE STAGE", att.contenu)
        self.assertIn("Nous soussignés, Tech Innovation Labs, attestons", att.contenu)
        self.assertIn("Sarah Mansour", att.contenu)
        self.assertIn("01/07/2026", att.contenu)
        self.assertIn("31/08/2026", att.contenu)
        self.assertNotIn("Ooredoo", att.contenu)
        self.assertNotIn("Responsable RH", att.contenu)

    # -------------------------------------------------------------
    # 8. Cohérence du frontend pour l'affichage conditionnel du bouton PDF
    # -------------------------------------------------------------
    def test_08_coherence_frontend_bouton_pdf_statuts_autorises(self):
        """Vérifie que le frontend n'affiche le bouton PDF que pour les statuts autorisés."""
        import os
        app_js_path = os.path.join(os.path.dirname(__file__), '..', 'static', 'js', 'app.js')
        with open(app_js_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # Vérifier que le bouton PDF est conditionné aux statuts autorisés ('émise' ou 'traitée')
        self.assertIn("v-if=\"a.statut === 'émise' || a.statut === 'traitée'\"", content)
        # S'assurer qu'aucun bouton PDF sans condition de statut n'est présent dans le tableau stagiaire
        self.assertNotIn('<button class="btn btn-outline-secondary btn-sm me-1" title="PDF" @click="telechargerAttestationPDF(a.id)">', content)

    # -------------------------------------------------------------
    # 9. Saisie et enregistrement d'un sujet explicite
    # -------------------------------------------------------------
    def test_09_validation_saisie_sujet_explicite(self):
        """Vérifie qu'un sujet explicite est enregistré et non remplacé par user.departement."""
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res = self.client.post('/api/attestation-stage', json={
            "organisation": "Startup IA Innovation",
            "type_stage": "PFE",
            "sujet": "Architecture Microservices et MLOps",
            "date_debut": "2026-02-01",
            "date_fin": "2026-07-31",
            "cin": "12345678",
            "prenom": "Sarah",
            "nom": "Mansour"
        })
        self.assertIn(res.status_code, (200, 201))
        att = AttestationStage.query.filter_by(stagiaire_id=self.stagiaire1.id).first()
        self.assertIsNotNone(att)
        self.assertEqual(att.sujet, "Architecture Microservices et MLOps")
        self.assertNotEqual(att.sujet, self.stagiaire1.departement)
        self.assertIn("Architecture Microservices et MLOps", att.contenu)

    # -------------------------------------------------------------
    # 10. Rejet des sujets manquants, trop courts ou trop longs
    # -------------------------------------------------------------
    def test_10_rejet_sujet_manquant_ou_invalide(self):
        """Vérifie les validations sur le sujet : obligatoire, min 3 chars, max 255 chars."""
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        
        # Sujet manquant
        res_vide = self.client.post('/api/attestation-stage', json={
            "organisation": "Entreprise Tech",
            "type_stage": "PFE",
            "sujet": "",
            "date_debut": "2026-02-01",
            "date_fin": "2026-07-31",
            "cin": "12345678"
        })
        self.assertEqual(res_vide.status_code, 400)
        self.assertIn("Champs requis manquants: sujet", res_vide.get_json()['error'])

        # Sujet trop court (< 3 chars)
        res_court = self.client.post('/api/attestation-stage', json={
            "organisation": "Entreprise Tech",
            "type_stage": "PFE",
            "sujet": "AI",
            "date_debut": "2026-02-01",
            "date_fin": "2026-07-31",
            "cin": "12345678"
        })
        self.assertEqual(res_court.status_code, 400)
        self.assertIn("au moins 3 caractères", res_court.get_json()['error'])

        # Sujet trop long (> 255 chars)
        res_long = self.client.post('/api/attestation-stage', json={
            "organisation": "Entreprise Tech",
            "type_stage": "PFE",
            "sujet": "X" * 256,
            "date_debut": "2026-02-01",
            "date_fin": "2026-07-31",
            "cin": "12345678"
        })
        self.assertEqual(res_long.status_code, 400)
        self.assertIn("ne peut pas dépasser 255 caractères", res_long.get_json()['error'])

    # -------------------------------------------------------------
    # 11. Modification du sujet et de l'organisation par le service RH
    # -------------------------------------------------------------
    def test_11_modification_sujet_et_organisation_par_rh(self):
        """Vérifie qu'un RH peut corriger le sujet et l'organisation avec validation."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu initial",
            organisation="Ancienne Entreprise",
            sujet="Ancien Sujet",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att)
        db.session.commit()

        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        res_mod = self.client.put(f'/api/attestation-stage/{att.id}', json={
            "organisation": "Nouvelle Organisation SAS",
            "sujet": "Nouveau Sujet IA Validé RH",
            "statut": "en attente"
        })
        self.assertEqual(res_mod.status_code, 200)

        db.session.refresh(att)
        self.assertEqual(att.organisation, "Nouvelle Organisation SAS")
        self.assertEqual(att.sujet, "Nouveau Sujet IA Validé RH")

        # Rejet si sujet vide envoyé par RH
        res_invalide = self.client.put(f'/api/attestation-stage/{att.id}', json={
            "sujet": "   ",
            "statut": "en attente"
        })
        self.assertEqual(res_invalide.status_code, 400)

    # -------------------------------------------------------------
    # 12. Droits d'accès : interdiction de modification par un stagiaire ou encadrant
    # -------------------------------------------------------------
    def test_12_interdiction_modification_par_non_rh(self):
        """Vérifie que ni le stagiaire ni l'encadrant ne peuvent modifier l'attestation."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu test",
            organisation="Entreprise",
            sujet="Sujet Initial",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att)
        db.session.commit()

        # Essai par le stagiaire propriétaire
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res_stagiaire = self.client.put(f'/api/attestation-stage/{att.id}', json={
            "sujet": "Tentative Piratage Sujet"
        })
        self.assertEqual(res_stagiaire.status_code, 403)
        self.client.post('/api/logout')

        # Essai par un encadrant
        self.client.post('/api/login', json={"username": "encadrant_prof", "password": "Password123!"})
        res_enc = self.client.put(f'/api/attestation-stage/{att.id}', json={
            "sujet": "Tentative Modification Encadrant"
        })
        self.assertEqual(res_enc.status_code, 403)

    # -------------------------------------------------------------
    # 13. Cohérence du frontend pour la saisie du sujet explicite
    # -------------------------------------------------------------
    def test_13_coherence_frontend_champ_sujet_explicite(self):
        """Vérifie la présence du champ de saisie du sujet et son intégration dans app.js."""
        import os
        app_js_path = os.path.join(os.path.dirname(__file__), '..', 'static', 'js', 'app.js')
        with open(app_js_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # Vérifie que le champ sujet est présent dans attestationForm
        self.assertIn("sujet: ''", content)
        # Vérifie que le v-model attestationForm.sujet est présent dans le template HTML
        self.assertIn('v-model="attestationForm.sujet"', content)
        # Vérifie que la payload envoie bien attestationForm.sujet.trim()
        self.assertIn("sujet: attestationForm.sujet.trim()", content)
        # Vérifie que l'ancien fallback direct 'sujet: user.departement || \'Stage\'' n'est plus dans le payload
        self.assertNotIn("sujet: user.departement || 'Stage'", content)

    # -------------------------------------------------------------
    # 14. Audit : enregistrement transactionnel de l'événement de création
    # -------------------------------------------------------------
    def test_14_audit_evenement_creation_attestation(self):
        """Vérifie qu'un événement d'audit est généré à la création sans fuite de CIN en clair."""
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res = self.client.post('/api/attestation-stage', json={
            "organisation": "Tech Consulting Partners",
            "type_stage": "PFE",
            "sujet": "Audit & Gouvernance Cloud",
            "date_debut": "2026-02-01",
            "date_fin": "2026-07-31",
            "cin": "12345678",
            "prenom": "Sarah",
            "nom": "Mansour"
        })
        self.assertIn(res.status_code, (200, 201))

        att = AttestationStage.query.filter_by(stagiaire_id=self.stagiaire1.id).first()
        self.assertIsNotNone(att)

        logs = AttestationAuditLog.query.filter_by(attestation_id=att.id).all()
        self.assertEqual(len(logs), 1)
        log = logs[0]
        self.assertEqual(log.action, 'CREATION')
        self.assertEqual(log.acteur_id, self.stagiaire1.id)
        self.assertEqual(log.acteur_role, 'stagiaire')

        log_data = log.to_dict()
        self.assertIn('details', log_data)
        self.assertEqual(log_data['details']['statut_initial'], 'en attente')
        self.assertEqual(log_data['details']['sujet'], 'Audit & Gouvernance Cloud')
        # Vérification qu'aucune donnée de CIN n'est enregistrée en clair
        details_str = log.details or ''
        self.assertNotIn('12345678', details_str)

    # -------------------------------------------------------------
    # 15. Audit : traçabilité des modifications RH et transitions de statut
    # -------------------------------------------------------------
    def test_15_audit_evenement_modification_et_statut_par_rh(self):
        """Vérifie que les actions du RH sont tracées dans l'historique sans écraser les événements précédents."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu initial",
            organisation="Société Initiale",
            sujet="Sujet Initial",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att)
        db.session.flush()

        # Événement initial
        from app import _record_attestation_event
        _record_attestation_event(
            attestation_id=att.id,
            action='CREATION',
            details={'statut_initial': 'en attente'},
            acteur_id=self.stagiaire1.id,
            acteur_role='stagiaire'
        )
        db.session.commit()

        # Action RH : modification de champs et validation
        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        res_rh = self.client.put(f'/api/attestation-stage/{att.id}', json={
            "organisation": "Société Validée RH",
            "sujet": "Sujet Retravaillé et Validé",
            "statut": "émise",
            "commentaire_rh": "Dossier complet et approuvé"
        })
        self.assertEqual(res_rh.status_code, 200)

        logs = AttestationAuditLog.query.filter_by(attestation_id=att.id).order_by(AttestationAuditLog.created_at.asc()).all()
        self.assertEqual(len(logs), 2)  # CREATION + CHANGEMENT_STATUT

        log_rh = logs[1]
        self.assertEqual(log_rh.acteur_id, self.rh_user.id)
        self.assertEqual(log_rh.acteur_role, 'RH')
        self.assertEqual(log_rh.action, 'CHANGEMENT_STATUT')

        log_rh_data = log_rh.to_dict()
        self.assertEqual(log_rh_data['details']['ancien_statut'], 'en attente')
        self.assertEqual(log_rh_data['details']['nouveau_statut'], 'émise')
        self.assertIn('organisation', log_rh_data['details']['champs_modifies'])
        self.assertIn('sujet', log_rh_data['details']['champs_modifies'])
        self.assertEqual(log_rh_data['details']['commentaire_rh'], 'Dossier complet et approuvé')

    # -------------------------------------------------------------
    # 16. Audit : droits d'accès et isolation stricte entre utilisateurs
    # -------------------------------------------------------------
    def test_16_audit_isolation_et_droits_acces_historique(self):
        """Vérifie le cloisonnement de l'historique d'audit selon les rôles et propriétaires."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu test",
            organisation="Entreprise Sécurisée",
            sujet="Sujet Cloisonné",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att)
        db.session.flush()

        from app import _record_attestation_event
        _record_attestation_event(att.id, 'CREATION', {'statut': 'en attente'}, self.stagiaire1.id, 'stagiaire')
        db.session.commit()

        # 1. Le stagiaire propriétaire a accès à son historique
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res_owner = self.client.get(f'/api/attestation-stage/{att.id}/historique')
        self.assertEqual(res_owner.status_code, 200)
        data_owner = res_owner.get_json()
        self.assertEqual(len(data_owner), 1)
        self.assertEqual(data_owner[0]['action'], 'CREATION')
        self.client.post('/api/logout')

        # 2. Un AUTRE stagiaire tente d'accéder à l'historique -> HTTP 403 INTERDIT
        self.client.post('/api/login', json={"username": "stagiaire_ali", "password": "Password123!"})
        res_other = self.client.get(f'/api/attestation-stage/{att.id}/historique')
        self.assertEqual(res_other.status_code, 403)
        self.assertIn("Accès refusé", res_other.get_json()['error'])
        self.client.post('/api/logout')

        # 3. Un encadrant tente d'accéder à l'historique -> HTTP 403 INTERDIT
        self.client.post('/api/login', json={"username": "encadrant_prof", "password": "Password123!"})
        res_enc = self.client.get(f'/api/attestation-stage/{att.id}/historique')
        self.assertEqual(res_enc.status_code, 403)
        self.client.post('/api/logout')

        # 4. Le RH a accès à l'historique de n'importe quelle demande -> HTTP 200 AUTORISÉ
        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        res_rh = self.client.get(f'/api/attestation-stage/{att.id}/historique')
        self.assertEqual(res_rh.status_code, 200)
        self.client.post('/api/logout')

    # -------------------------------------------------------------
    # 17. Audit : absence de fuite de CIN et données personnelles sensibles
    # -------------------------------------------------------------
    def test_17_audit_absence_fuite_cin_et_secrets(self):
        """Vérifie que la route d'historique ne divulgue aucun mot de passe, token ou numéro CIN."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu test",
            organisation="Entreprise X",
            sujet="Sujet Y",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="87654321",
            statut="en attente"
        )
        db.session.add(att)
        db.session.flush()

        from app import _record_attestation_event
        _record_attestation_event(
            att.id,
            'MODIFICATION_RH',
            {'champs_modifies': ['cin'], 'cin': '87654321', 'password': 'SecretPassword123'},
            self.rh_user.id,
            'RH'
        )
        db.session.commit()

        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        res = self.client.get(f'/api/attestation-stage/{att.id}/historique')
        data = res.get_json()
        self.assertNotIn("SecretPassword123", str(data))
        self.assertNotIn("87654321", str(data))
        self.assertEqual(data[0]['details']['cin'], '[MASQUÉ]')

    # -------------------------------------------------------------
    # 18. Phase 7.10 : Contrôle d'intégrité UI - Action et modale d'historique
    # -------------------------------------------------------------
    def test_18_coherence_frontend_action_et_modal_historique(self):
        """Vérifie la présence du bouton action Historique et de la modale sécurisée dans static/js/app.js."""
        app_js_path = os.path.join(os.path.dirname(__file__), '..', 'static', 'js', 'app.js')
        with open(app_js_path, 'r', encoding='utf-8') as f:
            js_code = f.read()

        # Vérification du bouton d'action dans le tableau RH
        self.assertIn('@click="openAuditModal(a)"', js_code)
        self.assertIn('fa-history', js_code)

        # Vérification des variables d'état réactives
        self.assertIn('showAuditModal', js_code)
        self.assertIn('auditLoading', js_code)
        self.assertIn('auditError', js_code)
        self.assertIn('auditEvents', js_code)
        self.assertIn('auditTargetAttestation', js_code)

        # Vérification des fonctions de gestion
        self.assertIn('openAuditModal', js_code)
        self.assertIn('closeAuditModal', js_code)
        self.assertIn('formatAuditAction', js_code)

        # Vérification de sécurité XSS : la modale d'audit ne doit pas utiliser v-html
        self.assertIn('modal-historique-audit', js_code)
        modal_start = js_code.find('modal-historique-audit')
        self.assertGreater(modal_start, 0)
        # Extraire la portion de la modale
        modal_chunk = js_code[modal_start:modal_start + 4000]
        self.assertNotIn('v-html', modal_chunk)
        # Doit utiliser l'échappement natif Vue {{ ... }}
        self.assertIn('{{ formatAuditAction(ev.action) }}', modal_chunk)
        self.assertIn('ev.acteur_nom', modal_chunk)

    # -------------------------------------------------------------
    # 19. Phase 7.10 : Tri backend de l'historique (par défaut descendant)
    # -------------------------------------------------------------
    def test_19_backend_tri_historique_desc_et_asc(self):
        """Vérifie que /api/attestation-stage/<id>/historique renvoie par défaut du plus récent au plus ancien."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu test tri",
            organisation="Société Tri",
            sujet="Sujet Tri Chronologique",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att)
        db.session.flush()

        from app import _record_attestation_event
        # Événement 1 : CREATION
        _record_attestation_event(att.id, 'CREATION', {'statut': 'en attente'}, self.stagiaire1.id, 'stagiaire')
        # Événement 2 : MODIFICATION_RH
        _record_attestation_event(att.id, 'MODIFICATION_RH', {'organisation': 'Société Tri Corrigée'}, self.rh_user.id, 'RH')
        # Événement 3 : APPROBATION_RH
        _record_attestation_event(att.id, 'APPROBATION_RH', {'statut': 'émise'}, self.rh_user.id, 'RH')
        db.session.commit()

        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})

        # 1. Requête par défaut (sans paramètre d'ordre) -> tri DESC (plus récent d'abord)
        res_default = self.client.get(f'/api/attestation-stage/{att.id}/historique')
        self.assertEqual(res_default.status_code, 200)
        events_desc = res_default.get_json()
        self.assertEqual(len(events_desc), 3)
        self.assertEqual(events_desc[0]['action'], 'APPROBATION_RH')
        self.assertEqual(events_desc[1]['action'], 'MODIFICATION_RH')
        self.assertEqual(events_desc[2]['action'], 'CREATION')

        # 2. Requête explicite ?order=desc -> tri DESC
        res_explicit_desc = self.client.get(f'/api/attestation-stage/{att.id}/historique?order=desc')
        self.assertEqual(res_explicit_desc.status_code, 200)
        events_explicit_desc = res_explicit_desc.get_json()
        self.assertEqual([e['action'] for e in events_explicit_desc], ['APPROBATION_RH', 'MODIFICATION_RH', 'CREATION'])

        # 3. Requête explicite ?order=asc -> tri ASC (plus ancien d'abord)
        res_asc = self.client.get(f'/api/attestation-stage/{att.id}/historique?order=asc')
        self.assertEqual(res_asc.status_code, 200)
        events_asc = res_asc.get_json()
        self.assertEqual([e['action'] for e in events_asc], ['CREATION', 'MODIFICATION_RH', 'APPROBATION_RH'])

    # -------------------------------------------------------------
    # 20. Phase 7.11 : Suppression logique par stagiaire et préservation intégrale de l'audit
    # -------------------------------------------------------------
    def test_20_suppression_logique_par_stagiaire_et_conservation_audit(self):
        """Vérifie que la suppression d'une attestation 'en attente' effectue un soft delete et trace l'audit."""
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res_create = self.client.post('/api/attestation-stage', json={
            "organisation": "Tech Soft Delete SA",
            "type_stage": "PFE",
            "sujet": "Architecture Cloud et Audit Trail",
            "date_debut": "2026-02-01",
            "date_fin": "2026-07-31",
            "cin": "12345678"
        })
        self.assertEqual(res_create.status_code, 201)
        att = AttestationStage.query.filter_by(organisation="Tech Soft Delete SA").first()
        self.assertIsNotNone(att)
        att_id = att.id

        # Suppression par le stagiaire propriétaire
        res_del = self.client.delete(f'/api/attestation-stage/{att_id}')
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(res_del.get_json()['message'], 'Attestation supprimée')

        # Vérification en base : l'enregistrement n'a PAS été supprimé physiquement
        db.session.expire_all()
        att_in_db = db.session.get(AttestationStage, att_id)
        self.assertIsNotNone(att_in_db)
        self.assertTrue(att_in_db.is_deleted)
        self.assertIsNotNone(att_in_db.deleted_at)
        self.assertEqual(att_in_db.deleted_by_id, self.stagiaire1.id)

        # Vérification de l'historique d'audit : conservé et enrichi avec SUPPRESSION_LOGIQUE
        logs = AttestationAuditLog.query.filter_by(attestation_id=att_id).order_by(AttestationAuditLog.id.asc()).all()
        self.assertEqual(len(logs), 2)
        self.assertEqual(logs[0].action, 'CREATION')
        self.assertEqual(logs[1].action, 'SUPPRESSION_LOGIQUE')
        self.assertIn('en attente', logs[1].details)

    # -------------------------------------------------------------
    # 21. Phase 7.11 : Exclusion des listes opérationnelles et déblocage de quota
    # -------------------------------------------------------------
    def test_21_exclusion_listes_operationnelles_et_deblocage_quota(self):
        """Vérifie que les demandes supprimées logiquement sont exclues des listes RH/stagiaire et libèrent le quota."""
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        
        # Créer 3 attestations pour saturer le quota
        ids = []
        for i in range(3):
            r = self.client.post('/api/attestation-stage', json={
                "organisation": f"Entreprise Quota {i}",
                "type_stage": "PFE",
                "sujet": f"Sujet Numéro {i} pour Quota",
                "date_debut": "2026-02-01",
                "date_fin": "2026-07-31",
                "cin": "12345678"
            })
            self.assertEqual(r.status_code, 201)
            att = AttestationStage.query.filter_by(organisation=f"Entreprise Quota {i}").first()
            ids.append(att.id)

        # Une 4ème tentative doit échouer (quota de 3 atteint)
        res_full = self.client.post('/api/attestation-stage', json={
            "organisation": "Entreprise Quota 4",
            "type_stage": "PFE",
            "sujet": "Sujet 4 Dépassement",
            "date_debut": "2026-02-01",
            "date_fin": "2026-07-31",
            "cin": "12345678"
        })
        self.assertEqual(res_full.status_code, 400)
        self.assertIn("maximum de 3 demandes", res_full.get_json()['error'])

        # Supprimer une des demandes en attente
        res_del = self.client.delete(f'/api/attestation-stage/{ids[0]}')
        self.assertEqual(res_del.status_code, 200)

        # 1. Vérifier que la liste stagiaire n'affiche plus la demande supprimée
        res_list_stagiaire = self.client.get('/api/attestations-stage')
        items_stagiaire = res_list_stagiaire.get_json()
        ids_in_list = [item['id'] for item in items_stagiaire]
        self.assertNotIn(ids[0], ids_in_list)
        self.assertIn(ids[1], ids_in_list)
        self.assertIn(ids[2], ids_in_list)

        # 2. Vérifier que la liste RH n'affiche pas non plus la demande supprimée
        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        res_list_rh = self.client.get('/api/attestations-stage')
        ids_in_rh_list = [item['id'] for item in res_list_rh.get_json()]
        self.assertNotIn(ids[0], ids_in_rh_list)

        # 3. Vérifier que le stagiaire peut à nouveau créer une demande car le quota est libéré
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res_new = self.client.post('/api/attestation-stage', json={
            "organisation": "Nouvelle Entreprise Post Delete",
            "type_stage": "PFE",
            "sujet": "Sujet Remplacement Valide",
            "date_debut": "2026-02-01",
            "date_fin": "2026-07-31",
            "cin": "12345678"
        })
        self.assertEqual(res_new.status_code, 201)

    # -------------------------------------------------------------
    # 22. Phase 7.11 : Impossibilité de télécharger le PDF ou de modifier une demande supprimée
    # -------------------------------------------------------------
    def test_22_impossibilite_telecharger_et_modifier_attestation_supprimee(self):
        """Vérifie qu'une attestation (même préalablement émise) ne peut plus être téléchargée ni modifiée si supprimée."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu test émise",
            organisation="Entreprise Validée",
            sujet="Sujet Validé Émis",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="émise"
        )
        db.session.add(att)
        db.session.commit()

        # Suppression par RH
        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        res_del = self.client.delete(f'/api/attestation-stage/{att.id}')
        self.assertEqual(res_del.status_code, 200)

        # Tentative de téléchargement PDF -> HTTP 404
        res_pdf = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_pdf.status_code, 404)

        # Tentative de modification RH -> HTTP 404
        res_put = self.client.put(f'/api/attestation-stage/{att.id}', json={
            "organisation": "Entreprise Modifiée",
            "statut": "en attente"
        })
        self.assertEqual(res_put.status_code, 404)

        # Seconde tentative de suppression -> HTTP 404
        res_del_again = self.client.delete(f'/api/attestation-stage/{att.id}')
        self.assertEqual(res_del_again.status_code, 404)

    # -------------------------------------------------------------
    # 23. Phase 7.11 : Refus des suppressions non autorisées
    # -------------------------------------------------------------
    def test_23_refus_suppression_non_autorisee(self):
        """Vérifie le respect strict des autorisations de suppression selon les rôles et statuts."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu test",
            organisation="Société Protégée",
            sujet="Sujet Protégé",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="émise"
        )
        db.session.add(att)
        db.session.commit()

        # 1. Le stagiaire propriétaire ne peut PAS supprimer une attestation déjà traitée/émise
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res_owner_emise = self.client.delete(f'/api/attestation-stage/{att.id}')
        self.assertEqual(res_owner_emise.status_code, 400)
        self.assertIn("Impossible de supprimer une attestation traitée", res_owner_emise.get_json()['error'])
        self.client.post('/api/logout')

        # 2. Un AUTRE stagiaire ne peut PAS supprimer l'attestation -> HTTP 403
        self.client.post('/api/login', json={"username": "stagiaire_ali", "password": "Password123!"})
        res_other = self.client.delete(f'/api/attestation-stage/{att.id}')
        self.assertEqual(res_other.status_code, 403)
        self.client.post('/api/logout')

        # 3. Un encadrant ne peut PAS supprimer l'attestation -> HTTP 403
        self.client.post('/api/login', json={"username": "encadrant_prof", "password": "Password123!"})
        res_enc = self.client.delete(f'/api/attestation-stage/{att.id}')
        self.assertEqual(res_enc.status_code, 403)
        self.client.post('/api/logout')

    # -------------------------------------------------------------
    # 24. Phase 7.11 : Consultation de l'audit pour une attestation supprimée
    # -------------------------------------------------------------
    def test_24_consultation_audit_attestation_supprimee(self):
        """Vérifie que l'historique complet reste consultable par RH et propriétaire pour une demande supprimée."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire1.id,
            contenu="Contenu initial",
            organisation="Société Auditée",
            sujet="Sujet Audit Trail Complet",
            type_stage="PFE",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 7, 31),
            cin="12345678",
            statut="en attente"
        )
        db.session.add(att)
        db.session.flush()

        from app import _record_attestation_event
        _record_attestation_event(att.id, 'CREATION', {'statut': 'en attente'}, self.stagiaire1.id, 'stagiaire')
        db.session.commit()

        # Suppression par RH
        self.client.post('/api/login', json={"username": "rh_responsable", "password": "Password123!"})
        res_del = self.client.delete(f'/api/attestation-stage/{att.id}')
        self.assertEqual(res_del.status_code, 200)

        # Consultation de l'historique par RH -> HTTP 200, tous les événements sont présents
        res_hist_rh = self.client.get(f'/api/attestation-stage/{att.id}/historique?order=desc')
        self.assertEqual(res_hist_rh.status_code, 200)
        logs_rh = res_hist_rh.get_json()
        self.assertEqual(len(logs_rh), 2)
        self.assertEqual(logs_rh[0]['action'], 'SUPPRESSION_LOGIQUE')
        self.assertEqual(logs_rh[1]['action'], 'CREATION')
        self.client.post('/api/logout')

        # Consultation de l'historique par le stagiaire propriétaire -> HTTP 200
        self.client.post('/api/login', json={"username": "stagiaire_sarah", "password": "Password123!"})
        res_hist_owner = self.client.get(f'/api/attestation-stage/{att.id}/historique?order=desc')
        self.assertEqual(res_hist_owner.status_code, 200)
        self.client.post('/api/logout')

        # Un stagiaire non propriétaire tente d'accéder -> HTTP 403
        self.client.post('/api/login', json={"username": "stagiaire_ali", "password": "Password123!"})
        res_hist_other = self.client.get(f'/api/attestation-stage/{att.id}/historique')
        self.assertEqual(res_hist_other.status_code, 403)


if __name__ == '__main__':
    unittest.main()

