# Guide de Déploiement et d'Exécution sur Windows
## ESPRIT — Gestion des Stages & Chatbot IA

Ce guide détaille la mise en service de l'application sur un poste **Windows** (avec **VS Code** et **Docker Desktop**), à partir de l'archive ou du dossier livré depuis un poste Linux Fedora.

---

## 1. Principes d'architecture & Portabilité

- **Zéro installation locale de runtime** : Vous n'avez pas besoin d'installer Python, pip, PostgreSQL, ni de compiler des dépendances C/C++ sur votre PC Windows.
- **Conteneurisation totale** : L'application web Flask, la base de données PostgreSQL 16 et le serveur de capture d'e-mails Mailpit s'exécutent entièrement dans des conteneurs Linux isolés via Docker.
- **Réseau privé et sécurité** : Les conteneurs communiquent à travers un réseau privé dédié (`internship_network`). Le port de PostgreSQL (5432) n'est pas exposé sur la machine hôte pour éviter tout conflit avec une éventuelle base PostgreSQL déjà installée sur Windows.
- **Compatibilité des fins de ligne (CRLF / LF)** : Le Dockerfile et les scripts de démarrage normalisent automatiquement les retours à la ligne pour parer aux particularités du système de fichiers Windows.

---

## 2. Prérequis sur le poste Windows

1. **Docker Desktop pour Windows**
   - Téléchargé et installé depuis le site officiel de Docker.
   - S'assurer que le backend **WSL 2** (Windows Subsystem for Linux) est activé dans les paramètres de Docker Desktop (*Settings > General > Use the WSL 2 based engine*).
   - Docker Desktop doit être démarré (icône de la baleine stable dans la barre des tâches).

2. **Visual Studio Code (VS Code)** *(recommandé)*
   - Extensions conseillées :
     - *Docker* (Microsoft)
     - *WSL* (Microsoft)

3. **Terminal**
   - PowerShell 7+, Windows PowerShell ou le terminal intégré de VS Code.

---

## 3. Structure du projet livré

```text
├── compose.yaml              # Définition des services Docker (app, db, mailpit)
├── Dockerfile                # Recette de construction de l'image de l'application
├── entrypoint.sh             # Script d'initialisation et de warmup
├── .env.docker.example       # Modèle de configuration prêt à l'emploi
├── scripts/
│   └── migrate_sqlite_to_postgres.py  # Script ETL de reprise des données SQLite
├── GUIDE_LIVRAISON_WINDOWS.md         # Le présent guide
└── app.py, static/, templates/        # Code source et interface web
```

---

## 4. Deux modes de démarrage au choix

### Mode A — Démarrage hors-ligne avec images préconstruites
*Utilisez ce mode si l'archive multi-images `internship_docker_images.tar.gz` vous a été fournie.*

