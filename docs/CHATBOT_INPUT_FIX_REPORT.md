# RAPPORT TECHNIQUE : RÉSOLUTION DU BLOCAGE DE SAISIE DU CHATBOT ESPRIT

**Date :** 26 Octobre 2026  
**Application :** ESPRIT — Gestion des Stages  
**Composant :** Assistant IA / Chatbot conversationnel  
**Environnement :** Flask 3.0, Vue.js 3, Docker Compose (PostgreSQL 16 Alpine, Mailpit)  
**Auteurs :** Équipe Senior Architecture & QA  

---

## 1. Contexte et Diagnostic du Problème

### 1.1 Symptômes constatés
Suite à la refonte UI/UX de l'assistant intelligent du portail ESPRIT :
- L'interface s'affichait convenablement (en-tête, messages, suggestions cliquables, zone de rédaction et bouton d'envoi).
- Cliquer sur une question suggérée ou une puce contextuelle fonctionnait normalement et envoyait la question à l'API.
- En revanche, il était **impossible de saisir du texte au clavier** dans la zone de rédaction : aucune lettre, espace ou chiffre n'apparaissait à l'écran.

### 1.2 Audit du composant de saisie
L'audit approfondi du template Vue 3 et des fonctions JavaScript dans `static/js/app.js` a mis en lumière la structure suivante :
- **Élément HTML de rédaction :** `<textarea v-model="newMessage" ref="chatInputRef" @input="onChatInput" @focus="isInputFocused = true; onChatInput()" @blur="isInputFocused = false" @keydown="handleEnterKey" class="chatbot-textarea" :disabled="loading" rows="1">`
- **Modèle réactif :** `const newMessage = ref('');`
- **Gestionnaire d'événements clavier attaché :** `@keydown="handleEnterKey"`

### 1.3 Cause racine identifiée
Dans `static/js/app.js` (lignes 2623-2628), la fonction `handleEnterKey` avait été implémentée de la manière suivante :

```javascript
// CODE DÉFECTUEUX INITIAL
const handleEnterKey = (e) => {
    if (!e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
};
```

**Mécanisme du blocage :**
1. L'élément `<textarea>` écoutait tous les événements `@keydown="handleEnterKey"`.
2. La fonction `handleEnterKey` ne vérifiait **pas** si la touche enfoncée était la touche `Enter` (`e.key === 'Enter'`).
3. Pour **tout caractère ordinaire** saisi sans maintenir la touche Majuscule (lettres minuscules `'a'-'z'`, chiffres, barre d'espace, ponctuation, retour arrière `Backspace`, touches fléchées), l'expression `!e.shiftKey` valait `true`.
4. Le navigateur exécutait immédiatement `e.preventDefault()`, annulant l'événement clavier par défaut avant que le caractère ne puisse être inséré dans le champ.
5. Ensuite, `sendMessage()` était appelé, mais retournait immédiatement sans effet car `newMessage.value.trim()` était vide.
6. Le clic sur une suggestion fonctionnait car `handleSuggestionClick(sugg)` effectue une assignation directe en JavaScript `newMessage.value = sugg; sendMessage();`, sans déclencher d'événement `keydown`.

---

## 2. Correctif Appliqué

### 2.1 Modification dans `static/js/app.js`
Le correctif minimal et chirurgical applique la condition exacte sur `e.key === 'Enter'`, vérifie l'absence de `shiftKey` (pour préserver le saut de ligne multiligne avec `Maj + Entrée`) et ignore les phases de composition IME (`!e.isComposing`) :

```javascript
// CODE CORRIGÉ
const handleEnterKey = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        sendMessage();
    }
};
```

### 2.2 Rafraîchissement du cache navigateur dans `templates/index.html`
Incrémentation de la version d'asset pour forcer le rechargement immédiat du script JavaScript sans cache résiduel :
```html
<script src="{{ url_for('static', filename='js/app.js') }}?v=34"></script>
```

---

## 3. Matrice des Comportements Après Correction

| Action Utilisateur | Touche(s) | Comportement `handleEnterKey` | Résultat Constaté |
| :--- | :--- | :--- | :--- |
| Saisie simple (`Bonjour`) | Lettres, minuscules, majuscules | `e.key !== 'Enter'` -> Aucune interception | Le texte s'affiche et alimente `newMessage` en temps réel |
| Caractères spéciaux | `?`, `'`, `é`, espaces, chiffres | `e.key !== 'Enter'` -> Aucune interception | Accents et ponctuation saisis sans blocage |
| Édition de texte | `Backspace`, `Delete`, Flèches | `e.key !== 'Enter'` -> Aucune interception | Suppression, curseur et sélection 100% opérationnels |
| Validation / Envoi | `Entrée` | `e.key === 'Enter' && !e.shiftKey` -> `preventDefault()` + `sendMessage()` | Le message est envoyé, le champ est réinitialisé |
| Retour à la ligne | `Maj + Entrée` | `e.shiftKey === true` -> Pas d'interception | Saut de ligne multiligne inséré dans le textarea |
| Clic sur bouton d'envoi | Bouton Avion | Déclenche `sendMessage()` via `form @submit.prevent` | Envoi normal |
| Clic sur suggestion | Puce suggestion | Assigne la valeur et déclenche `sendMessage()` | Fonctionnement préservé |
| Double envoi / Envoi vide | Touche Entrée répétée | `if (!newMessage.value.trim() || loading.value) return;` | Doublons et envois vides bloqués |
| Erreur réseau backend | - | Bloc `finally { loading.value = false; }` | Le champ redevient modifiable et reprend le focus |

---

## 4. Tests et Validation Réalisés

### 4.1 Suite de tests automatisés dédiée (`Tests/test_chatbot_input_keyboard.py`)
Une suite de 10 tests unitaires et d'intégration a été créée et validée :
1. **`test_01_app_js_handle_enter_key_definition`** : Vérifie la présence de `e.key === 'Enter'` et l'absence d'interception inconditionnelle.
2. **`test_02_template_input_elements_integrity`** : Vérifie la présence de `v-model="newMessage"`, `@keydown="handleEnterKey"`, `:disabled="loading"` et de la classe `chatbot-textarea`.
3. **`test_03_simulated_keystroke_typing_simple`** : Simule la frappe de `Bonjour` (0 touche bloquée, modèle réactif = `"Bonjour"`, 0 appel intempestif à `sendMessage`).
4. **`test_04_simulated_keystroke_typing_special_chars`** : Simule la frappe de `Comment créer mon compte stagiaire ?` (accents, espaces et ponctuation préservés).
5. **`test_05_simulated_text_editing`** : Simule `Backspace`, `Delete`, `ArrowLeft`, `ArrowRight` (aucune touche d'édition bloquée).
6. **`test_06_simulated_enter_and_shift_enter_behavior`** : Simule `Enter` (envoi), `Shift+Enter` (saut de ligne sans envoi) et `isComposing` (IME sans envoi).
7. **`test_07_api_ask_endpoint_integration`** : Valide l'envoi d'une question à `/api/ask` avec le client de test Flask et la réception d'une réponse structurée.
8. **`test_08_loading_and_error_state_recovery`** : Vérifie la réinitialisation garantie de `loading` et le focus dans le bloc `finally`.
9. **`test_09_duplicate_submission_prevention`** : Vérifie le rejet des messages vides et des envois concurrents.
10. **`test_10_suggestions_click_integrity`** : Vérifie l'affectation et l'envoi via clic sur suggestion.

**Résultat :** `10 tests in 0.833s — OK`

### 4.2 Tests de non-régression de l'application
Exécution combinée des suites de sécurité RBAC, des rôles et des attestations (`test_chatbot_rbac_security.py`, `test_role_specific_actions.py`, `test_attestation_refonte.py`, etc.) :  
**Résultat :** `77 tests in 40.760s — OK (0 failure, 0 error)`

### 4.3 Validation Docker Compose
1. **Validation de la configuration :** `docker compose config -q` -> Code retour 0.
2. **Contrôle d'espace disque :** 7,0 Go disponibles sur la partition racine `/`.
3. **Rebuild Docker :** `docker compose build app` exécuté en 2,7 secondes grâce à l'optimisation préalable des calques du Dockerfile.
4. **Vérification `psycopg` :** `psycopg version: 3.3.6` présent et opérationnel dans l'image.
5. **Recréation du conteneur applicatif :** `docker compose up -d --no-deps app` exécuté avec succès sans toucher à PostgreSQL ni Mailpit.
6. **Vérification des conteneurs :**
   - `internship_app` : `Up (healthy)`
   - `internship_db` : `Up 3 days (healthy)`
   - `internship_mailpit` : `Up 29 hours (healthy)`
7. **Vérification HTTP :**
   - `GET /` -> HTTP 200
   - `GET /api/health` -> `{"database":{"engine":"postgresql","status":"connected"},"message":"Service is running","status":"healthy"}`

---

## 5. Limites et Vérifications Manuelles Restantes

- **Absence de navigateur headless (Playwright/Puppeteer) sur la machine hôte :** Les tests de frappe ont été validés au niveau événementiel et unitaire via Node.js et Python.
- **Recommandation manuelle finale :** Effectuer une vérification manuelle dans un navigateur web ordinaire (Chrome/Firefox) en accédant à `http://localhost:5000` :
  1. Se connecter avec un compte utilisateur (ex: stagiaire ou encadrant).
  2. Cliquer dans la zone de saisie du chatbot.
  3. Saisir librement une question personnalisée au clavier.
  4. Appuyer sur `Entrée` ou cliquer sur l'icône Avion pour vérifier la réception de la réponse.
