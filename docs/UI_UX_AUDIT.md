# AUDIT TECHNIQUE ET FONCTIONNEL UI/UX — ESPRIT GESTION DES STAGES

Date : 25 Octobre 2026  
Auteurs : Équipe Senior (Principal Product Designer, UX/UI Academic & B2B SaaS Expert, Senior Frontend Engineer, WCAG 2.2 AA Expert, Senior QA Engineer)  
Projet : Plateforme ESPRIT — Gestion des stages  
Environnement : Flask, PostgreSQL, Vue.js 3, Vanilla JS, CSS3, ReportLab

---

## 1. Inventaire des pages, routes et templates existants

L'analyse exhaustive du code source (`app.py`, `templates/`, `static/js/app.js`, `static/css/`) révèle une architecture frontend hybride composée d'une Single Page Application (SPA) principale propulsée par Vue.js 3, complétée par des vues dédiées servies par Flask :

### Templates Jinja2 (`templates/`)

| Fichier Template | Route Flask associée | Utilisateurs / Rôles | Description & Rôle architectural |
| :--- | :--- | :--- | :--- |
| **`templates/index.html`** | `GET /` (et fallback 401) | Tous (non connectés + `stagiaire`, `encadrant`, `RH`) | Point d'ancrage SPA Vue.js 3 (`#app`). Charge `static/js/app.js`, `static/css/style.css`, `static/css/chat.css`. Gère l'authentification (connexion, inscription, mot de passe oublié) et les dashboards des rôles Stagiaire, Encadrant et RH. |
| **`templates/admin.html`** | `GET /admin` | `admin` uniquement (`@require_roles('admin')`) | Tableau de bord administratif dédié. Rendu HTML complet avec contrôleurs JavaScript vanilla et intégration Chart.js (statistiques utilisateurs, répartition, documents, KPIs). |
| **`templates/reset_password.html`** | `GET /reset-password/<token>` | Visiteurs avec jeton de réinitialisation valide | Page autonome de définition d'un nouveau mot de passe avec indicateur de force et validation client/serveur. |
| **`templates/reset_password_invalid.html`** | `GET /reset-password/<token>` | Jeton invalide ou expiré | *Anomalie détectée* : Route référencée dans `app.py` lignes 2530 et 2532 mais template inexistant sur le disque (erreur 500 potentielle en cas de jeton expiré). |

### Endpoints API RESTful (`app.py` — 54 routes actives)

- **Authentification & Session :** `/api/login`, `/api/logout`, `/api/register`, `/api/register/init`, `/api/register/verify`, `/api/register/resend`, `/api/forgot-password`, `/api/reset-password/<token>`, `/api/change-password`, `/api/change-password/init`, `/api/change-password/verify`, `/api/user`.
- **Attestations de stage :** `GET /api/attestations-stage`, `POST /api/attestation-stage`, `PUT /api/attestation-stage/<id>`, `DELETE /api/attestation-stage/<id>`, `GET /api/attestation-stage/<id>/historique`, `GET /api/attestation-stage/<id>/pdf`.
- **Rapports de stage :** `POST /api/rapport-stage`, `GET /api/rapport-stage/<stagiaire_id>`, `POST /api/rapport-stage/<stagiaire_id>/remarque`, `GET /api/rapport-stage/<stagiaire_id>/remarques`.
- **Projets & Affectations :** `GET, POST /api/projets`, `PUT, DELETE /api/projets/<id>`, `GET, POST /api/projets/<id>/stagiaires`, `DELETE /api/projets/<id>/stagiaires/<aff_id>`, `GET, POST /api/affectations`, `DELETE /api/affectations/<id>`, `GET /api/affectation-projet-stagiaire`.
- **Gestion utilisateurs RH & Encadrants :** `GET /api/users`, `PUT, DELETE /api/users/<id>`, `GET /api/mes-stagiaires`, `GET /api/stagiaires/disponibles`, `GET /api/encadrant/<id>/stagiaires`, `DELETE /api/encadrant/<enc_id>/stagiaires/<stag_id>`.
- **Administration centrale :** `GET /api/admin/overview`, `GET, POST /api/admin/users`, `DELETE /api/admin/users/<id>`, `PUT /api/admin/users/<id>/role`, `PUT /api/admin/users/<id>/password`, `GET /api/admin/stagiaires-documents`, `GET /api/admin/unassigned-stagiaires`, `GET /api/admin/missing-rapports`, `GET /api/admin/pending-attestations`, `GET /api/admin/broken-pdfs`.
- **Chatbot & Assistance IA :** `POST /api/ask`, `POST /api/chatbot/autocomplete`, `GET /api/chatbot/suggestions`, `POST /api/chatbot/feedback`, `GET /api/chatbot/stats`.
- **Stockage & Fichiers :** `POST /api/upload-pdf`, `GET /pdfs/<filename>`, `GET /api/user/<id>/dossier-status`.

