# Guide d'Installation et d'Utilisation sous Windows
## Projet : ESPRIT — Gestion des Stages & Chatbot IA

Ce guide complet est destiné à un utilisateur travaillant sous **Windows 10 ou 11 avec VS Code**. Il permet de mettre en service et d'exploiter l'application complète sans nécessiter l'installation directe de Python ou de PostgreSQL sur le système Windows hôte.

---

## A. Prérequis

Avant de démarrer, assurez-vous de disposer des éléments suivants :

1. **Système d'exploitation** : Windows 10 (64-bit : Professionnel, Entreprise ou Famille version 21H2+) ou Windows 11.
2. **Docker Desktop pour Windows** :
   - Téléchargé et installé depuis le site officiel de Docker.
   - Lors de l'installation, assurez-vous de cocher l'option **« Use WSL 2 instead of Hyper-V »**.
   - Ouvrez Docker Desktop, accédez aux paramètres (*icône d'engrenage > General*), et vérifiez que la case **« Use the WSL 2 based engine »** est bien activée.
   - L'icône de la baleine dans la barre des tâches doit être stable et verte (indiquant que Docker est prêt).
3. **Visual Studio Code (VS Code)** :
   - Recommandé pour ouvrir le projet et utiliser le terminal intégré (PowerShell).
   - Extensions recommandées (optionnelles) : *Docker* (Microsoft), *WSL* (Microsoft).
4. **Zéro installation locale de base de données ou de runtime** :
   - **Vous n'avez PAS besoin d'installer Python, pip, ni PostgreSQL sur votre machine Windows**. Tout s'exécute dans des conteneurs Linux isolés orchestrés par Docker.

---

## B. Préparer le Projet

1. **Extraction de l'archive** :
   - Extrayez l'archive `ESPRIT-Gestion-Stages-Windows.zip` dans un répertoire simple de votre choix, par exemple :
     `C:\Projets\ESPRIT-Gestion-Stages`
   - *Conseil : Évitez les chemins comportant des espaces ou des caractères spéciaux accentués.*

2. **Ouverture dans VS Code** :
   - Lancez VS Code.
   - Cliquez sur **Fichier > Ouvrir le dossier...** et sélectionnez le dossier extrait `C:\Projets\ESPRIT-Gestion-Stages`.

3. **Comprendre les fichiers clés du projet** :
   - `compose.yaml` : Fichier chef d'orchestre définissant les 3 services conteneurisés (`app`, `db`, `mailpit`), leurs volumes et leur réseau privé isolé.
   - `Dockerfile` : Recette de construction de l'image de l'application Flask, configurée avec utilisateur non-root (`appuser`), environnement virtuel et dépendances.
   - `entrypoint.sh` : Script de démarrage automatisé qui attend la disponibilité effective de PostgreSQL avant d'initialiser le schéma et de lancer le serveur.
   - `.env.docker.example` : Gabarit de configuration prêt à l'emploi avec des valeurs par défaut sécurisées.
   - `app.py`, `templates/`, `static/` : Code source du backend Flask et interface utilisateur.
   - `scripts/migrate_sqlite_to_postgres.py` : Script ETL optionnel permettant d'importer d'anciennes données SQLite historiques vers PostgreSQL si nécessaire.

4. **Initialisation de la configuration locale** :
   - Ouvrez un terminal PowerShell dans VS Code (**Terminal > Nouveau terminal**).
   - Copiez le fichier d'exemple pour créer votre fichier de configuration local :
     ```powershell
     Copy-Item .env.docker.example .env.docker
     ```
   - Le fichier `.env.docker` contient les paramètres opérationnels. Les paramètres par défaut sont préconfigurés pour un fonctionnement immédiat.
   - *Règle de sécurité : Ne partagez jamais vos mots de passe ou secrets en clair.*

---

## C. Démarrer l'Application

Dans le terminal PowerShell de VS Code, exécutez les commandes suivantes dans l'ordre :

### 1. Vérifier que Docker fonctionne
```powershell
docker version
docker compose version
```
*Ces commandes doivent renvoyer la version du moteur Docker et de Docker Compose v2 sans erreur de communication avec le démon.*

### 2. Construire et lancer les conteneurs
```powershell
docker compose up --build -d
```
*Explication : Docker Compose va télécharger les images officielles de PostgreSQL 16 et Mailpit, compiler l'image de l'application Flask dans l'environnement Linux WSL2 (avec mise en cache du modèle de chatbot), créer le réseau privé et démarrer les conteneurs en tâche de fond (`-d`).*

### 3. Vérifier l'état d'exécution
```powershell
docker compose ps
```
*Vérifiez que les trois conteneurs (`internship_app`, `internship_db`, `internship_mailpit`) affichent le statut `Up` et que les sondes de santé indiquent `healthy`.*

### 4. Consulter les journaux de démarrage
```powershell
docker compose logs --tail=100 app db mailpit
```
*Vous devez observer l'initialisation de PostgreSQL, la confirmation de connexion de l'application (`[DB] Connexion PostgreSQL établie et validée avec succès`), puis le lancement de Gunicorn.*

### 5. Vérifier la sonde de santé applicative
Ouvrez votre navigateur web à l'adresse :
[http://localhost:5000/api/health](http://localhost:5000/api/health)

La réponse JSON doit confirmer :
```json
{
  "status": "healthy",
  "database": {
    "status": "connected",
    "engine": "postgresql"
  }
}
```

---

## D. Utilisation de l'Application

Une fois les services démarrés :

| Service | URL dans le navigateur | Description |
| :--- | :--- | :--- |
| **Portail Web ESPRIT** | [http://localhost:5000](http://localhost:5000) | Gestion des stages, interface RH, encadrants, étudiants et chatbot |
| **Capture d'Emails (Mailpit)** | [http://localhost:8025](http://localhost:8025) | Interface web pour visualiser tous les e-mails de notification émis |
| **Sonde de santé JSON** | [http://localhost:5000/api/health](http://localhost:5000/api/health) | État opérationnel de l'API et connexion PostgreSQL |

### Fonctionnalités métier disponibles :
1. **Inscription et connexion** :
   - Création de compte stagiaire depuis l'interface publique.
   - Authentification sécurisée par rôles : `stagiaire`, `encadrant`, `rh`, `admin`.
2. **Gestion des stages et projets** :
   - Dépôt de sujets, affectation stagiaire-encadrant et stagiaire-projet.
   - Soumission de rapports de stage avec gestion des versions et commentaires des encadrants.
3. **Attestations de stage et sécurité** :
   - Demande d'attestation avec champ `sujet` explicite.
   - Circuit de validation strict par les RH.
   - **Protection documentaire** : Téléchargement du PDF formellement interdit tant que l'attestation est en attente ou refusée.
   - Traçabilité intégrale dans l'historique d'audit et suppression logique (*soft delete*).
4. **Chatbot IA d'assistance aux stages** :
   - Accessible via le volet conversationnel sur l'interface.

### Diagnostic d'un conteneur arrêté :
Si un conteneur semble inactif :
```powershell
docker compose ps -a
docker compose logs --tail=50 app
```

### Redémarrage sans effacer les données :
```powershell
docker compose restart
```

---

## E. Persistance des Données et Sauvegardes

Toutes les données sont stockées de façon sécurisée dans des volumes Docker nommés gérés par Docker Desktop sur WSL2 :
- `internship_postgres_data` : Tables PostgreSQL (utilisateurs, attestations, projets, journaux d'audit).
- `internship_app_storage` : Fichiers PDF et documents générés.
- `internship_app_logs` : Fichiers journaux applicatifs.

### 1. Sauvegarder la base de données PostgreSQL
Depuis le terminal PowerShell :
```powershell
docker exec -t internship_db pg_dump -U appuser internship_mgmt > backup_esprit.sql
```

### 2. Restaurer une sauvegarde
```powershell
Get-Content backup_esprit.sql | docker exec -i internship_db psql -U appuser internship_mgmt
```

### 3. Arrêter proprement les services (en conservant les données)
```powershell
docker compose stop
```
*ou*
```powershell
docker compose down
```
*(Cette commande arrête les conteneurs mais conserve intacts tous vos volumes et données).*

### 4. Mettre à jour le code et reconstruire
```powershell
docker compose up --build -d
```

### 5. Vérifier les volumes utilisés
```powershell
docker volume ls
```

> [!CAUTION]
> **AVERTISSEMENT CRITIQUE SUR LA COMMANDE `docker compose down -v`** :
> Ne lancez **JAMAIS** la commande `docker compose down -v` pour un dépannage ordinaire.
> Le drapeau `-v` supprime définitivement tous les volumes Docker du projet et **effacera irrémédiablement l'ensemble des données de la base PostgreSQL**.

---

## F. Dépannage & Questions Fréquentes

### 1. Docker Desktop affiche « Docker daemon is not running »
- Ouvrez le menu Démarrer de Windows, cherchez **Docker Desktop** et lancez-le.
- Attendez que l'icône de la baleine dans la barre des tâches devienne verte et stable.
- Si le moteur WSL2 ne démarre pas, ouvrez PowerShell en tant qu'administrateur et exécutez : `wsl --update`.

### 2. Conflit de port hôte (ex: « Port 5000 is already in use »)
- Si une autre application sur votre PC utilise déjà le port 5000, ouvrez `compose.yaml` dans VS Code et modifiez la ligne sous `app.ports` :
  ```yaml
  ports:
    - "5001:5000"
  ```
  L'application sera alors accessible sur [http://localhost:5001](http://localhost:5001).

### 3. Erreur de connexion PostgreSQL
- Le port 5432 de PostgreSQL est volontairement confiné dans le réseau Docker interne (`internship_network`) pour éviter toute collision avec un éventuel PostgreSQL installé sur votre Windows. Les conteneurs communiquent via le nom d'hôte interne `db`.
- Vérifiez la santé de la base avec :
  ```powershell
  docker compose exec db pg_isready -U appuser -d internship_mgmt
  ```

### 4. Échec du healthcheck applicatif
- Consultez les logs de l'application :
  ```powershell
  docker compose logs app
  ```
- Si l'initialisation a échoué, vérifiez que le mot de passe dans `.env.docker` correspond bien aux variables attendues.

### 5. Problème de retour à la ligne CRLF sous Windows
- Si vous éditez des scripts shell sous Windows, assurez-vous que les fins de ligne restent au format UNIX (LF). Le `Dockerfile` exécute automatiquement une normalisation `sed -i 's/\r$//'` pour éviter l'erreur `/bin/sh^M: bad interpreter`.

---

## G. Périmètre de Validation & Limites Connues

| Composant | Statut de validation | Remarques |
| :--- | :---: | :--- |
| **Logique métier Flask & API** | **Validé (100%)** | 39 tests unitaires et de régression réussis. |
| **Sécurité des attestations & Audit** | **Validé (100%)** | Téléchargement bloqué si en attente/refusé, traçabilité d'audit active. |
| **Schéma PostgreSQL & Idempotence** | **Validé (100%)** | Types stricts `TIMESTAMP`, `BOOLEAN NOT NULL DEFAULT FALSE`. |
| **PostgreSQL moteur unique** | **Validé (100%)** | Fallback SQLite supprimé ; démarrage refusé sans PostgreSQL. |
| **Script ETL d'import SQLite (optionnel)**| **Validé (100%)** | Testé en mode `--dry-run` et validé par tests unitaires dédiés. |
| **Exécution conteneurisée sous Windows** | **À valider sur Windows cible** | Nécessite l'exécution finale des commandes `docker compose up --build -d` sur le PC Windows doté de Docker Desktop + WSL2. |