L'archive regroupe l'intégralité des 3 images nécessaires au projet pour fonctionner sans aucun accès à Docker Hub ou PyPI :
1. `internship_app:latest` (Application web ESPRIT, dépendances Python, modèle d'embedding)
2. `postgres:16-alpine` (Moteur de base de données relationnelle PostgreSQL)
3. `axllent/mailpit:latest` (Serveur SMTP local et interface web de capture d'e-mails)

**Étapes de déploiement :**
1. Ouvrez un terminal dans le dossier du projet dans VS Code.
2. Chargez l'ensemble des 3 images Docker :
   ```powershell
   docker load -i internship_docker_images.tar.gz
   ```
3. Initialisez le fichier de configuration locale :
   ```powershell
   Copy-Item .env.docker.example .env.docker
   ```
4. Lancez l'ensemble des services (Compose utilisera directement les images locales chargées) :
   ```powershell
   docker compose up -d
   ```
5. Suivez le démarrage des conteneurs :
   ```powershell
   docker compose logs -f
   ```

---

### Mode B — Reconstruction locale via Docker Compose
*Utilisez ce mode si vous disposez uniquement des sources et souhaitez compiler l'image directement sur votre machine.*

1. Ouvrez le dossier dans VS Code.
2. Créez votre fichier de variables d'environnement :
   ```powershell
   Copy-Item .env.docker.example .env.docker
   ```
3. Construisez l'image et démarrez les services :
   ```powershell
   docker compose up --build -d
   ```
   *(La première construction télécharge les couches Debian, les dépendances et provisionne le modèle d'embedding dans le cache interne de l'image).*
4. Vérifiez les journaux de démarrage :
   ```powershell
   docker compose logs -f
   ```

---

## 5. Accès aux interfaces

Une fois les services démarrés et les sondes de santé (*healthchecks*) au vert :

| Service | URL dans le navigateur | Description |
| :--- | :--- | :--- |
| **Application Web ESPRIT** | [http://localhost:5000](http://localhost:5000) | Portail de gestion des stages, validation RH et chatbot IA |
| **Mailpit (Emails de test)** | [http://localhost:8025](http://localhost:8025) | Boîte de réception capturant tous les e-mails émis par l'application |
| **Sonde de santé (Healthcheck)**| [http://localhost:5000/api/health](http://localhost:5000/api/health) | Vérification JSON de l'état de l'application et de la base de données |

---

## 6. Configuration & Mots de passe (`.env.docker`)

Le fichier `.env.docker` contient les paramètres opérationnels. Les paramètres par défaut permettent un démarrage immédiat sans modification.

### Caractères spéciaux dans les mots de passe
Si vous personnalisez `POSTGRES_PASSWORD` avec des caractères spéciaux (par exemple `@`, `#`, `:`, `!`, `%`), l'application gère automatiquement l'encodage URL sécurisé sans nécessiter d'ajustement manuel de `DATABASE_URL`.

### Gestion des e-mails
- Par défaut, `MAIL_SUPPRESS_SEND=true` : aucun e-mail externe n'est envoyé.
- Pour tester l'envoi et visualiser les attestations et notifications envoyées aux étudiants et encadrants, configurez dans `.env.docker` :
  ```ini
  MAIL_SUPPRESS_SEND=false
  MAIL_SERVER=mailpit
  MAIL_PORT=1025
  MAIL_USE_TLS=false
  MAIL_USE_SSL=false
  ```
  Consultez ensuite les e-mails reçus en ouvrant `http://localhost:8025`.

---

## 7. Persistance des données et sauvegardes

Toutes les données sont persistées de manière sécurisée dans des volumes Docker nommés indépendants du cycle de vie des conteneurs :
- `internship_postgres_data` : Données PostgreSQL (utilisateurs, projets, affectations, attestations, journaux d'audit).
- `internship_app_storage` : Fichiers PDF et documents générés.
- `internship_app_logs` : Journaux applicatifs.

### Sauvegarder la base de données PostgreSQL
Depuis PowerShell sur Windows :
```powershell
docker exec -t internship_db pg_dump -U appuser internship_mgmt > backup_esprit.sql
```

### Restaurer une sauvegarde
```powershell
Get-Content backup_esprit.sql | docker exec -i internship_db psql -U appuser internship_mgmt
```

---

## 8. Migration de données SQLite existantes (Optionnel)

Si vous disposez d'un ancien fichier SQLite historique (ex: `chatbot_auth.db`) et souhaitez importer l'intégralité de son contenu dans PostgreSQL :

1. Vous pouvez exécuter le script ETL sécurisé fourni depuis l'intérieur du conteneur applicatif :
   ```powershell
   # 1. Copier le fichier SQLite dans le conteneur
   docker cp ./instance/chatbot_auth.db internship_app:/tmp/chatbot_auth.db

   # 2. Exécuter une simulation sans risque (dry-run)
   docker exec -it internship_app python scripts/migrate_sqlite_to_postgres.py --sqlite-path /tmp/chatbot_auth.db --dry-run

   # 3. Exécuter l'import réel avec réalignement automatique des séquences
   docker exec -it internship_app python scripts/migrate_sqlite_to_postgres.py --sqlite-path /tmp/chatbot_auth.db --truncate
   ```
2. Le script respecte l'ordre topologique des clés étrangères, convertit les types (booléens, dates) et réinitialise automatiquement les séquences PostgreSQL (`setval`).

---

## 9. Commandes utiles au quotidien

| Action | Commande PowerShell |
| :--- | :--- |
| **Arrêter l'application** | `docker compose stop` |
| **Redémarrer les conteneurs** | `docker compose restart` |
| **Arrêter et supprimer les conteneurs** *(garde les données)* | `docker compose down` |
| **Voir l'état des conteneurs et leur santé** | `docker compose ps` |
| **Consulter les journaux en temps réel** | `docker compose logs -f app` |
| **Ouvrir un shell dans le conteneur app** | `docker exec -it internship_app /bin/bash` |
| **Réinitialiser complètement l'environnement** *(ATTENTION: supprime les volumes)* | `docker compose down -v` |

---

## 10. Dépannage & Questions fréquentes sur Windows

### 1. « Docker daemon is not running »
- Vérifiez que Docker Desktop est bien lancé sous Windows et que l'icône dans la zone de notification n'affiche pas d'erreur.

### 2. « Port 5000 is already in use »
- Si une autre application sur votre machine utilise déjà le port 5000, vous pouvez modifier le port exposé dans `compose.yaml` :
  ```yaml
  ports:
    - "5001:5000"
  ```
  L'application sera alors accessible sur `http://localhost:5001`.

### 3. Erreur de fins de ligne CRLF (`/bin/sh^M: bad interpreter`)
- Si vous avez édité `entrypoint.sh` avec un éditeur Windows sans conserver les fins de ligne UNIX (LF), Dockerfile exécute automatiquement `sed -i 's/\r$//' /app/entrypoint.sh` lors du build. En cas de montage direct, convertissez le fichier en LF via VS Code (cliquez sur `CRLF` en bas à droite de la barre d'état et choisissez `LF`).

### 4. Accès à la base PostgreSQL depuis un client graphique (DBeaver, pgAdmin)
- Par mesure de sécurité, le port 5432 n'est pas exposé sur la machine hôte. Si vous souhaitez vous y connecter directement depuis Windows, décommentez temporairement dans `compose.yaml` :
  ```yaml
  ports:
    - "127.0.0.1:5432:5432"
  ```
  Puis redémarrez avec `docker compose up -d db`.
