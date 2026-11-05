# Guide de Déploiement Local Docker & Docker Compose

Ce guide décrit la configuration, la validation et l'exécution conteneurisée de la plateforme de gestion des stages avec PostgreSQL 16 et un service de capture d'emails local (Mailpit).

---

## 1. Prérequis Système

- **Docker Engine** : version 24.0+ (validé avec Docker 29.1+)
- **Docker Compose** : version 2.20+ (validé avec Docker Compose v2.40+)
- **Système d'exploitation** : Linux, macOS ou Windows avec WSL2

---

## 2. Architecture des Services

Le fichier [`compose.yaml`](compose.yaml) orchestre trois conteneurs isolés :

| Service | Conteneur | Image / Build | Rôle | Ports exposés |
| :--- | :--- | :--- | :--- | :--- |
| **`app`** | `internship_app` | Build local ([`Dockerfile`](Dockerfile)) | Application Flask exécutée via Gunicorn (non-root `appuser`, 2 workers, 4 threads). | `5000:5000` |
| **`db`** | `internship_db` | `postgres:16-alpine` | Base de données relationnelle principale avec vérification d'état (`pg_isready`). | `5432:5432` |
| **`mailpit`** | `internship_mailpit` | `axllent/mailpit:latest` | Serveur SMTP local de test avec interface Web pour inspecter les emails envoyés sans risque d'émission réelle. | `1025:1025` (SMTP), `8025:8025` (Web UI) |

---

## 3. Configuration de l'Environnement (`.env.docker`)

Ne réutilisez **jamais** le fichier `.env` local pour Docker. Créez un fichier dédié à partir de l'exemple fourni :

```bash
cp .env.docker.example .env.docker
```

Éditez `.env.docker` pour ajuster les variables sensibles :
- `SECRET_KEY` : Clé secrète de session cryptographique.
- `POSTGRES_PASSWORD` : Mot de passe de la base PostgreSQL.
- `MAIL_SUPPRESS_SEND` :
  - `true` (par défaut) : Bloque en mémoire tout envoi d'email (sécurité maximale).
  - `false` : Redirige les emails vers le serveur Mailpit local (`http://localhost:8025`).

> [!IMPORTANT]
> Ne versionnez jamais le fichier `.env.docker` contenant de vrais mots de passe. Il est exclu par le fichier `.dockerignore`.

> [!WARNING]
> **Précédence des variables d'environnement dans Docker Compose** :
> Par défaut, Docker Compose lit le fichier `.env` situé à la racine du projet s'il existe (qui correspond à la configuration locale sans conteneur).
> Si vous omettez l'option `--env-file .env.docker`, Docker Compose interpolera les variables `${VAR}` à partir de votre `.env` local hôte plutôt que du fichier Docker dédié.
> Pour garantir une isolation absolue et reproductible, spécifiez **toujours explicitement** `--env-file .env.docker` dans toutes vos commandes Docker Compose (ex: `docker compose --env-file .env.docker up -d`).

---

## 4. Validation Statique de la Configuration

Avant de construire ou de lancer les conteneurs, vérifiez la syntaxe et l'interpolation des variables :

```bash
docker compose --env-file .env.docker.example config
```

Cette commande affiche la configuration YAML résolue sans créer de conteneur ni modifier l'hôte.

---

## 5. Construction et Lancement des Services

### A. Construire l'image applicative
L'image pré-télécharge le modèle d'embeddings `sentence-transformers/all-MiniLM-L6-v2` lors du build pour garantir une exécution 100% hors-ligne au runtime :

```bash
docker compose --env-file .env.docker build
```

### B. Démarrer les services en arrière-plan
```bash
docker compose --env-file .env.docker up -d
```

L'ordre de démarrage est garanti :
1. `db` démarre et initialise PostgreSQL.
2. `app` attend que la sonde de santé (`pg_isready`) de `db` passe à l'état `healthy`.
3. Le script d'entrée `entrypoint.sh` initialise le schéma SQLAlchemy via `init_db_and_warmup()`.
4. Gunicorn prend le relais pour servir les requêtes HTTP.

### C. Vérifier l'état de santé
```bash
docker compose --env-file .env.docker ps
```
L'application expose une sonde de santé HTTP sur `http://localhost:5000/api/health`.

---

## 6. Surveillance des Logs

- **Tous les services** :
  ```bash
  docker compose --env-file .env.docker logs -f
  ```
- **Application Flask uniquement** :
  ```bash
  docker compose --env-file .env.docker logs -f app
  ```
- **Base de données PostgreSQL** :
  ```bash
  docker compose --env-file .env.docker logs -f db
  ```

---

## 7. Persistance des Données et Volumes

Trois volumes persistants nommés gèrent le cycle de vie des données :

| Nom du Volume | Point de montage | Données conservées |
| :--- | :--- | :--- |
| `internship_postgres_data` | `/var/lib/postgresql/data` | Données de la base PostgreSQL (utilisateurs, projets, affectations). |
| `internship_app_storage` | `/app/storage` | Rapports PDF générés, attestations de stage, cache de feedback. |
| `internship_app_logs` | `/app/logs` | Fichier journal applicatif tournant (`app.log`). |

### Arrêt classique vs Suppression des données
- **Arrêt standard** (préserve les données, les utilisateurs et les fichiers) :
  ```bash
  docker compose --env-file .env.docker down
  ```
- **Suppression délibérée des données** (À n'utiliser QUE pour réinitialiser complètement l'environnement) :
  ```bash
  docker compose --env-file .env.docker down -v
  ```
  > [!CAUTION]
  > L'option `-v` supprime définitivement tous les enregistrements de la base de données et les fichiers déposés. Ne l'utilisez jamais comme étape de dépannage courante.

---

## 8. Limitations Connues et Transition ESPRIT

1. **Exclusion des jeux de données privés Ooredoo** :
   - Par mesure de sécurité et de conformité RGPD, les fichiers Excel confidentiels du personnel Ooredoo et les anciens classeurs sont exclus de l'image Docker via `.dockerignore`.
   - L'application démarre normalement sans ces fichiers. Pour activer les réponses de FAQ métier pour ESPRIT, placez les jeux de données approuvés dans un répertoire local (ex. `./datasets/`) et montez-le en lecture seule en décommentant la ligne correspondante dans `compose.yaml` :
     ```yaml
     volumes:
       - ./datasets:/app/datasets:ro
     ```
     et en renseignant `DATASETS_DIR=/app/datasets` dans `.env.docker`.

2. **Mode Fail-Closed PostgreSQL** :
   - En mode Docker (`DOCKER_MODE=true` et `REQUIRE_POSTGRES=true`), la bascule silencieuse vers SQLite est désactivée. Si PostgreSQL n'est pas joignable, l'application s'arrête avec une erreur explicite plutôt que de corrompre les données locales.

3. **Sécurité des Emails** :
   - Par défaut, `MAIL_SUPPRESS_SEND=true` bloque toute émission SMTP.
   - En activant Mailpit, les emails peuvent être consultés sur l'interface graphique locale : [http://localhost:8025](http://localhost:8025).
