import os
import subprocess
import json
import re
import unittest
from Tests.test_base import IsolatedDatabaseTestCase
from app import User, bcrypt

class ChatbotInputKeyboardTestCase(IsolatedDatabaseTestCase):
    """
    Suite de tests fonctionnels et d'intégration validant le comportement
    de la zone de saisie du chatbot, la gestion des touches clavier,
    le cycle de vie du modèle réactif Vue 3 et l'intégration avec le backend.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app_js_path = os.path.join(cls.app.root_path, 'static', 'js', 'app.js')
        with open(cls.app_js_path, 'r', encoding='utf-8') as f:
            cls.app_js_content = f.read()

        # Créer un utilisateur de test pour les requêtes authentifiées
        user = User.query.filter_by(username='test_chatbot_user').first()
        if not user:
            user = User(
                username='test_chatbot_user',
                email='test_chatbot_user@esprit.tn',
                role='stagiaire',
                departement='IT',
                password=bcrypt.generate_password_hash('Password123!').decode('utf-8')
            )
            cls.db.session.add(user)
            cls.db.session.commit()
        cls.test_user = user

    def _execute_node_test(self, js_code):
        """Exécute un script Node.js et retourne le résultat JSON stdout."""
        result = subprocess.run(
            ['node', '-e', js_code],
            capture_output=True,
            text=True,
            check=True
        )
        return json.loads(result.stdout)

    # -------------------------------------------------------------
    # 1. Audit statique du code JavaScript
    # -------------------------------------------------------------
    def test_01_app_js_handle_enter_key_definition(self):
        """Vérifie que handleEnterKey vérifie e.key === 'Enter' et ne bloque pas les frappes ordinaires."""
        pattern = r"const\s+handleEnterKey\s*=\s*\(([^)]*)\)\s*=>\s*\{([\s\S]*?)\};"
        match = re.search(pattern, self.app_js_content)
        self.assertIsNotNone(match, "handleEnterKey doit être défini dans app.js")
        
        body = match.group(2)
        # La condition doit impérativement tester e.key === 'Enter'
        self.assertIn("e.key === 'Enter'", body, "handleEnterKey doit vérifier que e.key === 'Enter'")
        # La condition doit vérifier !e.shiftKey
        self.assertIn("!e.shiftKey", body, "handleEnterKey doit vérifier !e.shiftKey pour autoriser Maj+Entrée")
        # Ne doit pas contenir d'interception inconditionnelle sans test de touche
        self.assertNotIn("if (!e.shiftKey) {", body, "handleEnterKey ne doit pas exécuter preventDefault uniquement sur !e.shiftKey")

    def test_02_template_input_elements_integrity(self):
        """Vérifie l'intégrité du template Vue du chatbot pour le textarea et le bouton."""
        # Vérification du textarea
        self.assertIn('v-model="newMessage"', self.app_js_content)
        self.assertIn('@keydown="handleEnterKey"', self.app_js_content)
        self.assertIn(':disabled="loading"', self.app_js_content)
        self.assertIn('class="chatbot-textarea"', self.app_js_content)
        
        # Vérification du bouton d'envoi
        self.assertIn(':disabled="loading || !newMessage.trim()"', self.app_js_content)
        self.assertIn('class="chatbot-send-btn"', self.app_js_content)

    # -------------------------------------------------------------
    # 2. Simulation de frappe au clavier : Saisie simple
    # -------------------------------------------------------------
    def test_03_simulated_keystroke_typing_simple(self):
        """Simule la frappe caractère par caractère de 'Bonjour' et vérifie qu'aucune touche n'est bloquée."""
        js_code = """
        const fs = require('fs');
        const appJs = fs.readFileSync('static/js/app.js', 'utf8');
        const match = appJs.match(/const handleEnterKey = \\(e\\) => \\{([\\s\\S]*?)\\};/);
        
        let sendCount = 0;
        const sendMessage = () => { sendCount++; };
        const handleEnterKey = new Function('e', 'sendMessage', match[1] + ';');

        const inputWord = "Bonjour";
        let reactiveModel = "";
        const blockedKeys = [];

        for (const char of inputWord) {
            let prevented = false;
            const event = {
                key: char,
                shiftKey: char === char.toUpperCase() && char !== char.toLowerCase(),
                isComposing: false,
                preventDefault: () => { prevented = true; }
            };
            handleEnterKey(event, sendMessage);
            if (prevented) {
                blockedKeys.push(char);
            } else {
                reactiveModel += char;
            }
        }

        console.log(JSON.stringify({
            inputWord,
            reactiveModel,
            blockedKeys,
            sendCount
        }));
        """
        data = self._execute_node_test(js_code)
        self.assertEqual(data["blockedKeys"], [], "Aucune touche ordinaire ne doit être bloquée par preventDefault")
        self.assertEqual(data["reactiveModel"], "Bonjour", "Le modèle réactif doit contenir le mot complet 'Bonjour'")
        self.assertEqual(data["sendCount"], 0, "sendMessage ne doit pas être appelé lors de la frappe ordinaire")

    # -------------------------------------------------------------
    # 3. Simulation de frappe avec caractères spéciaux
    # -------------------------------------------------------------
    def test_04_simulated_keystroke_typing_special_chars(self):
        """Simule la frappe de 'Comment créer mon compte stagiaire ?' avec accents, espaces et ponctuation."""
        js_code = """
        const fs = require('fs');
        const appJs = fs.readFileSync('static/js/app.js', 'utf8');
        const match = appJs.match(/const handleEnterKey = \\(e\\) => \\{([\\s\\S]*?)\\};/);
        
        let sendCount = 0;
        const sendMessage = () => { sendCount++; };
        const handleEnterKey = new Function('e', 'sendMessage', match[1] + ';');

        const question = "Comment créer mon compte stagiaire ?";
        let reactiveModel = "";
        const blockedKeys = [];

        for (const char of question) {
            let prevented = false;
            const event = {
                key: char,
                shiftKey: false,
                isComposing: false,
                preventDefault: () => { prevented = true; }
            };
            handleEnterKey(event, sendMessage);
            if (prevented) {
                blockedKeys.push(char);
            } else {
                reactiveModel += char;
            }
        }

        console.log(JSON.stringify({
            question,
            reactiveModel,
            blockedKeys,
            sendCount
        }));
        """
        data = self._execute_node_test(js_code)
        self.assertEqual(data["blockedKeys"], [], "Les accents et ponctuations ne doivent pas être bloqués")
        self.assertEqual(data["reactiveModel"], "Comment créer mon compte stagiaire ?")
        self.assertEqual(data["sendCount"], 0)

    # -------------------------------------------------------------
    # 4. Édition du texte (ajout, suppression, remplacement)
    # -------------------------------------------------------------
    def test_05_simulated_text_editing(self):
        """Vérifie que les touches d'édition (Backspace, Delete, Flèches) ne sont pas interceptées."""
        js_code = """
        const fs = require('fs');
        const appJs = fs.readFileSync('static/js/app.js', 'utf8');
        const match = appJs.match(/const handleEnterKey = \\(e\\) => \\{([\\s\\S]*?)\\};/);
        
        let sendCount = 0;
        const sendMessage = () => { sendCount++; };
        const handleEnterKey = new Function('e', 'sendMessage', match[1] + ';');

        const editKeys = ['Backspace', 'Delete', 'ArrowLeft', 'ArrowRight', 'Home', 'End'];
        const results = {};

        for (const k of editKeys) {
            let prevented = false;
            const event = {
                key: k,
                shiftKey: false,
                isComposing: false,
                preventDefault: () => { prevented = true; }
            };
            handleEnterKey(event, sendMessage);
            results[k] = prevented;
        }

        console.log(JSON.stringify({ results, sendCount }));
        """
        data = self._execute_node_test(js_code)
        for key_name, was_prevented in data["results"].items():
            self.assertFalse(was_prevented, f"La touche d'édition '{key_name}' ne doit pas être bloquée")
        self.assertEqual(data["sendCount"], 0)

    # -------------------------------------------------------------
    # 5. Comportement Entrée vs Maj+Entrée vs Composition
    # -------------------------------------------------------------
    def test_06_simulated_enter_and_shift_enter_behavior(self):
        """Vérifie que Entrée envoie le message, Maj+Entrée insère un saut de ligne, et isComposing ne déclenche pas l'envoi."""
        js_code = """
        const fs = require('fs');
        const appJs = fs.readFileSync('static/js/app.js', 'utf8');
        const match = appJs.match(/const handleEnterKey = \\(e\\) => \\{([\\s\\S]*?)\\};/);
        
        let sendCount = 0;
        const sendMessage = () => { sendCount++; };
        const handleEnterKey = new Function('e', 'sendMessage', match[1] + ';');

        // Test 1: Entrée simple (envoi)
        let enterPrevented = false;
        handleEnterKey({
            key: 'Enter',
            shiftKey: false,
            isComposing: false,
            preventDefault: () => { enterPrevented = true; }
        }, sendMessage);

        // Test 2: Maj + Entrée (saut de ligne)
        let shiftEnterPrevented = false;
        const sendsBeforeShift = sendCount;
        handleEnterKey({
            key: 'Enter',
            shiftKey: true,
            isComposing: false,
            preventDefault: () => { shiftEnterPrevented = true; }
        }, sendMessage);
        const shiftEnterSent = sendCount > sendsBeforeShift;

        // Test 3: Entrée pendant saisie IME (composition)
        let composingPrevented = false;
        const sendsBeforeComposing = sendCount;
        handleEnterKey({
            key: 'Enter',
            shiftKey: false,
            isComposing: true,
            preventDefault: () => { composingPrevented = true; }
        }, sendMessage);
        const composingSent = sendCount > sendsBeforeComposing;

        console.log(JSON.stringify({
            enterPrevented,
            enterSent: sendCount >= 1,
            shiftEnterPrevented,
            shiftEnterSent,
            composingPrevented,
            composingSent
        }));
        """
        data = self._execute_node_test(js_code)
        # Entrée simple
        self.assertTrue(data["enterPrevented"], "Entrée sans Maj doit exécuter preventDefault")
        self.assertTrue(data["enterSent"], "Entrée sans Maj doit appeler sendMessage")
        # Maj + Entrée
        self.assertFalse(data["shiftEnterPrevented"], "Maj + Entrée ne doit pas bloquer l'événement")
        self.assertFalse(data["shiftEnterSent"], "Maj + Entrée ne doit pas appeler sendMessage")
        # Composition IME
        self.assertFalse(data["composingPrevented"], "Entrée en composition ne doit pas exécuter preventDefault")
        self.assertFalse(data["composingSent"], "Entrée en composition ne doit pas appeler sendMessage")

    # -------------------------------------------------------------
    # 6. Intégration API backend (/api/ask)
    # -------------------------------------------------------------
    def test_07_api_ask_endpoint_integration(self):
        """Vérifie que la question saisie est correctement traitée par le backend Flask /api/ask."""
        # Se connecter avec le compte test
        login_res = self.client.post('/api/login', json={
            'username': 'test_chatbot_user',
            'password': 'Password123!'
        })
        self.assertEqual(login_res.status_code, 200)

        # Envoyer une question au chatbot
        ask_res = self.client.post('/api/ask', json={
            'question': 'Comment déposer mon rapport de stage ?'
        })
        self.assertEqual(ask_res.status_code, 200)
        data = ask_res.get_json()
        self.assertIn('response', data)
        self.assertIsInstance(data['response'], str)
        self.assertTrue(len(data['response']) > 0)
        self.assertIn('meta', data)

    # -------------------------------------------------------------
    # 7. État de chargement et résilience aux erreurs
    # -------------------------------------------------------------
    def test_08_loading_and_error_state_recovery(self):
        """Vérifie dans app.js que le bloc finally garantit la remise à false de loading même en cas d'erreur."""
        # Vérification statique de la structure de sendMessage
        send_match = re.search(r"const\s+sendMessage\s*=\s*async\s*\(\)\s*=>\s*\{([\s\S]*?)\n\s*\};", self.app_js_content)
        self.assertIsNotNone(send_match, "sendMessage doit exister dans app.js")
        send_body = send_match.group(1)

        self.assertIn("loading.value = true;", send_body, "loading doit être mis à true au début")
        self.assertIn("finally {", send_body, "sendMessage doit comporter un bloc finally")
        self.assertIn("loading.value = false;", send_body, "loading doit être réinitialisé dans finally")
        self.assertIn("chatInputRef.value.focus()", send_body, "Le champ doit retrouver le focus dans finally")

    # -------------------------------------------------------------
    # 8. Prévention des envois vides ou concurrents
    # -------------------------------------------------------------
    def test_09_duplicate_submission_prevention(self):
        """Vérifie que sendMessage ignore les messages vides et les envois concurrents quand loading est actif."""
        send_match = re.search(r"const\s+sendMessage\s*=\s*async\s*\(\)\s*=>\s*\{([\s\S]*?)\n\s*\};", self.app_js_content)
        send_body = send_match.group(1)
        self.assertIn("if (!newMessage.value.trim() || loading.value) return;", send_body)

    # -------------------------------------------------------------
    # 9. Préservation du fonctionnement des suggestions
    # -------------------------------------------------------------
    def test_10_suggestions_click_integrity(self):
        """Vérifie que le clic sur suggestion affecte la valeur et déclenche l'envoi."""
        sugg_match = re.search(r"const\s+handleSuggestionClick\s*=\s*\(([^)]*)\)\s*=>\s*\{([\s\S]*?)\};", self.app_js_content)
        self.assertIsNotNone(sugg_match)
        sugg_body = sugg_match.group(2)
        self.assertIn("newMessage.value = sugg;", sugg_body)
        self.assertIn("sendMessage();", sugg_body)


if __name__ == '__main__':
    unittest.main()
