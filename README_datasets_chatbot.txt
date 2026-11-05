DATASETS DU CHATBOT — ESPRIT Gestion des Stages
================================================

Fichiers à copier dans la racine du projet :
1. stagiaires_final.xlsx
   - FAQ bilingue FR/EN pour les stagiaires.
   - Colonnes compatibles : question_en, answer_en, question_fr, answer_fr.
   - Contient 52 thèmes avec formulations alternatives (104 lignes de questions).

2. dataset_2025_encadrants_5000.xlsx
   - FAQ bilingue FR/EN pour les encadrants.
   - Colonnes compatibles : Question_FR, Réponse_FR, question_en, answer_en.
   - Contient 58 thèmes avec formulations alternatives (116 lignes de questions).
   - Le suffixe historique « 5000 » est conservé pour la compatibilité du nom de fichier ; ce classeur ne contient pas 5 000 FAQ.

3. employes_ooredoo_5000.xlsx
   - Annuaire RH de démonstration de 5 000 lignes.
   - Colonnes reconnues par le chatbot : Prénom, Nom, Email, Position, Département.
   - Toutes les identités sont synthétiques. Les adresses utilisent le domaine réservé .invalid et ne sont pas distribuables.
   - Ce fichier n'est PAS un annuaire réel Ooredoo et ne doit pas être présenté comme tel.

Installation
------------
1. Arrêter Flask avec Ctrl+C.
2. Copier les 3 fichiers dans :
   ~/Projets/ESPRIT-Gestion-Stages/
3. Vérifier que les noms des fichiers correspondent exactement à ceux configurés dans chatbot_service.py.
   Les noms choisis suivent les noms attendus observés dans les logs de démarrage récents.
4. Redémarrer Flask et consulter les logs `[CHATBOT_SERVICE]`.
5. Tester quelques questions comme « Comment déposer mon rapport ? », « Comment organiser un point hebdomadaire ? » et « liste départements ».

Limites et précautions
----------------------
- Les réponses FAQ sont des guides généraux de démonstration, pas une publication des procédures officielles d'ESPRIT ou d'une entreprise. Faites valider les règles, délais, durées, évaluations et processus par le service compétent avant une utilisation réelle.
- Les lignes RH sont fictives et servent seulement à valider la recherche par personne, poste et département. Remplacez-les par un annuaire RH réel uniquement si vous disposez d'une autorisation et respectez les règles de confidentialité.
- Le rôle RH cherche un employé par son prénom/nom, son poste, son e-mail ou son département ; les questions/réponses RH ne sont donc pas stockées comme une FAQ, mais sous forme de lignes d'annuaire.
- Les colonnes attendues ont été alignées sur la logique du chatbot examinée. Si `role_cfg` dans votre copie locale utilise d'autres noms de fichiers, adaptez soit la configuration soit les noms de fichiers.
