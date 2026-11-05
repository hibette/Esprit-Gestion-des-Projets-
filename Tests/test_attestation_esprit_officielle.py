import os
os.environ["TESTING"] = "1"

import unittest
import json
import io
import datetime
import subprocess
from Tests.test_base import IsolatedDatabaseTestCase
from app import app, db, User, AttestationStage, bcrypt, limiter

class TestAttestationEspritOfficielle(IsolatedDatabaseTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if limiter is not None:
            limiter.enabled = False

    def setUp(self):
        super().setUp()
        self.stagiaire_pwd = "Password123!"
        self.stagiaire_other_pwd = "Password123!"
        self.rh_pwd = "Password123!"

        # Nettoyer d'anciens utilisateurs si existants
        for uname in ["etudiant_officiel", "etudiant_autre", "rh_officiel"]:
            u = User.query.filter_by(username=uname).first()
            if u:
                AttestationStage.query.filter_by(stagiaire_id=u.id).delete()
                AttestationStage.query.filter_by(deleted_by_id=u.id).delete()
                db.session.delete(u)
        db.session.commit()

        self.stagiaire = User(
            username="etudiant_officiel",
            email="etudiant.officiel@esprit.tn",
            nom="BEN SALAH",
            prenom="Mohamed",
            role="stagiaire",
            cin="12345678",
            is_verified=True,
            password=bcrypt.generate_password_hash(self.stagiaire_pwd).decode('utf-8')
        )

        self.autre_stagiaire = User(
            username="etudiant_autre",
            email="etudiant.autre@esprit.tn",
            nom="TRABELSI",
            prenom="Sarra",
            role="stagiaire",
            cin="87654321",
            is_verified=True,
            password=bcrypt.generate_password_hash(self.stagiaire_other_pwd).decode('utf-8')
        )

        self.rh_user = User(
            username="rh_officiel",
            email="rh.officiel@esprit.tn",
            nom="RH_NOM",
            prenom="RH_PRENOM",
            role="RH",
            is_verified=True,
            password=bcrypt.generate_password_hash(self.rh_pwd).decode('utf-8')
        )

        db.session.add_all([self.stagiaire, self.autre_stagiaire, self.rh_user])
        db.session.commit()

    def tearDown(self):
        db.session.rollback()
        for u in [self.stagiaire, self.autre_stagiaire, self.rh_user]:
            if u and u.id:
                AttestationStage.query.filter_by(stagiaire_id=u.id).delete()
                AttestationStage.query.filter_by(deleted_by_id=u.id).delete()
                User.query.filter_by(id=u.id).delete()
        db.session.commit()
        super().tearDown()

    def login(self, username, password):
        return self.client.post('/api/login', json={'username': username, 'password': password})

    def logout(self):
        return self.client.post('/api/logout')

    def _get_pdf_info(self, pdf_bytes):
        try:
            proc_info = subprocess.run(['pdfinfo', '-'], input=pdf_bytes, capture_output=True, check=True)
            info_out = proc_info.stdout.decode('utf-8', errors='ignore')
            pages = 0
            for line in info_out.splitlines():
                if line.startswith("Pages:"):
                    pages = int(line.split(":")[1].strip())
            proc_text = subprocess.run(['pdftotext', '-', '-'], input=pdf_bytes, capture_output=True, check=True)
            text_out = proc_text.stdout.decode('utf-8', errors='ignore')
            return pages, text_out
        except (FileNotFoundError, OSError):
            try:
                import fitz
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                pages = len(doc)
                text_out = "\n".join(page.get_text() for page in doc)
                doc.close()
                return pages, text_out
            except ImportError:
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(pdf_bytes))
                pages = len(reader.pages)
                text_out = "\n".join(p.extract_text() or "" for p in reader.pages)
                return pages, text_out

    def test_01_creation_attestation_valide_avec_organisation(self):
        """Vérifie la création d'attestation avec établissement d'accueil valide et sa persistance."""
        login_res = self.login("etudiant_officiel", self.stagiaire_pwd)
        self.assertEqual(login_res.status_code, 200)

        payload = {
            "type_stage": "Stage technicien",
            "sujet": "Conception d'une passerelle API IoT",
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-31",
            "cin": "12345678",
            "organisation": "Entreprise Innovante SARL"
        }
        res = self.client.post('/api/attestation-stage', json=payload)
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertEqual(data.get('message'), 'Attestation créée')

        att = AttestationStage.query.filter_by(stagiaire_id=self.stagiaire.id).order_by(AttestationStage.id.desc()).first()
        self.assertIsNotNone(att)
        self.assertEqual(att.organisation, "Entreprise Innovante SARL")
        self.assertEqual(att.type_stage, "Stage technicien")
        self.assertEqual(att.statut, "en attente")

    def test_02_refus_creation_sans_organisation(self):
        """Vérifie que la création est rejetée si l'établissement d'accueil est absent ou vide."""
        login_res = self.login("etudiant_officiel", self.stagiaire_pwd)
        self.assertEqual(login_res.status_code, 200)

        # Champ manquant
        res = self.client.post('/api/attestation-stage', json={
            "type_stage": "Stage technicien",
            "sujet": "Sujet de test",
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-31",
            "cin": "12345678"
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("organisation", res.get_json().get('error', '').lower())

        # Champ vide ou espaces
        res_empty = self.client.post('/api/attestation-stage', json={
            "type_stage": "Stage technicien",
            "sujet": "Sujet de test",
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-31",
            "cin": "12345678",
            "organisation": "   "
        })
        self.assertEqual(res_empty.status_code, 400)
        self.assertIn("organisation", res_empty.get_json().get('error', '').lower())

    def test_03_consultation_etudiant_et_rh(self):
        """Vérifie que le champ organisation est retourné au stagiaire et au RH."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire.id,
            contenu="Contenu test",
            type_stage="Stage technicien",
            sujet="Analyse des réseaux",
            date_debut=datetime.date(2026, 7, 1),
            date_fin=datetime.date(2026, 7, 31),
            cin="12345678",
            organisation="Société Tunisienne de Technologie",
            statut="en attente"
        )
        db.session.add(att)
        db.session.commit()

        # Consultation par le stagiaire
        self.login("etudiant_officiel", self.stagiaire_pwd)
        res_etudiant = self.client.get('/api/attestations-stage')
        self.assertEqual(res_etudiant.status_code, 200)
        data_etudiant = res_etudiant.get_json()
        self.assertIsInstance(data_etudiant, list)
        stagiaire_atts = [a for a in data_etudiant if a['id'] == att.id]
        self.assertEqual(len(stagiaire_atts), 1)
        self.assertEqual(stagiaire_atts[0]['organisation'], "Société Tunisienne de Technologie")

        # Consultation par le RH
        self.login("rh_officiel", self.rh_pwd)
        res_rh = self.client.get('/api/attestations-stage')
        self.assertEqual(res_rh.status_code, 200)
        data_rh = res_rh.get_json()
        self.assertIsInstance(data_rh, list)
        rh_atts = [a for a in data_rh if a['id'] == att.id]
        self.assertEqual(len(rh_atts), 1)
        self.assertEqual(rh_atts[0]['organisation'], "Société Tunisienne de Technologie")

    def test_04_modification_rh_organisation_et_validation(self):
        """Vérifie que le RH peut modifier l'établissement d'accueil et valider (statut 'traitée') l'attestation."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire.id,
            contenu="Contenu test",
            type_stage="PFE",
            sujet="Plateforme Cloud Native",
            date_debut=datetime.date(2026, 2, 1),
            date_fin=datetime.date(2026, 7, 31),
            cin="12345678",
            organisation="Ancienne SARL",
            statut="en attente"
        )
        db.session.add(att)
        db.session.commit()

        self.login("rh_officiel", self.rh_pwd)
        update_res = self.client.put(f'/api/attestation-stage/{att.id}', json={
            "statut": "traitée",
            "organisation": "Nouvelle Société Partenaire",
            "commentaire_rh": "Validation après vérification du contrat"
        })
        self.assertEqual(update_res.status_code, 200)
        
        # Recharger depuis la base
        db.session.refresh(att)
        self.assertEqual(att.organisation, "Nouvelle Société Partenaire")
        self.assertEqual(att.statut, "traitée")

    def test_05_securite_acces_telechargement_pdf(self):
        """Vérifie le contrôle d'accès strict au téléchargement du PDF."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire.id,
            contenu="Contenu test",
            type_stage="PFE",
            sujet="Sécurité des infrastructures",
            date_debut=datetime.date(2026, 2, 1),
            date_fin=datetime.date(2026, 7, 31),
            cin="12345678",
            organisation="Tech Lab",
            statut="en attente"
        )
        db.session.add(att)
        db.session.commit()

        # Non authentifié -> 401
        self.logout()
        res_anon = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_anon.status_code, 401)

        # Autre stagiaire -> 403
        self.login("etudiant_autre", self.stagiaire_other_pwd)
        res_autre = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_autre.status_code, 403)

        # Stagiaire propriétaire mais statut en attente -> 403
        self.login("etudiant_officiel", self.stagiaire_pwd)
        res_pending = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_pending.status_code, 403)

        # Passage en 'traitée'
        att.statut = "traitée"
        db.session.commit()

        # Stagiaire propriétaire avec statut traitée -> 200
        res_ok = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.mimetype, 'application/pdf')

        # RH avec statut traitée -> 200
        self.login("rh_officiel", self.rh_pwd)
        res_rh = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res_rh.status_code, 200)

    def test_06_conformite_contenu_pdf_esprit(self):
        """Vérifie le contenu textuel et structurel du PDF institutionnel ESPRIT."""
        att = AttestationStage(
            stagiaire_id=self.stagiaire.id,
            contenu="Contenu test",
            type_stage="Stage d'immersion en entreprise",
            sujet="Développement d'applications",
            date_debut=datetime.date(2026, 3, 1),
            date_fin=datetime.date(2026, 8, 31),
            cin="12345678",
            organisation="Société Alpha & Beta International",
            statut="traitée"
        )
        db.session.add(att)
        db.session.commit()

        self.login("etudiant_officiel", self.stagiaire_pwd)
        res = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res.status_code, 200)

        pdf_bytes = res.data
        pages, text = self._get_pdf_info(pdf_bytes)
        
        # 1. Exactement 1 page
        self.assertEqual(pages, 1, "Le PDF doit comporter exactement 1 page.")

        text_clean = " ".join(text.split())

        # 2. Présence des mentions officielles ESPRIT
        self.assertIn("ATTESTATION DE STAGE", text_clean)
        self.assertIn("ECOLE SUPÉRIEURE PRIVÉE D'INGÉNIERIE ET DE TECHNOLOGIES", text_clean)
        self.assertIn("Je soussigné Pr Tahar BEN Lakhdar Directeur fondateur", text_clean)
        self.assertIn("Ecole Supérieure Privée d’Ingénierie et de Technologies, Esprit", text_clean)
        self.assertIn("L’étudiant(e) :", text_clean)
        self.assertIn("BEN SALAH", text_clean)
        self.assertIn("Mohamed", text_clean)
        self.assertIn("Stage d'immersion en entreprise", text_clean)
        self.assertIn("Société Alpha & Beta International", text_clean)
        self.assertIn("Cette attestation est délivrée à l’intéressé(e) pour servir et valoir ce que de droit.", text_clean)
        self.assertIn("P/Pr. Tahar BEN LAKHDAR", text_clean)
        self.assertIn("Directeur Fondateur", text_clean)
        self.assertIn("www.esprit.tn", text_clean)
        self.assertIn("contact@esprit.tn", text_clean)
        self.assertIn("Charguia II", text_clean)

        # 3. Absence formelle de références Ooredoo
        self.assertNotIn("ooredoo", text_clean.lower())
        self.assertNotIn("direction des ressources humaines", text_clean.lower())

    def test_07_gestion_nom_etablissement_tres_long(self):
        """Vérifie la robustesse avec un nom d'établissement très long (pas de débordement)."""
        nom_long = "Consortium International de Développement des Nouvelles Technologies et de l'Innovation Numérique en Afrique du Nord et Moyen-Orient SAS"
        att = AttestationStage(
            stagiaire_id=self.stagiaire.id,
            contenu="Contenu test",
            type_stage="Stage de fin d'études",
            sujet="Recherche et développement IA",
            date_debut=datetime.date(2026, 1, 15),
            date_fin=datetime.date(2026, 7, 15),
            cin="12345678",
            organisation=nom_long,
            statut="traitée"
        )
        db.session.add(att)
        db.session.commit()

        self.login("etudiant_officiel", self.stagiaire_pwd)
        res = self.client.get(f'/api/attestation-stage/{att.id}/pdf')
        self.assertEqual(res.status_code, 200)

        pdf_bytes = res.data
        pages, text = self._get_pdf_info(pdf_bytes)
        self.assertEqual(pages, 1, "Le PDF doit rester sur une seule page même avec un long établissement.")
        text_clean = " ".join(text.split())
        self.assertIn("Consortium International de Développement des Nouvelles Technologies", text_clean)

if __name__ == '__main__':
    unittest.main()
