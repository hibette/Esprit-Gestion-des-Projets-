# RAPPORT TECHNIQUE : RÉSOLUTION DU CHARGEMENT DES DATASETS DU CHATBOT DANS DOCKER

**Date :** 25 Octobre 2026  
**Application :** ESPRIT — Gestion des Stages  
**Environnement :** Docker Compose (PostgreSQL 16 Alpine, Mailpit, Flask/Gunicorn Python 3.12, Vue.js)  
**Auteurs :** Équipe Senior Architecture & QA

---

## 1. Contexte et Diagnostic de la Panne

### 1.1 Erreurs constatées dans les logs Docker
Au démarrage initial du conteneur applicatif `internship_app`, le service de chatbot rapportait trois erreurs de chargement :
```text
[CHATBOT_SERVICE] Dataset not found for role=encadrant: /app/dataset_2025_encadrants_5000.xlsx
[CHATBOT_SERVICE] Dataset not found for role=stagiaire: /app/stagiaires_final.xlsx
[CHATBOT_SERVICE] Dataset not found for role=rh: /app/employes_ooredoo_5000.xlsx
```

### 1.2 Causes racines identifiées
1. **Exclusion du build context Docker (`.dockerignore`) :**  
   Pour des raisons de sécurité, de confidentialité et de légèreté des images, `.dockerignore` exclut strictement `*.xlsx`, `*.xls` et `*.csv`. Par conséquent, l'instruction `COPY . .` du `Dockerfile` n'embarquait aucun de ces fichiers dans l'image `internship_app:latest`.
2. **Absence de volumes bind-mount dans `compose.yaml` :**  
   Le fichier `compose.yaml` montait uniquement les volumes de stockage persistant (`/app/storage` et `/app/logs`), sans monter les fichiers Excel présents sur l'hôte.
3. **Rigidité de la résolution des chemins (`resolve_datasets_dir` & `chatbot_service.py`) :**  
   La fonction `resolve_datasets_dir()` exigeait que les trois fichiers soient simultanément présents pour sélectionner un dossier, et `chatbot_service.py` utilisait un chemin absolu statique sans possibilité d'override par variables d'environnement.
4. **Gestion brutale de l'absence de dataset RH :**  
   En cas d'absence du fichier RH, le service enregistrait une erreur sévère et renvoyait une erreur technique brute `{'mode': 'error'}` plutôt qu'une dégradation gracieuse et contrôlée.

---

## 2. Décisions de Gouvernance des Données & Confidentialité

### 2.1 Périmètre des jeux de données autorisés (Académiques ESPRIT)
- **`dataset_2025_encadrants_5000.xlsx`** : Base FAQ officielle pour le rôle Encadrant (questions/réponses bilingues FR/EN sur le suivi des projets, livrables, soutenances et validation des stages).  
  -> **Action :** Monté en lecture seule (`read_only: true`) dans le conteneur `/app/`.
- **`stagiaires_final.xlsx`** : Base FAQ officielle pour le rôle Stagiaire (questions/réponses bilingues FR/EN sur les démarches de convention, rédaction du rapport et démarches administratives).  
  -> **Action :** Monté en lecture seule (`read_only: true`) dans le conteneur `/app/`.

### 2.2 Données tierces d'entreprise (`employes_ooredoo_5000.xlsx`)
- Le fichier `employes_ooredoo_5000.xlsx` contient un annuaire d'employés et des coordonnées professionnelles d'une entité tierce.
- **Principe de minimisation et de conformité :** Les autorisations de distribution et d'exploitation de ces données d'entreprise tierce dans l'environnement de production Docker n'étant pas formellement établies au-delà des tests locaux, le fichier est **strictement exclu des montages par défaut**.
- **Comportement implémenté :** Dégradation contrôlée et élégante (mode `disabled`) informant l'utilisateur que le service annuaire RH externe n'est pas actif dans cet environnement, sans fuite de chemin, sans dump de données privées et sans incident technique.

---

## 3. Modifications Implémentées

### 3.1 Configuration Docker Compose (`compose.yaml`)
Ajout des bind mounts en lecture seule pour les datasets académiques autorisés, avec documentation explicite de l'exclusion du fichier RH tiers :

