#!/usr/bin/env bash
# ==============================================================================
# scripts/export_docker_images.sh
# Export reproductible des images Docker pour livraison Windows
# ==============================================================================

set -euo pipefail

DEST_DIR="${1:-.}"
ARCHIVE_NAME="internship_docker_images.tar.gz"
DEST_PATH="$DEST_DIR/$ARCHIVE_NAME"

echo "========================================================================"
echo "EXPORT DES IMAGES DOCKER POUR LIVRAISON HORS-LIGNE (WINDOWS)"
echo "Destination : $DEST_PATH"
echo "========================================================================"

# Vérification de l'existence des images
IMAGES=("internship_app:latest" "postgres:16-alpine" "axllent/mailpit:latest")
for img in "${IMAGES[@]}"; do
    if ! docker image inspect "$img" > /dev/null 2>&1; then
        echo "ERREUR: L'image requise '$img' n'est pas présente localement."
        echo "Veuillez d'abord exécuter 'docker compose build' ou 'docker compose pull'."
        exit 1
    fi
done

echo "Compression et export des images en cours..."
docker save "${IMAGES[@]}" | gzip -c > "$DEST_PATH"

SIZE=$(du -h "$DEST_PATH" | cut -f1)
echo "========================================================================"
echo "EXPORT TERMINÉ AVEC SUCCÈS"
echo "Fichier généré : $DEST_PATH ($SIZE)"
echo "Sur le poste Windows, exécuter simplement :"
echo "  docker load -i $ARCHIVE_NAME"
echo "  docker compose up -d"
echo "========================================================================"
