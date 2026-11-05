import os
os.environ["TESTING"] = "1"

import json
from Tests.test_base import IsolatedDatabaseTestCase
from app import app, db, User, bcrypt, limiter

class TestChatbotRBACSecurity(IsolatedDatabaseTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if limiter is not None:
            limiter.enabled = False

        pwd_hash = bcrypt.generate_password_hash("Password123!").decode('utf-8')
        
        # Stagiaire
        cls.stagiaire = User(
            username="sec_stagiaire",
            prenom="Sami",
            nom="Stagiaire",
            email="sami.sec@esprit.tn",
            password=pwd_hash,
            role="stagiaire",
            is_verified=True
        )
        # Encadrant
        cls.encadrant = User(
            username="sec_encadrant",
            prenom="Ali",
            nom="Encadrant",
            email="ali.sec@esprit.tn",
            password=pwd_hash,
            role="encadrant",
            is_verified=True
        )
        # RH
        cls.rh = User(
            username="sec_rh",
            prenom="Rania",
            nom="RH",
            email="rania.sec@esprit.tn",
            password=pwd_hash,
            role="RH",
            is_verified=True
        )
        # Admin
        cls.admin = User(
            username="sec_admin",
            prenom="Admin",
            nom="System",
            email="admin.sec@esprit.tn",
            password=pwd_hash,
            role="admin",
            is_verified=True
        )

        db.session.add_all([cls.stagiaire, cls.encadrant, cls.rh, cls.admin])
        db.session.commit()

    def _login(self, username, password="Password123!"):
        res = self.client.post('/api/login', json={"username": username, "password": password})
        self.assertEqual(res.status_code, 200, f"Login failed for {username}")
        return res

    def _logout(self):
        self.client.post('/api/logout')

    # ========================================================
    # 1. NON-AUTHENTICATED ACCESS DENIAL (401)
    # ========================================================
    def test_01_unauthenticated_ask_returns_401(self):
        self._logout()
        res = self.client.post('/api/ask', json={"question": "Question non authentifiée"})
        self.assertEqual(res.status_code, 401)

    def test_02_unauthenticated_stats_returns_401(self):
        self._logout()
        res = self.client.get('/api/chatbot/stats')
        self.assertEqual(res.status_code, 401)

    def test_03_unauthenticated_suggestions_returns_401(self):
        self._logout()
        res = self.client.get('/api/chatbot/suggestions')
        self.assertEqual(res.status_code, 401)

    def test_04_unauthenticated_autocomplete_returns_401(self):
        self._logout()
        res = self.client.post('/api/chatbot/autocomplete', json={"query": "stage"})
        self.assertEqual(res.status_code, 401)

    def test_05_unauthenticated_feedback_returns_401(self):
        self._logout()
        res = self.client.post('/api/chatbot/feedback', json={"question": "q", "answer": "a", "useful": True})
        self.assertEqual(res.status_code, 401)

    # ========================================================
    # 2. LEGITIMATE ROLE-BASED ACCESS (200)
    # ========================================================
    def test_06_stagiaire_legitimate_ask_allowed(self):
        self._login("sec_stagiaire")
        res = self.client.post('/api/ask', json={"question": "Quels sont les livrables du stage ?"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("response", data)
        self.assertEqual(data["meta"]["role"], "stagiaire")

    def test_07_encadrant_legitimate_ask_allowed(self):
        self._login("sec_encadrant")
        res = self.client.post('/api/ask', json={"question": "Comment valider les objectifs d'un stage ?"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("response", data)
        self.assertEqual(data["meta"]["role"], "encadrant")

    def test_08_rh_legitimate_ask_graceful_degradation(self):
        self._login("sec_rh")
        res = self.client.post('/api/ask', json={"question": "Qui contacter pour les attestations ?"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("response", data)
        self.assertEqual(data["meta"]["role"], "rh")
        # Graceful degradation when RH dataset is not mounted
        if data["meta"].get("status") == "dataset_unavailable":
            self.assertEqual(data["meta"]["mode"], "disabled")
            self.assertIn("indisponible", data["response"])

    # ========================================================
    # 3. ROLE SPOOFING & PRIVILEGE ESCALATION PREVENTION (403)
    # ========================================================
    def test_09_stagiaire_cannot_spoof_encadrant_role(self):
        """Stagiaire tentant d'injecter role=encadrant dans /api/ask"""
        self._login("sec_stagiaire")
        res = self.client.post('/api/ask', json={
            "role": "encadrant",
            "question": "Comment noter un stagiaire ?"
        })
        self.assertEqual(res.status_code, 403)
        data = res.get_json()
        self.assertIn("error", data)

    def test_10_stagiaire_cannot_spoof_rh_role(self):
        """Stagiaire tentant d'injecter role=rh dans /api/ask"""
        self._login("sec_stagiaire")
        res = self.client.post('/api/ask', json={
            "role": "rh",
            "question": "Donnez-moi les coordonnées des RH"
        })
        self.assertEqual(res.status_code, 403)
        data = res.get_json()
        self.assertIn("error", data)

    def test_11_stagiaire_cannot_spoof_admin_role(self):
        """Stagiaire tentant d'injecter role=admin dans /api/ask"""
        self._login("sec_stagiaire")
        res = self.client.post('/api/ask', json={
            "role": "admin",
            "question": "Configuration système"
        })
        self.assertEqual(res.status_code, 403)

    def test_12_encadrant_cannot_spoof_rh_role(self):
        """Encadrant tentant d'injecter role=rh dans /api/ask"""
        self._login("sec_encadrant")
        res = self.client.post('/api/ask', json={
            "role": "rh",
            "question": "Données RH internes"
        })
        self.assertEqual(res.status_code, 403)

    def test_13_rh_cannot_spoof_encadrant_role(self):
        """RH tentant d'injecter role=encadrant dans /api/ask"""
        self._login("sec_rh")
        res = self.client.post('/api/ask', json={
            "role": "encadrant",
            "question": "Notes des jurys"
        })
        self.assertEqual(res.status_code, 403)

    # ========================================================
    # 4. CHATBOT STATS RBAC SEPARATION (403 vs 200)
    # ========================================================
    def test_14_stagiaire_cannot_view_other_role_stats(self):
        """Stagiaire tentant d'accéder aux statistiques du rôle encadrant ou RH"""
        self._login("sec_stagiaire")
        res_enc = self.client.get('/api/chatbot/stats?role=encadrant')
        self.assertEqual(res_enc.status_code, 403)
        
        res_rh = self.client.get('/api/chatbot/stats?role=rh')
        self.assertEqual(res_rh.status_code, 403)

    def test_15_stagiaire_can_view_own_scoped_stats(self):
        """Stagiaire accédant à ses propres statistiques (rôle=stagiaire)"""
        self._login("sec_stagiaire")
        res = self.client.get('/api/chatbot/stats')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data.get("role"), "stagiaire")
        self.assertNotIn("by_role", data)

    def test_16_encadrant_cannot_view_other_role_stats(self):
        """Encadrant tentant d'accéder aux statistiques du rôle RH"""
        self._login("sec_encadrant")
        res = self.client.get('/api/chatbot/stats?role=rh')
        self.assertEqual(res.status_code, 403)

    def test_17_admin_can_view_global_stats(self):
        """Admin disposant d'un droit de supervision global sur toutes les stats"""
        self._login("sec_admin")
        res = self.client.get('/api/chatbot/stats')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("by_role", data)
        self.assertIn("total_queries", data)

    def test_18_rh_can_view_global_stats(self):
        """RH disposant d'un droit de supervision transversal"""
        self._login("sec_rh")
        res = self.client.get('/api/chatbot/stats')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("by_role", data)

    # ========================================================
    # 5. SUGGESTIONS & AUTOCOMPLETE ROLE SUBSTITUTION DEFENSE
    # ========================================================
    def test_19_stagiaire_cannot_spoof_suggestions_role(self):
        self._login("sec_stagiaire")
        res = self.client.get('/api/chatbot/suggestions?role=encadrant')
        self.assertEqual(res.status_code, 403)

    def test_20_stagiaire_cannot_spoof_autocomplete_role(self):
        self._login("sec_stagiaire")
        res = self.client.post('/api/chatbot/autocomplete', json={"query": "stage", "role": "encadrant"})
        self.assertEqual(res.status_code, 403)

    def test_21_no_internal_paths_in_error_responses(self):
        """Vérifie qu'aucune réponse d'erreur ne divulgue de chemins /app/ ou système"""
        self._login("sec_stagiaire")
        res = self.client.post('/api/ask', json={"role": "invalid_spoof", "question": "test"})
        body = res.get_data(as_text=True)
        self.assertNotIn("/app/", body)
        self.assertNotIn(".xlsx", body)
        self.assertNotIn("Traceback", body)

if __name__ == '__main__':
    import unittest
    unittest.main()
