import os

# Establish test mode before importing application
os.environ["TESTING"] = "1"

import pytest
from app import app, db, User
from flask_bcrypt import generate_password_hash

@pytest.fixture
def client():
    with app.app_context():
        db.create_all()
        # Création d'un stagiaire de test pour les routes protégées
        user = User(
            username="test_stagiaire_app",
            email="test_stagiaire_app@esprit.tn",
            password=generate_password_hash("Secret123!").decode("utf-8"),
            role="stagiaire",
            is_verified=True
        )
        db.session.add(user)
        db.session.commit()

        with app.test_client() as client:
            yield client

        db.session.remove()
        db.drop_all()

def test_health_check(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data.get("status") == "healthy"

def test_ask_endpoint_authenticated(client):
    # Connexion requise par @login_required sur /api/ask
    login_resp = client.post("/api/login", json={
        "username": "test_stagiaire_app",
        "password": "Secret123!"
    })
    assert login_resp.status_code == 200

    resp = client.post("/api/ask", json={
        "question": "Comment se déroule le stage ?"
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert "response" in data
    assert "meta" in data

def test_ask_endpoint_requires_auth(client):
    # Sans authentification, l'accès à /api/ask doit être refusé
    resp = client.post("/api/ask", json={
        "question": "Question anonyme"
    })
    assert resp.status_code in (401, 302, 403)