```yaml
    volumes:
      - app_storage:/app/storage
      - app_logs:/app/logs
      # Mount authorized academic datasets for Chatbot (read-only):
      - type: bind
        source: ./dataset_2025_encadrants_5000.xlsx
        target: /app/dataset_2025_encadrants_5000.xlsx
        read_only: true
      - type: bind
        source: ./stagiaires_final.xlsx
        target: /app/stagiaires_final.xlsx
        read_only: true
      # NOTE: employes_ooredoo_5000.xlsx contains third-party corporate data and is
      # intentionally excluded from default container mounts to adhere to confidentiality
      # and compliance guidelines. The chatbot service degrades gracefully when this dataset is omitted.
```

### 3.2 Service Chatbot (`chatbot_service.py`)
1. **Méthode `_get_role_dataset_path(self, role: str, base_dir: str) -> Optional[str]` :**
   - Supporte des variables d'environnement dédiées : `DATASET_ENCADRANT_FILE`, `DATASET_STAGIAIRE_FILE`, `DATASET_RH_FILE`.
   - Résolution multi-chemins avec recherche dans `base_dir`, `DATASETS_DIR`, `final 2000` et `datasets`.
2. **Journalisation assainie dans `_load_role_dataset` :**
   - Émission d'un simple `WARNING` (au lieu d'un `ERROR` agressif) journalisant uniquement le nom de fichier et le rôle, sans chemins sensibles :
     ```python
     logger.warning(f"[CHATBOT_SERVICE] Dataset not mounted or not found for role={role}: {filename}")
     ```
3. **Dégradation gracieuse pour le rôle RH :**
   ```python
   def _answer_rh(self, q_norm: str, base_dir: str) -> Tuple[str, List[str], Dict]:
       data = self._load_role_dataset('rh', base_dir)
       if data is None:
           return (
               "Le service d'assistance RH est actuellement indisponible (dataset annuaire non configuré ou non autorisé). Veuillez contacter le support administratif.",
               [],
               {'mode': 'disabled', 'role': 'rh', 'status': 'dataset_unavailable'}
           )
   ```
4. **Dégradation gracieuse pour les rôles QA (`_answer_qa`) :**
   - Retourne un message contrôlé avec métadonnées `{'mode': 'disabled', 'status': 'dataset_unavailable'}` si un dataset est manquant, évitant toute exception non gérée.
5. **Résilience de `get_suggestions`, `autocomplete` et `get_stats` :**
   - Toutes les méthodes annexes vérifient la validité des datasets et renvoient des structures vides sans erreur si un dataset n'est pas chargé.

### 3.3 Application Principale (`app.py`)
1. **Mise à jour de `resolve_datasets_dir()` :**
   - Privilégie un répertoire contenant tous les fichiers connus, puis en repli un répertoire contenant au moins un fichier autorisé (ex: `/app`).
2. **Audit de Warmup explicite dans `init_db_and_warmup()` :**
   - Journalise clairement l'état exact des datasets :
     ```text
     [CHATBOT_WARMUP] Datasets chargés en mémoire: ['encadrant', 'stagiaire'] | Non montés ou indisponibles: ['rh']
     ```
3. **Support du paramètre `role` dans la route `/api/ask` :**
   - Priorise le rôle passé dans le payload de requête avec repli sur `current_user.role`.

---

## 4. Résultats et Preuves de Validation

### 4.1 Validation dans le conteneur Docker en cours d'exécution
Exécution directe à l'intérieur du conteneur `internship_app` (`docker compose exec app python ...`) :