---

## 2. Rôles et permissions réellement définis dans le code

Le backend implémente 4 rôles stricts et vérifiés par les décorateurs `@login_required` et `@require_roles(...)` :

```mermaid
graph TD
    User([Utilisateur Connecté]) --> Role{Rôle User}
    Role -->|admin| AdminModule[Administration Générale /admin]
    Role -->|RH| RHModule[Service des Stages & Coordination]
    Role -->|encadrant| EncadrantModule[Encadrement Pédagogique]
    Role -->|stagiaire| StagiaireModule[Espace Étudiant / Stagiaire]
```

1. **`admin` (Administrateur système) :**
   - Contrôle total des comptes (création RH/Encadrant/Stagiaire/Admin, modification de rôle, réinitialisation directe de mot de passe, suppression).
   - Accès aux métriques globales (nombre d'inscrits par rôle, projets, rapports, attestations).
   - Surveillance de conformité : détection des attestations en attente, stagiaires non affectés, rapports manquants, documents invalides.
2. **`RH` (Service des stages ESPRIT) :**
   - Supervision de l'ensemble des stagiaires et encadrants.
   - Validation, modification (établissement d'accueil, dates, sujet) ou refus motivé des attestations de stage.
   - Affectation des stagiaires aux encadrants et gestion des binômes/monômes.
   - Suivi du statut des dossiers administratifs déposés par les étudiants.
3. **`encadrant` (Tuteur / Enseignant ESPRIT) :**
   - Gestion de ses projets d'ingénierie et de recherche.
   - Affectation des stagiaires rattachés à ses projets.
   - Consultation des rapports de stage (Versions 0, 1 et 2).
   - Dépôt de remarques et feedback pédagogiques au fil de l'eau.
4. **`stagiaire` (Étudiant ESPRIT) :**
   - Consultation de son projet et de son encadrant désigné.
   - Soumission et versionnage de ses rapports de stage (v0, v1, v2).
   - Dialogue et consultation des remarques de son encadrant.
   - Dépôt d'attestation de stage avec indication de l'établissement d'accueil.
   - Téléchargement du PDF institutionnel officiel signé dès validation RH.
   - Dépôt du dossier numérique administratif.
   - Interaction avec le Chatbot d'assistance sur la FAQ des stages.

---

## 3. Fonctionnalités et workflows par rôle

### A. Workflow Attestation de Stage (Stagiaire → RH → Édition PDF)
1. **Demande :** Le stagiaire remplit le formulaire (Établissement d'accueil obligatoire, Type de stage, Sujet, Dates début/fin, CIN).
2. **Validation métier :** Cohérence des durées (Été = 60 jours ± 2, Technicien = 30 jours ± 2, PFE = 180 jours ± 5). Statut initial : `en attente`.
3. **Notification :** Alerte email transmise aux coordinateurs RH.
4. **Traitement RH :** Le responsable RH examine la demande, peut rectifier l'établissement ou les données, puis valide (`traitée`) ou refuse avec motif obligatoire.
5. **Délivrance :** Génération ReportLab A4 portrait avec logo officiel ESPRIT Ariana, horodatage, mention légale et signature du Directeur Fondateur. Téléchargement immédiat et transmission email.

### B. Workflow Rapport de Stage (Stagiaire ↔ Encadrant)
1. **Dépôt v0 / v1 / v2 :** Le stagiaire verse son document PDF et titre de version.
2. **Consultation Encadrant :** L'encadrant accède aux versions déposées et consulte le document.
3. **Remarques & Itérations :** L'encadrant saisit ses annotations techniques. L'étudiant peut répondre et apporter des clarifications.

### C. Workflow Affectation (RH → Encadrant → Projet)
1. Le RH affecte un stagiaire disponible à un enseignant encadrant.
2. L'encadrant affecte le stagiaire à l'un de ses projets de recherche ou d'ingénierie.

---

## 4. Composants réutilisables déjà présents

- **Cartes conteneurs (`.card`, `.card-header`, `.card-body`) :** Présentes dans `style.css` et `admin.html`.
- **Badges de statut (`.badge`, `.role-badge`) :** Variantes pour chaque état (en attente, traitée, refusée, rôles).
- **Tableaux de données (`.table`, `.table-responsive`) :** Base tabulaire Bootstrap-like.
- **Formulaires (`.form-group`, `.form-control`, `.input-icon-wrap`) :** Inputs avec icônes.
- **Widget Chatbot (`.chat-widget`, `.chat-window`) :** Bulle flottante avec panneau de questions/réponses interactif.
- **Modales (`.modal-backdrop`, `.modal-dialog`) :** Modales d'édition d'attestation, mot de passe et remarques.

---

## 5. Problèmes UX/UI constatés

### Problème 1 : Absence de Topbar et Navigation en Défilement Infini
- **Constat :** Dans `static/js/app.js`, les sections pour RH, Encadrants et Stagiaires sont empilées dans une unique colonne verticale sans fin. Cliquer sur un lien de la barre latérale déclenche simplement un `scrollIntoView`. L'utilisateur perd le contexte de sa position, n'a pas de fil d'Ariane (`Breadcrumbs`) et ne dispose d'aucune barre supérieure d'application pour les actions rapides.
- **Impact :** Fatigue cognitive, navigation lente, sentiment d'une page monolithique désorganisée plutôt que d'un véritable progiciel SaaS.

### Problème 2 : Bouton de Thème Flottant et Éléments Visuels Incongrus
- **Constat :** Le bouton de basculement de thème est positionné en `position: fixed; top: 12px; right: 16px; z-index: 1200` et utilise des emojis (`🌞/🌜`). Il chevauche le contenu lors du défilement et empiète sur les modales.
- **Impact :** Aspect amateur, risque de clics involontaires sur petits écrans, non-respect de l'interdiction des emojis applicatifs.

### Problème 3 : Problèmes de Contraste et Accessibilité (WCAG 2.2 AA)
- **Constat :**
  - `--esprit-red: #ED1C24` utilisé sur texte blanc ou en couleur de texte sur fond blanc présente un ratio de contraste de **3.99:1**, inférieur au seuil WCAG 2.2 AA de **4.5:1** pour le texte courant.
  - `--text-muted: #9CA3AF` sur fond blanc présente un ratio de **2.80:1** (fortement insuffisant).
  - Les champs de formulaires ne disposent pas tous d'un attribut `id` relié au `for` du label.
  - Les contours de focus clavier (`outline`) sont supprimés ou peu visibles.
- **Impact :** Inaccessibilité pour les utilisateurs malvoyants, navigation clavier incertaine, rejet lors d'un audit de conformité légale.

### Problème 4 : Prolifération de Styles Inline et Rupture du Mode Sombre
- **Constat :** Des dizaines d'éléments dans `app.js` portent des styles inline en dur (`style="background:#ffffff; color:#1e293b; border-left:6px solid #ED1C24..."`) avec des écouteurs JavaScript `onmouseover`/`onmouseout` hardcodés.
- **Impact :** Rupture complète du mode sombre (cartes qui restent blanches avec texte illisible), code difficile à maintenir, non-séparation des responsabilités.

### Problème 5 : Tableaux non Responsives et Absence de Filtres Avancés
- **Constat :** Les tableaux d'attestations, de stagiaires, d'encadrants et d'affectations s'étirent sans limitation. Sur mobile ou tablette, ils créent un débordement horizontal de la page entière. L'absence de recherche textuelle rapide sur certaines listes oblige à parcourir des dizaines de lignes à l'œil nu.
- **Impact :** Inutilisabilité sur smartphone et tablette, perte de temps pour les coordinateurs administratifs.

### Problème 6 : Discordance Graphique entre `admin.html` et l'Application Principale
- **Constat :** Le tableau de bord administrateur dispose de sa propre feuille de styles embarquée, d'un layout différent et d'une disposition qui ne partage pas les mêmes standards visuels que le reste de l'application.
- **Impact :** Sentiment de rupture visuelle totale lors du passage d'un rôle à l'autre.

---

## 6. Risques de régression identifiés

1. **Régression sur les identifiants du DOM (`id`) :** Les tests et scripts s'appuient sur des ancres précises (`id="attestations"`, `id="dashboard"`, `id="affectations"`, etc.). La refonte doit impérativement préserver ces identifiants.
2. **Régression sur les routes API :** Aucun renommage d'endpoint ni modification de payload JSON ne doit être introduit.
3. **Régression sur le modèle d'attestation PDF :** La fonction `_generate_attestation_stage_pdf` et les champs obligatoires (notamment `organisation`) doivent rester strictement intacts.
4. **Régression sur la réactivité Vue.js 3 :** Les variables réactives (`ref`, `reactive`, `computed`) de `setup()` dans `app.js` doivent continuer d'alimenter les formulaires et les tableaux sans altération des liaisons bidirectionnelles (`v-model`).

---

## 7. Plan de refonte priorisé

```
┌────────────────────────────────────────────────────────────────────────┐
│ PHASES DE REFONTE UI/UX                                                │
├────────────────────────────────────────────────────────────────────────┤
│ 1. DESIGN SYSTEM & TOKENS (CSS)                                        │
│    • Définition des variables centralisées (Palette ESPRIT conforme    │
│      WCAG AA, neutres, surfaces, espacements, rayons, ombres).         │
│    • Élimination des couleurs héritées Ooredoo et des emojis.          │
│    • Focus rings haute visibilité et support prefers-reduced-motion.   │
├────────────────────────────────────────────────────────────────────────┤
│ 2. APPLICATION SHELL & NAVIGATION UNIFIÉE                              │
│    • Sidebar moderne, rétractable, avec logo officiel ESPRIT.          │
│    • Topbar d'application professionnelle avec titre dynamique,        │
│      breadcrumbs, menu utilisateur contextuel et toggle thème intégré. │
│    • Navigation par vues ciblées + ancres d'accès direct.              │
├────────────────────────────────────────────────────────────────────────┤
│ 3. DASHBOARDS PAR RÔLE (VUE.JS + ADMIN)                                │
│    • Stagiaire : parcours d'accueil, statut du dossier, timeline.      │
│    • Encadrant : gestion de projets, suivi des rapports et feedback.   │
│    • RH : pilotage des attestations, filtres rapides, affectations.    │
│    • Admin : modernisation des KPIs, Chart.js et gestion des comptes.  │
├────────────────────────────────────────────────────────────────────────┤
│ 4. TABLEAUX, FORMULAIRES & MODALES RESPONSIVES                         │
│    • Barre de recherche globale et filtres segmentés par statut.       │
│    • Badges sémantiques haute lisibilité (icône + texte).              │
│    • Modales accessibles (rôles ARIA, fermeture clavier, focus trap).  │
├────────────────────────────────────────────────────────────────────────┤
│ 5. VALIDATION, TESTS & LIVRABLES                                       │
│    • Exécution de la suite complète de non-régression.                 │
│    • Validation de la compatibilité responsive (mobile, tablette, PC). │
│    • Rapport final d'implémentation détaillé.                          │
└────────────────────────────────────────────────────────────────────────┘
```