```text
DIR: /app
[CHATBOT_SERVICE] Loaded 116 FR QA pairs from (Question_FR, Réponse_FR) for role=encadrant
[CHATBOT_SERVICE] Loaded 116 EN QA pairs from (question_en, answer_en) for role=encadrant
[CHATBOT_SERVICE] Embeddings cached for role=encadrant
[CHATBOT_SERVICE] Dataset loaded for role=encadrant (rows=116)
ENCADRANT: {
  'response': 'Vérifiez le besoin, le périmètre, les contraintes, les livrables et les critères de réussite...',
  'suggestions': ['J’aimerais savoir : comment valider un sujet de stage ?', 'Comment relire le rapport de stage ?', 'Comment traiter une demande d’attestation de stage ?'],
  'meta': {'role': 'encadrant', 'latency_ms': 1271, 'mode': 'embeddings-hybrid', 'top_similarity': 0.8278}
}

[CHATBOT_SERVICE] Loaded 104 FR QA pairs from (question_fr, answer_fr) for role=stagiaire
[CHATBOT_SERVICE] Loaded 104 EN QA pairs from (question_en, answer_en) for role=stagiaire
[CHATBOT_SERVICE] Embeddings cached for role=stagiaire
[CHATBOT_SERVICE] Dataset loaded for role=stagiaire (rows=104)
STAGIAIRE: {
  'response': 'Préparez les documents demandés par votre établissement et l’organisme d’accueil...',
  'suggestions': ['J’aimerais savoir : quels documents préparer avant le stage ?', 'Dois-je fournir un CV ?', 'J’aimerais savoir : dois-je fournir un CV ?'],
  'meta': {'role': 'stagiaire', 'latency_ms': 995, 'mode': 'embeddings-hybrid', 'top_similarity': 0.5799}
}

[CHATBOT_SERVICE] WARNING - [CHATBOT_SERVICE] Dataset not mounted or not found for role=rh: employes_ooredoo_5000.xlsx
RH: {
  'response': "Le service d'assistance RH est actuellement indisponible (dataset annuaire non configuré ou non autorisé). Veuillez contacter le support administratif.",
  'suggestions': [],
  'meta': {'role': 'rh', 'latency_ms': 0, 'mode': 'disabled', 'status': 'dataset_unavailable'}
}
```

### 4.2 Santé des conteneurs (`docker compose ps`)
```text
NAME                 IMAGE                    STATUS                    PORTS
internship_app       internship_app:latest    Up 25 seconds (healthy)   0.0.0.0:5000->5000/tcp
internship_db        postgres:16-alpine       Up 2 days (healthy)       5432/tcp
internship_mailpit   axllent/mailpit:latest   Up 53 minutes (healthy)   0.0.0.0:1025->1025/tcp, 0.0.0.0:8025->8025/tcp
```

### 4.3 Suite complète de non-régression (86 tests)
Exécution de l'intégralité de la suite de tests backend :
```bash
python -m unittest Tests/test_attestation_esprit_officielle.py Tests/test_role_specific_actions.py Tests/test_phase7_12_robustesse.py Tests/test_attestation_refonte.py Tests/test_esprit_emails.py Tests/test_etl_migration.py Tests/test_e2e_full_flow.py
```
**Résultat :** `Ran 86 tests in 59.013s — OK` (100% de succès, 0 échec, 0 erreur).

### 4.4 Tests unitaires dédiés au Chatbot & Datasets (8 tests)
Exécution de `test_chatbot_docker_datasets.py` :
- `test_01_resolve_datasets_dir` : Succès
- `test_02_encadrant_dataset_loads` : Succès
- `test_03_stagiaire_dataset_loads` : Succès
- `test_04_rh_graceful_degradation_when_unmounted` : Succès
- `test_05_qa_graceful_degradation_when_unmounted` : Succès
- `test_06_env_var_override_dataset_path` : Succès
- `test_07_suggestions_and_autocomplete_safe_when_missing` : Succès
- `test_08_stats_integrity` : Succès  
**Résultat :** `Ran 8 tests in 0.112s — OK`.

---

## 5. Synchronisation des Répertoires

La parité stricte a été appliquée et vérifiée entre les deux répertoires de travail :
- `/home/nacef/Projets/ESPRIT-Gestion-Stages/`
- `/home/nacef/Bureau/wetransfer_hiba_2026-07-23_1510/Hiba/`

Tous les fichiers suivants sont rigoureusement identiques :
- `compose.yaml`
- `chatbot_service.py`
- `app.py`
- `docs/CHATBOT_DATASETS_FIX_REPORT.md`
