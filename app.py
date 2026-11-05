import os
import json
import logging
from datetime import datetime, timedelta, date 
import traceback
from functools import wraps
from io import BytesIO
import time
import smtplib
import secrets
import re
import string
import threading
from dotenv import load_dotenv
from flask import Flask, request, jsonify, render_template, url_for, send_from_directory, make_response, send_file,session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_bcrypt import Bcrypt
from flask_cors import CORS
from flask_mail import Mail, Message
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy import text
from sqlalchemy import inspect
from logging.handlers import RotatingFileHandler
from werkzeug.exceptions import HTTPException
from flask import session

from flask_login import current_user
try:
    from flask_limiter import Limiter
    from flask_limiter.util import get_remote_address
except Exception:
    Limiter = None
    get_remote_address = None

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Also write logs to a file for easier debugging on Windows.
try:
    _base_dir = os.path.dirname(os.path.abspath(__file__))
    _logs_dir = os.path.join(_base_dir, 'logs')
    os.makedirs(_logs_dir, exist_ok=True)
    _log_path = os.path.join(_logs_dir, 'app.log')

    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        _fh = RotatingFileHandler(_log_path, maxBytes=2_000_000, backupCount=3, encoding='utf-8')
        _fh.setLevel(logging.INFO)
        _fh.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
        logger.addHandler(_fh)

    logger.info('[LOGGING] File logging enabled: %s', _log_path)
except Exception:
    pass

# Load environment variables from .env
_is_test_mode = os.getenv("TESTING") == "1"
load_dotenv(override=not _is_test_mode)

app = Flask(__name__, static_folder='static', template_folder='templates')
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.jinja_env.auto_reload = True
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', os.getenv('FLASK_SECRET_KEY', 'dev-insecure-change-me'))

if app.config['SECRET_KEY'] == 'dev-insecure-change-me':
    logger.warning('[SECURITY] SECRET_KEY is using insecure default. Set SECRET_KEY in environment for production.')

POSTGRES_USER = os.getenv("POSTGRES_USER")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")
POSTGRES_HOST = os.getenv("POSTGRES_HOST")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")
POSTGRES_DB = os.getenv("POSTGRES_DB", "chatbot_auth")

def _resolve_database_uri():
    if os.getenv("TESTING") == "1":
        test_url = os.getenv("TEST_DATABASE_URL")
        if test_url and test_url.startswith("postgresql"):
            return test_url
        logger.info("[DB] TESTING=1 actif : utilisation d'une base de test en mémoire (sqlite://).")
        return "sqlite://"

    raw_url = os.getenv("DATABASE_URL") or os.getenv("SQLALCHEMY_DATABASE_URI")
    if not raw_url:
        if POSTGRES_HOST and POSTGRES_USER and POSTGRES_PASSWORD:
            from urllib.parse import quote_plus
            user_quoted = quote_plus(str(POSTGRES_USER))
            pw_quoted = quote_plus(str(POSTGRES_PASSWORD))
            raw_url = f"postgresql://{user_quoted}:{pw_quoted}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
    
    if raw_url and raw_url.startswith("postgres://"):
        raw_url = raw_url.replace("postgres://", "postgresql://", 1)

    # RÈGLE ABSOLUE : PostgreSQL est l'unique moteur applicatif. Aucun repli SQLite n'est toléré.
    if not raw_url or not raw_url.startswith("postgresql"):
        logger.critical("[DB] ÉCHEC CRITIQUE : PostgreSQL est l'unique moteur de base de données applicatif. "
                        "Aucune URL PostgreSQL valide n'est configurée (DATABASE_URL ou POSTGRES_*).")
        raise RuntimeError("[DB] PostgreSQL est l'unique moteur de base de données applicatif. "
                           "Veuillez configurer DATABASE_URL ou les variables POSTGRES_*. "
                           "Le démarrage sans PostgreSQL est formellement interdit.")

    try:
        from sqlalchemy.engine.url import make_url
        import psycopg2
        u = make_url(raw_url)
        host_val = u.host or 'localhost'
        port_val = u.port or 5432
        try:
            conn = psycopg2.connect(
                dbname=u.database,
                user=u.username,
                password=u.password,
                host=host_val,
                port=port_val,
                connect_timeout=3
            )
            conn.close()
        except Exception:
            if os.name == 'nt' and host_val in ('localhost', '127.0.0.1', '::1'):
                pg_ctl = r'C:\Program Files\PostgreSQL\15\bin\pg_ctl.exe'
                pg_data = r'C:\Program Files\PostgreSQL\15\data'
                if os.path.exists(pg_ctl) and os.path.exists(pg_data):
                    import subprocess
                    logger.info("[DB] PostgreSQL local arrêté sous Windows — démarrage automatique via pg_ctl...")
                    subprocess.run([pg_ctl, 'start', '-D', pg_data, '-w', '-t', '15'], check=False)
            conn = psycopg2.connect(
                dbname=u.database,
                user=u.username,
                password=u.password,
                host=host_val,
                port=port_val,
                connect_timeout=5
            )
            conn.close()
        logger.info("[DB] Connexion PostgreSQL établie et validée avec succès.")
        return raw_url
    except Exception as e:
        logger.critical(f"[DB] ÉCHEC CRITIQUE : Serveur PostgreSQL non joignable ({e}). "
                        "L'application refuse de démarrer. Aucun repli vers SQLite n'est autorisé.")
        raise RuntimeError(f"[DB] PostgreSQL est l'unique moteur de base de données applicatif. "
                           f"Connexion impossible ({e}). L'application refuse de démarrer.") from e

db_url = _resolve_database_uri()

if os.getenv("TESTING") == "1":
    from sqlalchemy.pool import StaticPool
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.config['MAIL_SUPPRESS_SEND'] = True
    app.config['RATELIMIT_ENABLED'] = False
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'connect_args': {'check_same_thread': False},
        'poolclass': StaticPool
    }
elif db_url and db_url.startswith("postgresql"):
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'connect_args': {
            'options': '-c client_encoding=utf8'
        }
    }

app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

_is_production = os.getenv('FLASK_ENV', '').lower() == 'production'
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = os.getenv('SESSION_COOKIE_SAMESITE', 'Lax')
app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', '1' if _is_production else '0').lower() in {'1', 'true', 'yes', 'y'}
app.config['REMEMBER_COOKIE_HTTPONLY'] = True
app.config['REMEMBER_COOKIE_SAMESITE'] = os.getenv('REMEMBER_COOKIE_SAMESITE', 'Lax')
app.config['REMEMBER_COOKIE_SECURE'] = app.config['SESSION_COOKIE_SECURE']
app.config['MAX_CONTENT_LENGTH'] = int(os.getenv('MAX_CONTENT_LENGTH', str(10 * 1024 * 1024)))
if not _is_production:
    app.config['SESSION_COOKIE_SECURE'] = False
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
@app.after_request
def add_header(response):
    # Désactiver le cache pour les fichiers JS/CSS en développement
    if request.path.startswith('/static/'):
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response

def _parse_allowed_origins(raw: str | None) -> list[str]:
    if raw:
        return [x.strip().rstrip('/') for x in raw.split(',') if x.strip()]
    return ['http://127.0.0.1:5000', 'http://localhost:5000']

ALLOWED_ORIGINS = _parse_allowed_origins(os.getenv('ALLOWED_ORIGINS'))

def _is_origin_allowed(origin: str | None) -> bool:
    if not origin:
        return True
    origin_clean = origin.rstrip('/')
    if origin_clean in ALLOWED_ORIGINS:
        return True
    try:
        host_origin = request.host_url.rstrip('/')
        if origin_clean == host_origin:
            return True
    except Exception:
        pass
    return False

def resolve_datasets_dir() -> str:
    custom_dir = os.getenv("DATASETS_DIR")
    if custom_dir and os.path.isdir(custom_dir):
        return custom_dir
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        base_dir,
        os.path.join(base_dir, 'final 2000'),
        os.path.join(base_dir, 'datasets'),
    ]
    known_files = [
        'dataset_2025_encadrants_5000.xlsx',
        'stagiaires_final.xlsx',
        'employes_ooredoo_5000.xlsx',
    ]
    for candidate in candidates:
        if os.path.isdir(candidate) and all(os.path.exists(os.path.join(candidate, f)) for f in known_files):
            return candidate
    for candidate in candidates:
        if os.path.isdir(candidate) and any(os.path.exists(os.path.join(candidate, f)) for f in known_files):
            return candidate
    for candidate in candidates:
        if os.path.isdir(candidate):
            return candidate
    return base_dir

def resolve_pdfs_dir() -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, 'storage', 'pdfs')

def _is_simple_filename(name: str | None) -> bool:
    if not name:
        return False
    return ('/' not in name) and ('\\' not in name)

def _pdf_exists(pdf_path: str | None) -> bool:
    if not _is_simple_filename(pdf_path):
        return False
    return os.path.isfile(os.path.join(resolve_pdfs_dir(), str(pdf_path)))

def _safe_latest_rapport_pdf_path_for(stagiaire_id: int) -> str | None:
    try:
        rapport = _get_latest_rapport_for(stagiaire_id)
        if not rapport:
            return None
        return rapport.pdf_path if _pdf_exists(rapport.pdf_path) else None
    except Exception:
        return None

# Mail configuration
app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', '587'))
app.config['MAIL_USE_TLS'] = os.getenv('MAIL_USE_TLS', 'true').lower() in {'1', 'true', 'yes', 'y'}
app.config['MAIL_USE_SSL'] = os.getenv('MAIL_USE_SSL', 'false').lower() in {'1', 'true', 'yes', 'y'}
app.config['MAIL_DEBUG'] = os.getenv('MAIL_DEBUG', '0').lower() in {'1', 'true', 'yes', 'y'}
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME', '')

_raw_mail_password = os.getenv('MAIL_PASSWORD', '')
_raw_mail_password = (_raw_mail_password or '').strip()
if (_raw_mail_password.startswith('"') and _raw_mail_password.endswith('"')) or (
    _raw_mail_password.startswith("'") and _raw_mail_password.endswith("'")
):
    _raw_mail_password = _raw_mail_password[1:-1]
if 'gmail' in app.config.get('MAIL_SERVER', '').lower():
    app.config['MAIL_PASSWORD'] = _raw_mail_password.replace(' ', '')
else:
    app.config['MAIL_PASSWORD'] = _raw_mail_password
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_DEFAULT_SENDER') or app.config.get('MAIL_USERNAME') or 'contact@esprit.tn'
app.config['MAIL_SUPPRESS_SEND'] = (os.getenv("TESTING") == "1") or (os.getenv("MAIL_SUPPRESS_SEND", "false").lower() in {"1", "true", "yes"})

try:
    _pw_len = len(app.config.get('MAIL_PASSWORD') or '')
    logger.info(
        "[MAIL_CFG] server=%s port=%s tls=%s ssl=%s username=%s sender=%s password_len=%s",
        app.config.get('MAIL_SERVER'),
        app.config.get('MAIL_PORT'),
        app.config.get('MAIL_USE_TLS'),
        app.config.get('MAIL_USE_SSL'),
        app.config.get('MAIL_USERNAME'),
        app.config.get('MAIL_DEFAULT_SENDER'),
        _pw_len,
    )
except Exception:
    pass

# Initialize extensions
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
CORS(
    app,
    resources={r"/api/*": {"origins": ALLOWED_ORIGINS}},
    supports_credentials=True,
)
mail = Mail(app)
serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])

# ================ CONFIGURATION TWILIO (DÉSACTIVÉ) ================
# Twilio est désactivé car nous utilisons l'email pour les codes de vérification
twilio_client = None
twilio_enabled = False
logger.info("[EMAIL] Mode email activé pour les codes de vérification")

if Limiter is not None and get_remote_address is not None:
    limiter = Limiter(
        key_func=get_remote_address,
        app=app,
        default_limits=[],
        storage_uri=os.getenv('RATELIMIT_STORAGE_URI', 'memory://'),
    )
else:
    limiter = None
    logger.warning('[SECURITY] flask-limiter not available. Rate limiting is disabled.')

# ================== FONCTIONS ==================

import random
import re

def generate_verification_code():
    """Génère un code de vérification à 6 chiffres"""
    return ''.join(str(random.randint(0, 9)) for _ in range(6))

def validate_phone(phone):
    """Valide le numéro de téléphone (format tunisien)"""
    if not phone:
        return False
    if re.match(r'^\+216[0-9]{8}$', phone):
        return True
    if re.match(r'^0[0-9]{8}$', phone):
        return True
    if re.match(r'^[0-9]{8,10}$', phone):
        return True
    return False

def format_phone_for_sms(phone):
    """Formate le numéro pour Twilio (gardé pour compatibilité)"""
    if not phone:
        return phone
    if phone.startswith('0'):
        return f'+216{phone[1:]}'
    if phone.startswith('+216'):
        return phone
    if len(phone) >= 8 and phone.isdigit():
        return f'+216{phone}'
    return phone

def send_verification_email(email, code, prenom=None, nom=None):
    """
    Envoie le code de vérification par email à l'adresse fournie
    """
    try:
        nom_complet = f"{prenom or ''} {nom or ''}".strip() or "Utilisateur"
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; background: #f5f5f5; margin: 0; padding: 20px; }}
                .container {{ max-width: 600px; margin: 0 auto; background: white; border-radius: 12px; padding: 30px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); }}
                .header {{ background: linear-gradient(135deg, #ED1C24 0%, #b5060c 100%); color: white; padding: 20px; border-radius: 10px 10px 0 0; text-align: center; margin: -30px -30px 20px -30px; }}
                .code {{ font-size: 48px; font-weight: 900; color: #ED1C24; text-align: center; padding: 20px; background: #f8f9fa; border-radius: 8px; letter-spacing: 8px; margin: 20px 0; }}
                .info {{ color: #6c757d; font-size: 14px; text-align: center; }}
                .footer {{ text-align: center; margin-top: 20px; padding-top: 20px; border-top: 1px solid #e9ecef; font-size: 12px; color: #6c757d; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2 style="margin:0;">ESPRIT</h2>
                    <p style="margin:5px 0 0 0;opacity:0.8;">Gestion des stages</p>
                </div>
                
                <h3 style="color:#1a1a1a;">Bonjour {nom_complet},</h3>
                
                <p>Nous avons reçu votre demande d'inscription sur la plateforme ESPRIT — Gestion des stages.</p>
                
                <p style="font-weight:600;color:#1a1a1a;">Votre code de vérification est :</p>
                
                <div class="code">{code}</div>
                
                <div class="info">
                    ⏰ Ce code expire dans <strong>5 minutes</strong>.<br>
                    🔒 Ne le partagez avec personne.
                </div>
                
                <div class="footer">
                    ESPRIT — Gestion des stages<br>
                    Ceci est un message automatique, ne pas y répondre.
                </div>
            </div>
        </body>
        </html>
        """
        
        text_content = f"""
        Bonjour {nom_complet},
        
        Votre code de vérification pour ESPRIT — Gestion des stages est : {code}
        
        Ce code expire dans 5 minutes.
        Ne le partagez avec personne.
        
        Cordialement,
        Le Service des stages — ESPRIT
        """
        
        msg = Message(
            subject="🔐 Code de vérification — ESPRIT Gestion des stages",
            recipients=[email],
            html=html_content,
            body=text_content
        )
        
        mail.send(msg)
        logger.info(f"[EMAIL] Code de vérification envoyé à {email}")
        return True
        
    except Exception as e:
        logger.error(f"[EMAIL] Erreur d'envoi à {email}: {e}")
        return False

# Ancienne fonction SMS (conservée pour compatibilité mais non utilisée)
def send_verification_code (phone, code):
    """Ancienne fonction SMS - Désactivée, utilisez send_verification_email"""
    logger.warning(f"[SMS] Fonction désactivée - code {code} pour {phone}")
    return False

def limit_route(rule: str):
    def deco(fn):
        if limiter is None:
            return fn
        return limiter.limit(rule)(fn)
    return deco


@login_manager.unauthorized_handler
def handle_unauthorized():
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Session expirée. Veuillez vous reconnecter.'}), 401
    return render_template('index.html'), 401

def require_roles(*roles):
    normalized_roles = {str(r).strip().lower() for r in roles}
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            user_role = (getattr(current_user, 'role', '') or '').strip().lower()
            if user_role not in normalized_roles:
                return jsonify({'error': 'Accès refusé'}), 403
            return fn(*args, **kwargs)
        return wrapped
    return deco

# ================== MODELS ==================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    prenom = db.Column(db.String(120), nullable=True)
    nom = db.Column(db.String(120), nullable=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    departement = db.Column(db.String(120), nullable=True)
    fonction = db.Column(db.String(120), nullable=True)
    type_stage = db.Column(db.String(50), nullable=True)
    cin = db.Column(db.String(10), nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    adresse = db.Column(db.String(255), nullable=True)
    is_verified = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    pdf_path = db.Column(db.String(300), nullable=True)
    projets = db.relationship('Projet', backref='encadrant', lazy=True)
    
    def __repr__(self):
        return f'<User {self.username}>'

class Projet(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20), nullable=False)
    titre = db.Column(db.String(200), nullable=False)
    objet = db.Column(db.Text, nullable=False)
    outils = db.Column(db.String(300), nullable=False)
    encadrant_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    stagiaires = db.relationship('AffectationStagiaireProjet', back_populates='projet', cascade="all, delete-orphan")
    
    def __repr__(self):
        return f'<Projet {self.titre}>'

class AffectationStagiaireEncadrant(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    stagiaire_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    encadrant_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    stagiaire = db.relationship('User', foreign_keys=[stagiaire_id], backref='affectations_encadrant')
    encadrant = db.relationship('User', foreign_keys=[encadrant_id], backref='stagiaires_affectes')
    
    def __repr__(self):
        return f'<AffectationStagiaireEncadrant stagiaire={self.stagiaire_id} encadrant={self.encadrant_id}>'

class AffectationStagiaireProjet(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    stagiaire_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    projet_id = db.Column(db.Integer, db.ForeignKey('projet.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    stagiaire = db.relationship('User', backref='projet_affecte')
    projet = db.relationship('Projet', back_populates='stagiaires')
    
    def __repr__(self):
        return f'<AffectationStagiaireProjet stagiaire={self.stagiaire_id} projet={self.projet_id}>'

class AttestationStage(db.Model):
    __tablename__ = 'attestation_stage'
    id = db.Column(db.Integer, primary_key=True)
    stagiaire_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    contenu = db.Column(db.Text, nullable=False)
    organisation = db.Column(db.String(255))
    type_stage = db.Column(db.String(100), nullable=True)
    sujet = db.Column(db.String(255))

    date_debut = db.Column(db.Date)
    date_fin = db.Column(db.Date)
    cin = db.Column(db.String(10))
    commentaire_rh = db.Column(db.Text, nullable=True)
    statut = db.Column(db.String(20), default='en attente')
    date = db.Column(db.DateTime, default=db.func.current_timestamp())
    
    # Soft delete (Phase 7.11)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    deleted_at = db.Column(db.DateTime, nullable=True)
    deleted_by_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)

    stagiaire = db.relationship('User', backref='attestations_stage', foreign_keys=[stagiaire_id])
    deleted_by = db.relationship('User', foreign_keys=[deleted_by_id])
    audit_logs = db.relationship('AttestationAuditLog', backref='attestation', cascade="all, delete-orphan", order_by='AttestationAuditLog.created_at.asc()')

class AttestationAuditLog(db.Model):
    """Table de traçabilité et d'audit des demandes d'attestation de stage."""
    __tablename__ = 'attestation_audit_log'
    id = db.Column(db.Integer, primary_key=True)
    attestation_id = db.Column(db.Integer, db.ForeignKey('attestation_stage.id', ondelete='CASCADE'), nullable=False)
    acteur_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)
    acteur_role = db.Column(db.String(50), nullable=True)
    action = db.Column(db.String(50), nullable=False)
    details = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp(), nullable=False)

    acteur = db.relationship('User', foreign_keys=[acteur_id])

    def to_dict(self):
        details_obj = None
        if self.details:
            try:
                details_obj = json.loads(self.details)
            except Exception:
                details_obj = {'raw': self.details}
        
        acteur_nom = None
        if self.acteur:
            prenom = (self.acteur.prenom or '').strip()
            nom = (self.acteur.nom or '').strip()
            acteur_nom = f"{prenom} {nom}".strip() or self.acteur.username
        
        return {
            'id': self.id,
            'attestation_id': self.attestation_id,
            'acteur_id': self.acteur_id,
            'acteur_nom': acteur_nom,
            'acteur_role': self.acteur_role,
            'action': self.action,
            'details': details_obj,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }

class RapportStage(db.Model):
    __tablename__ = 'rapport_stage'
    id = db.Column(db.Integer, primary_key=True)
    stagiaire_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    version = db.Column(db.Integer, nullable=False, default=0)
    titre = db.Column(db.String(200), nullable=True)
    contenu = db.Column(db.Text, nullable=True)
    pdf_path = db.Column(db.String(300), nullable=True)
    date_depot = db.Column(db.DateTime, default=db.func.current_timestamp())
    stagiaire = db.relationship('User', backref=db.backref('rapports_stage', lazy=True))
    remarques = db.relationship('RemarqueRapport', backref='rapport', cascade="all, delete-orphan")

class RemarqueRapport(db.Model):
    __tablename__ = 'remarque_rapport'
    id = db.Column(db.Integer, primary_key=True)
    rapport_id = db.Column(db.Integer, db.ForeignKey('rapport_stage.id'), nullable=False)
    encadrant_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    contenu = db.Column(db.Text, nullable=False)
    date_remarque = db.Column(db.DateTime, default=db.func.current_timestamp())
    encadrant = db.relationship('User')

# ================== MODÈLES POUR L'INSCRIPTION ==================

class PhoneVerification(db.Model):
    """Table pour les vérifications par email"""
    __tablename__ = 'phone_verifications'
    
    id = db.Column(db.Integer, primary_key=True)
    phone = db.Column(db.String(20), nullable=False)
    code = db.Column(db.String(6), nullable=False)
    type_stage = db.Column(db.String(50), nullable=True)
    prenom = db.Column(db.String(120), nullable=True)
    nom = db.Column(db.String(120), nullable=True)
    email = db.Column(db.String(120), nullable=True)
    cin = db.Column(db.String(10), nullable=True)
    username = db.Column(db.String(80), nullable=True)
    password = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    expires_at = db.Column(db.DateTime, nullable=False)
    attempts = db.Column(db.Integer, default=0)
    is_verified = db.Column(db.Boolean, default=False)
    used = db.Column(db.Boolean, default=False)
    
    def __repr__(self):
        return f'<PhoneVerification {self.phone}>'

class RegistrationAttempt(db.Model):
    """Table pour suivre les tentatives d'inscription"""
    __tablename__ = 'registration_attempts'
    
    id = db.Column(db.Integer, primary_key=True)
    ip = db.Column(db.String(45), nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    attempts = db.Column(db.Integer, default=1)
    last_attempt = db.Column(db.DateTime, default=db.func.current_timestamp())
    blocked_until = db.Column(db.DateTime, nullable=True)
    
    def __repr__(self):
        return f'<RegistrationAttempt ip={self.ip}>'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

class PasswordChangeVerification(db.Model):
    """Table pour les vérifications de changement de mot de passe"""
    __tablename__ = 'password_change_verifications'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    code = db.Column(db.String(6), nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    expires_at = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False)
    attempts = db.Column(db.Integer, default=0)
    
    user = db.relationship('User', backref='password_change_verifications')
    
    def __repr__(self):
        return f'<PasswordChangeVerification user_id={self.user_id}>'

# ================== HELPER FUNCTIONS ==================

def _parse_rapport_version(titre: str | None, version_value: str | None) -> int | None:
    if version_value is not None and str(version_value).strip() != '':
        try:
            return int(str(version_value).strip())
        except Exception:
            return None
    if not titre:
        return None
    m = re.search(r'\bversion\s*(\d+)\b', str(titre), flags=re.IGNORECASE)
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None

def _validate_rapport_version(version: int | None) -> tuple[bool, str | None]:
    if version is None:
        return False, 'Version manquante (0..2)'
    if version not in (0, 1, 2):
        return False, 'Version invalide (doit être 0,1,2)'
    return True, None

def _get_latest_rapport_for(stagiaire_id: int) -> RapportStage | None:
    """Récupère le dernier rapport valide pour un stagiaire donné."""
    try:
        q = RapportStage.query.filter_by(stagiaire_id=stagiaire_id)
        q = q.filter(RapportStage.pdf_path.isnot(None))
        
        q = q.order_by(
            RapportStage.date_depot.desc().nullslast(), 
            RapportStage.id.desc()
        )
        
        candidates = q.limit(50).all()
        
        for candidate in candidates:
            if _pdf_exists(candidate.pdf_path):
                return candidate
        
        return candidates[0] if candidates else None
        
    except Exception as e:
        logger.error(f"[GET_LATEST_RAPPORT] Erreur pour stagiaire {stagiaire_id}: {e}")
        return None

def _is_encadrant_of(encadrant_id, stagiaire_id):
    return AffectationStagiaireEncadrant.query.filter_by(
        encadrant_id=encadrant_id, stagiaire_id=stagiaire_id
    ).first() is not None

def _get_assigned_encadrant_id(stagiaire_id: int) -> int | None:
    aff = AffectationStagiaireEncadrant.query.filter_by(stagiaire_id=stagiaire_id).first()
    return aff.encadrant_id if aff else None

def _encode_remarque_contenu(contenu: str, auteur_role: str) -> str:
    if auteur_role == 'stagiaire':
        return f"[STAGIAIRE]{contenu}"
    return contenu

def _decode_remarque_contenu(contenu_stocke: str | None) -> tuple[str, str]:
    text = str(contenu_stocke or '')
    if text.startswith('[STAGIAIRE]'):
        return text[len('[STAGIAIRE]'):].strip(), 'stagiaire'
    return text, 'encadrant'

def _clamp_limit(value: str | None, default: int = 50, max_value: int = 200) -> int:
    try:
        n = int(value) if value is not None else default
    except Exception:
        n = default
    if n < 1:
        return 1
    return min(n, max_value)

def _send_welcome_email(username: str, email: str, password: str, role: str):
    try:
        role_label = {
            'RH': 'Responsable RH',
            'encadrant': 'Encadrant',
            'stagiaire': 'Stagiaire',
            'employé': 'Employé',
        }.get(role, role.capitalize())
        
        # ✅ Message personnalisé pour le mot de passe par défaut
        if password == '000000':
            password_message = "🔑 Mot de passe par défaut : **000000** (à changer lors de votre première connexion)"
        else:
            password_message = f"🔑 Mot de passe : {password}"
        
        msg = Message(
            subject=f"Bienvenue sur la plateforme ESPRIT — Gestion des stages — Votre compte {role_label}",
            recipients=[email],
            body=(
                f"Bonjour {username},\n\n"
                f"Votre compte {role_label} sur la plateforme ESPRIT — Gestion des stages est désormais disponible.\n\n"
                f"Vos identifiants de connexion :\n"
                f"  Nom d'utilisateur : {username}\n"
                f"  Mot de passe       : {password}\n\n"
                f"📌 {password_message}\n\n"
                "Veuillez vous connecter le plus tôt possible et changer votre mot de passe dès que possible.\n\n"
                "Cordialement,\nLe Service des stages — ESPRIT"
            ),
        )
        mail.send(msg)
        logger.info(f"[WELCOME_EMAIL] Email envoyé à {email} (rôle={role})")
    except Exception as e:
        logger.warning(f"[WELCOME_EMAIL] Échec envoi email à {email}: {e}")


def _generate_temporary_password(length: int = 12) -> str:
    alphabet = string.ascii_letters + string.digits + "@#$%"
    return ''.join(secrets.choice(alphabet) for _ in range(max(8, length)))

def _send_self_registration_email(username: str, email: str, role: str):
    """
    Email de bienvenue envoyé lorsqu'un utilisateur s'inscrit lui-même
    """
    try:
        role_label = {
            'RH': 'Responsable RH',
            'encadrant': 'Encadrant',
            'stagiaire': 'Stagiaire',
            'employé': 'Employé',
        }.get(role, role.capitalize())
        
        if role == 'encadrant':
            message_personnalise = """
            <p>En tant qu'<strong>Encadrant</strong>, vous pourrez :</p>
            <ul style="color: #333; line-height: 1.8;">
                <li>📋 Créer et gérer vos projets de stage</li>
                <li>👥 Suivre vos stagiaires affectés</li>
                <li>📄 Consulter et annoter les rapports de stage</li>
                <li>💬 Échanger avec vos stagiaires via la plateforme</li>
            </ul>
            """
            sujet_email = "🎉 Bienvenue dans votre espace Encadrant — ESPRIT"
            message_accueil = "Bienvenue dans votre espace Encadrant !"
        elif role == 'stagiaire':
            message_personnalise = """
            <p>En tant que <strong>Stagiaire</strong>, vous pourrez :</p>
            <ul style="color: #333; line-height: 1.8;">
                <li>📄 Déposer vos rapports de stage</li>
                <li>📜 Faire des demandes d'attestation</li>
                <li>📊 Suivre vos projets et missions</li>
                <li>💬 Communiquer avec votre encadrant</li>
            </ul>
            """
            sujet_email = "🎉 Bienvenue dans votre espace Stagiaire — ESPRIT"
            message_accueil = "Bienvenue dans votre espace Stagiaire !"
        elif role == 'RH':
            message_personnalise = """
            <p>En tant que <strong>Responsable RH</strong>, vous pourrez :</p>
            <ul style="color: #333; line-height: 1.8;">
                <li>👥 Gérer les stagiaires et encadrants</li>
                <li>📋 Gérer les affectations</li>
                <li>📜 Valider les attestations</li>
                <li>📊 Suivre l'ensemble des stages</li>
            </ul>
            """
            sujet_email = "🎉 Bienvenue dans votre espace RH — ESPRIT"
            message_accueil = "Bienvenue dans votre espace Responsable RH !"
        else:
            message_personnalise = """
            <p>Vous avez désormais accès à votre espace personnel.</p>
            """
            sujet_email = "🎉 Bienvenue sur ESPRIT — Votre inscription est validée !"
            message_accueil = "Bienvenue sur la plateforme ESPRIT — Gestion des stages !"
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #ED1C24; color: white; padding: 15px; text-align: center; }}
                .content {{ padding: 20px; border: 1px solid #ddd; }}
                .btn {{ display: inline-block; padding: 12px 30px; background: #ED1C24; color: white; text-decoration: none; border-radius: 5px; }}
                .footer {{ margin-top: 20px; font-size: 12px; color: #999; text-align: center; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2>ESPRIT</h2>
                </div>
                <div class="content">
                    <h3>🎉 Félicitations {username} !</h3>
                    <p>{message_accueil}</p>
                    <span class="btn">{role_label}</span>
                    {message_personnalise}
                </div>
                <div class="footer">ESPRIT — Gestion des stages</div>
            </div>
        </body>
        </html>
        """
        
        msg = Message(
            subject=sujet_email,
            recipients=[email],
            html=html_content
        )
        mail.send(msg)
        return True
    except Exception as e:
        logger.error(f"Erreur: {e}")
        return False
# ================== EMAIL NOTIFICATIONS ==================

def _send_affectation_email(stagiaire_id: int, encadrant_id: int):
    try:
        stagiaire = db.session.get(User, stagiaire_id)
        encadrant = db.session.get(User, encadrant_id)
        
        if not stagiaire or not encadrant:
            logger.warning(f"[AFFECTATION_EMAIL] Utilisateur non trouvé: stagiaire={stagiaire_id}, encadrant={encadrant_id}")
            return
        
        msg_stagiaire = Message(
            subject="📋 Affectation à un encadrant — ESPRIT Gestion des stages",
            recipients=[stagiaire.email],
            body=(
                f"Bonjour {stagiaire.username},\n\n"
                f"Nous vous informons que vous avez été affecté à l'encadrant {encadrant.username} "
                f"pour le suivi de votre stage.\n\n"
                f"📌 Encadrant : {encadrant.username}\n"
                f"📧 Email : {encadrant.email}\n\n"
                "Connectez-vous à la plateforme pour consulter vos informations.\n\n"
                "Cordialement,\nLe Service des stages — ESPRIT"
            ),
        )
        mail.send(msg_stagiaire)
        logger.info(f"[AFFECTATION_EMAIL] Email envoyé au stagiaire {stagiaire.email}")
        
        msg_encadrant = Message(
            subject="📋 Nouveau stagiaire affecté — ESPRIT Gestion des stages",
            recipients=[encadrant.email],
            body=(
                f"Bonjour {encadrant.username},\n\n"
                f"Le stagiaire {stagiaire.username} vous a été affecté pour le suivi de son stage.\n\n"
                f"📌 Stagiaire : {stagiaire.username}\n"
                f"📧 Email : {stagiaire.email}\n\n"
                "Connectez-vous à la plateforme pour gérer votre Espace Encadrant.\n\n"
                "Cordialement,\nLe Service des stages — ESPRIT"
            ),
        )
        mail.send(msg_encadrant)
        logger.info(f"[AFFECTATION_EMAIL] Email envoyé à l'encadrant {encadrant.email}")
        
    except Exception as e:
        logger.error(f"[AFFECTATION_EMAIL] Échec envoi email: {e}")

def _send_remarque_email(stagiaire_id: int, encadrant_id: int, contenu: str, auteur_role: str, version: int):
    try:
        stagiaire = db.session.get(User, stagiaire_id)
        encadrant = db.session.get(User, encadrant_id)
        
        if not stagiaire or not encadrant:
            logger.warning(f"[REMARQUE_EMAIL] Utilisateur non trouvé")
            return
        
        if auteur_role == 'encadrant':
            msg = Message(
                subject="📝 Nouvelle remarque sur votre rapport de stage — ESPRIT",
                recipients=[stagiaire.email],
                body=(
                    f"Bonjour {stagiaire.username},\n\n"
                    f"Votre encadrant {encadrant.username} a ajouté une remarque sur votre rapport de stage (Version {version}).\n\n"
                    f"📝 Remarque :\n{contenu}\n\n"
                    "Connectez-vous à la plateforme pour poursuivre la conversation.\n\n"
                    "Cordialement,\nESPRIT — Gestion des stages"
                ),
            )
        else:
            msg = Message(
                subject="📝 Nouvelle réponse de votre stagiaire — ESPRIT Gestion des stages",
                recipients=[encadrant.email],
                body=(
                    f"Bonjour {encadrant.username},\n\n"
                    f"Le stagiaire {stagiaire.username} a répondu à votre remarque sur le rapport de stage (Version {version}).\n\n"
                    f"📝 Réponse :\n{contenu}\n\n"
                    "Connectez-vous à la plateforme pour poursuivre la conversation.\n\n"
                    "Cordialement,\nESPRIT — Gestion des stages"
                ),
            )
        
        mail.send(msg)
        logger.info(f"[REMARQUE_EMAIL] Email envoyé à {msg.recipients[0]}")
        
    except Exception as e:
        logger.error(f"[REMARQUE_EMAIL] Échec: {e}")

def _notify_rh_dossier_numérique(stagiaire_id: int):
    try:
        stagiaire = db.session.get(User, stagiaire_id)
        if not stagiaire:
            logger.warning(f"[DOSSIER_EMAIL] Stagiaire non trouvé: {stagiaire_id}")
            return
        
        rh_users = User.query.filter_by(role='RH').all()
        if not rh_users:
            logger.warning("[DOSSIER_EMAIL] Aucun RH trouvé pour la notification.")
            return
        
        for rh in rh_users:
            msg = Message(
                subject=f"📁 Dossier numérique déposé — {stagiaire.username} — ESPRIT Gestion des stages",
                recipients=[rh.email],
                body=(
                    f"Bonjour {rh.username},\n\n"
                    f"Le stagiaire {stagiaire.username} a déposé son dossier numérique.\n\n"
                    f"📌 Stagiaire : {stagiaire.username}\n"
                    f"📧 Email : {stagiaire.email}\n\n"
                    "Connectez-vous à la plateforme pour consulter son dossier.\n\n"
                    "Cordialement,\nLe Service des stages — ESPRIT"
                ),
            )
            mail.send(msg)
            logger.info(f"[DOSSIER_EMAIL] Email envoyé au RH {rh.email}")
        
    except Exception as e:
        logger.error(f"[DOSSIER_EMAIL] Échec: {e}")

def _generate_attestation_stage_pdf(attestation, stagiaire=None) -> bytes:
    """
    Génère le document PDF institutionnel officiel de l'attestation de stage ESPRIT
    conforme au modèle institutionnel avec Logo_ESPRIT_Ariana.jpg, en-tête officiel,
    établissement d'accueil, identité du stagiaire, période de stage, mention légale
    et bloc signataire du Directeur Fondateur.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    import os
    from datetime import datetime

    if stagiaire is None and attestation:
        stagiaire = getattr(attestation, 'stagiaire', None) or db.session.get(User, attestation.stagiaire_id)

    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4, pageCompression=0)
    width, height = A4  # 595.27 x 841.89 points

    # Palette graphique institutionnelle ESPRIT
    ESPRIT_RED = HexColor('#ED1C24')
    DARK_TEXT = HexColor('#111827')
    MUTED_TEXT = HexColor('#4B5563')
    FOOTER_RED = HexColor('#C00A12')
    WHITE = HexColor('#FFFFFF')

    # Enregistrement des polices Unicode avec support complet des accents français
    fn = 'Helvetica'
    fn_bold = 'Helvetica-Bold'
    font_candidates = [
        ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 'DejaVuSans', 'DejaVuSans-Bold'),
        (r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\arialbd.ttf', 'ArialUnicode', 'ArialUnicode-Bold'),
    ]
    for font_path, font_bold_path, f_reg, f_bold in font_candidates:
        if os.path.exists(font_path) and os.path.exists(font_bold_path):
            try:
                pdfmetrics.registerFont(TTFont(f_reg, font_path))
                pdfmetrics.registerFont(TTFont(f_bold, font_bold_path))
                registerFontFamily(f_reg, normal=f_reg, bold=f_bold)
                fn = f_reg
                fn_bold = f_bold
                break
            except Exception as e:
                logger.warning(f"[ATTESTATION_PDF] Police {f_reg} non chargée: {e}")

    margin_x = 22 * mm
    content_w = width - 2 * margin_x

    # 1. En-tête gauche : Triangle rouge + Texte institutionnel
    y_header_top = height - 22 * mm

    p_tri = c.beginPath()
    p_tri.moveTo(margin_x, y_header_top + 1 * mm)
    p_tri.lineTo(margin_x + 3.8 * mm, y_header_top + 3.8 * mm)
    p_tri.lineTo(margin_x, y_header_top + 6.6 * mm)
    p_tri.close()
    c.setFillColor(ESPRIT_RED)
    c.drawPath(p_tri, fill=1, stroke=0)

    c.setFont(fn_bold, 8.5)
    c.setFillColor(DARK_TEXT)
    c.drawString(margin_x + 5.5 * mm, y_header_top + 2.5 * mm, "ECOLE SUPÉRIEURE PRIVÉE D'INGÉNIERIE ET DE TECHNOLOGIES")

    # 2. En-tête droite : Logo officiel ESPRIT (Logo_ESPRIT_Ariana.jpg)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    logo_path = os.path.join(base_dir, 'Logo_ESPRIT_Ariana.jpg')
    if not os.path.exists(logo_path):
        alt_path = os.path.abspath('Logo_ESPRIT_Ariana.jpg')
        if os.path.exists(alt_path):
            logo_path = alt_path

    logo_w = 48 * mm
    logo_h = 48 / (851.0 / 315.0) * mm  # ~17.77 mm (ratio 851x315 préservé)
    logo_x = width - margin_x - logo_w
    logo_y = y_header_top - 4 * mm

    if os.path.exists(logo_path):
        try:
            c.drawImage(logo_path, logo_x, logo_y, width=logo_w, height=logo_h, preserveAspectRatio=True, mask='auto')
        except Exception as e:
            logger.warning(f"[ATTESTATION_PDF] Erreur lors du chargement du logo ESPRIT: {e}")
    else:
        logger.warning(f"[ATTESTATION_PDF] Logo ESPRIT introuvable au chemin : {logo_path}")

    # 3. Lieu et date d'émission (Ariana, le ...)
    date_em = getattr(attestation, 'date', None)
    date_em_str = date_em.strftime('%d/%m/%Y') if date_em else datetime.now().strftime('%d/%m/%Y')
    c.setFont(fn_bold, 11)
    c.setFillColor(DARK_TEXT)
    c.drawRightString(width - margin_x, height - 52 * mm, f"Ariana, le {date_em_str}")

    # 4. Titre centré
    y_title = height - 82 * mm
    c.setFont(fn_bold, 18)
    c.drawCentredString(width / 2, y_title, "ATTESTATION DE STAGE")

    # 5. Extraction et préparation des données du stagiaire et du stage
    prenom = (getattr(stagiaire, 'prenom', None) or '').strip()
    nom = (getattr(stagiaire, 'nom', None) or '').strip()
    if prenom and nom:
        nom_complet = f"{prenom} {nom}"
    elif getattr(stagiaire, 'username', None):
        nom_complet = stagiaire.username
    else:
        nom_complet = "[Prénom Nom du stagiaire]"

    cin_val = (getattr(attestation, 'cin', None) or getattr(stagiaire, 'cin', None) or '').strip()
    cin_text = f" (CIN : {cin_val})" if cin_val else ""

    org_clean = (getattr(attestation, 'organisation', None) or '').strip()
    if not org_clean:
        org_clean = "[Établissement d'accueil non spécifié]"

    type_stage = (getattr(attestation, 'type_stage', None) or 'Stage').strip()
    sujet = (getattr(attestation, 'sujet', None) or '').strip()

    d_deb = getattr(attestation, 'date_debut', None)
    d_deb_str = d_deb.strftime('%d/%m/%Y') if d_deb else '[Date de début non spécifiée]'

    d_fin = getattr(attestation, 'date_fin', None)
    d_fin_str = d_fin.strftime('%d/%m/%Y') if d_fin else '[Date de fin non spécifiée]'

    first_letter = org_clean[:1].lower() if org_clean else ''
    prep = "d’" if first_letter in 'aeiouyhéèê' else "de "

    sujet_clause = f", portant sur le sujet : « {sujet} »" if sujet and sujet.lower() != 'stage' else ""

    # Styles des paragraphes
    style_body = ParagraphStyle(
        'AttestationBody',
        fontName=fn,
        fontSize=12,
        leading=21,
        textColor=DARK_TEXT,
        alignment=TA_JUSTIFY
    )
    style_center = ParagraphStyle(
        'AttestationCenter',
        fontName=fn_bold,
        fontSize=13.5,
        leading=22,
        textColor=DARK_TEXT,
        alignment=TA_CENTER
    )

    # Paragraphe 1 : Déclaration institutionnelle
    p1_text = (
        "Je soussigné Pr Tahar BEN Lakhdar Directeur fondateur de l’Ecole Supérieure "
        "Privée d’Ingénierie et de Technologies, Esprit ; atteste par la présente que :"
    )
    p1 = Paragraph(p1_text, style_body)
    w1, h1 = p1.wrap(content_w, 100 * mm)
    y_p1 = y_title - 24 * mm
    p1.drawOn(c, margin_x, y_p1 - h1)

    # Bloc central Étudiant
    p_student = Paragraph(f"L’étudiant(e) : {nom_complet}{cin_text}", style_center)
    ws, hs = p_student.wrap(content_w, 50 * mm)
    y_student = y_p1 - h1 - 14 * mm
    p_student.drawOn(c, margin_x, y_student - hs)

    # Paragraphe 2 : Réalisation du stage au sein de l'établissement d'accueil
    p2_text = (
        f"a effectué son <b>{type_stage}</b> au sein {prep}<b>{org_clean}</b> "
        f"durant la période allant du <b>{d_deb_str}</b> au <b>{d_fin_str}</b>{sujet_clause}."
    )
    p2 = Paragraph(p2_text, style_body)
    w2, h2 = p2.wrap(content_w, 100 * mm)
    y_p2 = y_student - hs - 14 * mm
    p2.drawOn(c, margin_x, y_p2 - h2)

    # Paragraphe 3 : Mention légale de délivrance
    p3_text = "Cette attestation est délivrée à l’intéressé(e) pour servir et valoir ce que de droit."
    p3 = Paragraph(p3_text, style_body)
    w3, h3 = p3.wrap(content_w, 50 * mm)
    y_p3 = y_p2 - h2 - 14 * mm
    p3.drawOn(c, margin_x, y_p3 - h3)

    # 6. Bloc Signataire officiel et zone cachet
    y_signer = y_p3 - h3 - 22 * mm
    sig_w = 70 * mm
    sig_x = width - margin_x - sig_w

    c.setFont(fn_bold, 11.5)
    c.drawCentredString(sig_x + sig_w / 2, y_signer, "P/Pr. Tahar BEN LAKHDAR")
    c.setFont(fn_bold, 11)
    c.drawCentredString(sig_x + sig_w / 2, y_signer - 6 * mm, "Directeur Fondateur")

    # 7. Pied de page sobre avec coordonnées officielles ESPRIT
    footer_y = 12 * mm

    c.setFont(fn, 8)
    c.setFillColor(MUTED_TEXT)
    c.drawString(margin_x, footer_y + 4 * mm, "www.esprit.tn - E-mail : contact@esprit.tn")

    att_id = getattr(attestation, 'id', 0)
    if att_id:
        c.drawCentredString(width / 2, footer_y + 4 * mm, f"Réf. ATT-{att_id:04d}")

    banner_w = 105 * mm
    banner_h = 10 * mm
    banner_x = width - margin_x - banner_w
    banner_y = footer_y

    c.setFillColor(FOOTER_RED)
    c.roundRect(banner_x, banner_y, banner_w, banner_h, 1.5 * mm, fill=1, stroke=0)

    c.setFillColor(WHITE)
    c.setFont(fn, 6)
    c.drawString(banner_x + 3 * mm, banner_y + 6 * mm, "S.A au capital de deux millions de Dinars - Identifiant unique: 830 823 C P M 000")
    c.drawString(banner_x + 3 * mm, banner_y + 2.5 * mm, "Siège Social : 18, rue de l'Usine - 2035 - Charguia II")

    c.showPage()
    c.save()
    val = buffer.getvalue()
    buffer.close()
    return val


def _record_attestation_event(attestation_id: int, action: str, details: dict = None, acteur_id: int = None, acteur_role: str = None):
    """
    Enregistre un événement d'audit pour une attestation de stage dans la même transaction.
    Sanitise les détails pour éviter toute fuite de données personnelles ou sensibles (ex. CIN, mots de passe).
    Ne constitue pas une signature électronique certifiée.
    """
    try:
        sanitized_details = {}
        if details:
            for k, v in details.items():
                if k in {'password', 'token', 'otp', 'secret'}:
                    continue
                if k == 'cin' or 'cin' in k.lower():
                    sanitized_details[k] = '[MASQUÉ]'
                elif isinstance(v, (str, int, float, bool, list, dict)) or v is None:
                    sanitized_details[k] = v
                else:
                    sanitized_details[k] = str(v)

        event = AttestationAuditLog(
            attestation_id=attestation_id,
            acteur_id=acteur_id or (getattr(current_user, 'id', None) if current_user and current_user.is_authenticated else None),
            acteur_role=acteur_role or (getattr(current_user, 'role', None) if current_user and current_user.is_authenticated else None),
            action=action,
            details=json.dumps(sanitized_details, ensure_ascii=False) if sanitized_details else None
        )
        db.session.add(event)
    except Exception as e:
        logger.error(f"[AUDIT_LOG] Échec enregistrement audit attestation {attestation_id}: {e}", exc_info=True)


def _notify_rh_attestation_demande(stagiaire_id: int):
    try:
        stagiaire = db.session.get(User, stagiaire_id)
        if not stagiaire:
            logger.warning(f"[ATTESTATION_DEMANDE_EMAIL] Stagiaire non trouvé: {stagiaire_id}")
            return
        
        rh_users = User.query.filter_by(role='RH').all()
        if not rh_users:
            logger.warning("[ATTESTATION_DEMANDE_EMAIL] Aucun RH trouvé.")
            return
        
        nom_stagiaire = f"{stagiaire.prenom} {stagiaire.nom}".strip() if (stagiaire.prenom or stagiaire.nom) else stagiaire.username
        default_sender = app.config.get('MAIL_DEFAULT_SENDER') or 'contact@esprit.tn'
        for rh in rh_users:
            msg = Message(
                subject=f"Demande d'attestation de stage — {nom_stagiaire} — ESPRIT Gestion des stages",
                sender=default_sender,
                recipients=[rh.email],
                body=(
                    f"Bonjour {rh.username},\n\n"
                    f"Le stagiaire {nom_stagiaire} a soumis une demande d'attestation de stage.\n\n"
                    f"📌 Stagiaire : {nom_stagiaire}\n"
                    f"📧 Email : {stagiaire.email}\n\n"
                    "Connectez-vous à la plateforme ESPRIT — Gestion des stages pour examiner et traiter la demande.\n\n"
                    "Cordialement,\nLe Service des stages — ESPRIT"
                ),
            )
            mail.send(msg)
            logger.info(f"[ATTESTATION_DEMANDE_EMAIL] Email envoyé au RH {rh.email}")
        
    except Exception as e:
        logger.error(f"[ATTESTATION_DEMANDE_EMAIL] Échec: {e}")


def _send_attestation_traitee_email(attestation_id: int):
    try:
        attestation = db.session.get(AttestationStage, attestation_id)
        if not attestation:
            return
        stagiaire = db.session.get(User, attestation.stagiaire_id)
        if not stagiaire:
            logger.warning(f"[ATTESTATION_TRAITEE_EMAIL] Stagiaire non trouvé: {attestation.stagiaire_id}")
            return
        
        nom_stagiaire = f"{stagiaire.prenom} {stagiaire.nom}".strip() if (stagiaire.prenom or stagiaire.nom) else stagiaire.username
        nom_entreprise = attestation.organisation or "l'entreprise d'accueil"
        periode = f"du {attestation.date_debut.strftime('%d/%m/%Y')} au {attestation.date_fin.strftime('%d/%m/%Y')}" if (attestation.date_debut and attestation.date_fin) else "la période de stage"
        default_sender = app.config.get('MAIL_DEFAULT_SENDER') or 'contact@esprit.tn'

        if attestation.statut in ['traitée', 'émise']:
            pdf_data = _generate_attestation_stage_pdf(attestation, stagiaire)
            
            msg = Message(
                subject="Attestation de fin de stage disponible — ESPRIT Gestion des stages",
                sender=default_sender,
                recipients=[stagiaire.email],
                body=(
                    f"Bonjour {nom_stagiaire},\n\n"
                    f"Votre attestation de fin de stage au sein de {nom_entreprise} ({periode}) a été validée.\n\n"
                    f"📌 Récapitulatif :\n"
                    f"   • Entreprise d'accueil : {nom_entreprise}\n"
                    f"   • Période : {periode}\n"
                    f"   • Statut : Validée / Émise\n\n"
                    f"Le document PDF délivré par l'entreprise d'accueil est joint à ce message et reste téléchargeable depuis votre espace personnel.\n\n"
                    f"Cordialement,\nLe Service des stages — ESPRIT"
                ),
            )
            msg.attach(
                f"attestation_stage_{stagiaire.username}_{attestation.id}.pdf",
                "application/pdf",
                pdf_data
            )
            mail.send(msg)
            logger.info(f"[ATTESTATION_TRAITEE_EMAIL] ✅ Email envoyé au stagiaire {stagiaire.email}")
            
        elif attestation.statut == 'refusée':
            msg = Message(
                subject="Attestation de stage — Demande refusée — ESPRIT Gestion des stages",
                sender=default_sender,
                recipients=[stagiaire.email],
                body=(
                    f"Bonjour {nom_stagiaire},\n\n"
                    f"Votre demande d'attestation de stage au sein de {nom_entreprise} a été refusée.\n\n"
                    f"Motif : {attestation.commentaire_rh or 'Non spécifié'}\n\n"
                    f"Pour toute précision, veuillez contacter le service compétent.\n\n"
                    f"Cordialement,\nLe Service des stages — ESPRIT"
                ),
            )
            mail.send(msg)
            logger.info(f"[ATTESTATION_TRAITEE_EMAIL] Email de refus envoyé à {stagiaire.email}")
        
    except Exception as e:
        logger.error(f"[ATTESTATION_TRAITEE_EMAIL] Échec: {e}", exc_info=True)
        
        
def _send_profile_update_email(user, changes, modifier_username, modifier_role):
    """
    Envoie un email de notification lors de la modification du profil d'un utilisateur
    """
    try:
        # Détail des changements
        changes_list = []
        field_labels = {
            'username': 'Nom d\'utilisateur',
            'email': 'Adresse email',
            'prenom': 'Prénom',
            'nom': 'Nom',
            'departement': 'Département',
            'fonction': 'Fonction',
            'type_stage': 'Type de stage',
            'role': 'Rôle',
            'password': 'Mot de passe'
        }
        
        # Construction de la liste des changements pour la version texte
        for field, (old_value, new_value) in changes.items():
            label = field_labels.get(field, field)
            if field == 'password':
                changes_list.append(f"• {label} : 🔒 Modifié")
            else:
                changes_list.append(f"• {label} : '{old_value or 'Non défini'}' → '{new_value or 'Non défini'}'")
        
        changes_text = "\n".join(changes_list) if changes_list else "Aucun changement détaillé"
        
        # Rôle de la personne qui a fait la modification
        role_label = {
            'admin': 'Administrateur',
            'RH': 'Responsable RH',
            'encadrant': 'Encadrant',
            'stagiaire': 'Stagiaire'
        }.get(modifier_role, modifier_role)
        
        # ✅ Construction des items HTML
        html_items = []
        for field, (old_value, new_value) in changes.items():
            label = field_labels.get(field, field)
            if field == 'password':
                # ✅ Affichage spécial pour le mot de passe
                html_items.append(f'<div class="change-item password-change">• <strong>{label}</strong> : <span style="color:#ED1C24; font-weight:600;">🔒 Modifié</span></div>')
            else:
                html_items.append(f'<div class="change-item">• <strong>{label}</strong> : <span class="old-value">{old_value or "Non défini"}</span> → <span class="new-value">{new_value or "Non défini"}</span></div>')
        
        html_changes = "".join(html_items)
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; background: #f5f5f5; margin: 0; padding: 20px; }}
                .container {{ max-width: 600px; margin: 0 auto; background: white; border-radius: 12px; padding: 30px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); }}
                .header {{ background: linear-gradient(135deg, #ED1C24 0%, #b5060c 100%); color: white; padding: 20px; border-radius: 10px 10px 0 0; text-align: center; margin: -30px -30px 20px -30px; }}
                .header h2 {{ margin: 0; font-size: 24px; }}
                .header p {{ margin: 5px 0 0 0; opacity: 0.8; }}
                .content {{ padding: 10px 0; }}
                .changes-box {{ background: #f8f9fa; padding: 15px; border-radius: 8px; border: 1px solid #e9ecef; margin: 15px 0; }}
                .change-item {{ padding: 4px 0; font-size: 14px; border-bottom: 1px solid #f1f1f1; }}
                .change-item:last-child {{ border-bottom: none; }}
                .old-value {{ color: #dc3545; text-decoration: line-through; }}
                .new-value {{ color: #28a745; font-weight: 600; }}
                .password-change {{ background: #fff3cd; padding: 2px 6px; border-radius: 4px; }}
                .footer {{ text-align: center; margin-top: 20px; padding-top: 20px; border-top: 1px solid #e9ecef; font-size: 12px; color: #6c757d; }}
                .alert {{ background: #fff3cd; padding: 12px; border-radius: 6px; border: 1px solid #ffc107; margin: 15px 0; color: #856404; }}
                .info {{ background: #d1ecf1; padding: 12px; border-radius: 6px; border: 1px solid #bee5eb; margin: 15px 0; color: #0c5460; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2>ESPRIT</h2>
                    <p>Notification de modification de profil</p>
                </div>
                <div class="content">
                    <h3 style="color:#1a1a1a;">Bonjour {user.prenom or ''} {user.nom or ''},</h3>
                    <p>Votre profil a été modifié par <strong>{modifier_username}</strong> ({role_label}).</p>
                    
                    <div class="info">
                        📅 Date de la modification : <strong>{datetime.now().strftime('%d/%m/%Y à %H:%M')}</strong>
                    </div>
                    
                    <div class="changes-box">
                        <h4 style="margin:0 0 10px 0; color:#1a1a1a;">📝 Détails des modifications :</h4>
                        {html_changes}
                    </div>
                    
                    <div class="alert">
                        ⚠️ <strong>Si vous n'êtes pas à l'origine de ces modifications</strong>, veuillez contacter immédiatement le Service des stages.
                    </div>
                    
                    <p style="font-size:14px;color:#6c757d;text-align:center;">
                        Pour toute question, contactez le Service des stages.
                    </p>
                </div>
                <div class="footer">
                    ESPRIT — Gestion des stages<br>
                    Ceci est un message automatique, ne pas y répondre.
                </div>
            </div>
        </body>
        </html>
        """
        
        # Version texte
        password_line = "\n• Mot de passe : 🔒 Modifié" if 'password' in changes else ""
        text_content = f"""
        Bonjour {user.prenom or ''} {user.nom or ''},
        
        Votre profil a été modifié par {modifier_username} ({role_label}).
        
        📅 Date de la modification : {datetime.now().strftime('%d/%m/%Y à %H:%M')}
        
        📝 Détails des modifications :
        {changes_text}
        
        ⚠️ Si vous n'êtes pas à l'origine de ces modifications, contactez immédiatement le Service des stages.
        
        Cordialement,
        Le Service des stages — ESPRIT
        """
        
        msg = Message(
            subject='📝 Notification de modification de profil — ESPRIT Gestion des stages',
            recipients=[user.email],
            html=html_content,
            body=text_content
        )
        mail.send(msg)
        logger.info(f"[PROFILE_UPDATE_EMAIL] Email de notification envoyé à {user.email}")
        return True
        
    except Exception as e:
        logger.error(f"[PROFILE_UPDATE_EMAIL] Échec envoi email à {user.email}: {e}")
        return False
    # ================== ROUTES ==================

@app.route('/', methods=['GET', 'POST'])
def home():
    return render_template("index.html")

@app.route('/static/<path:path>')
def serve_static(path):
    return send_from_directory('static', path)

@app.route('/favicon.ico')
def favicon():
    return ('', 204)

# ================== AUTH ROUTES ==================

@app.route('/api/register', methods=['POST'])
def register():
    try:
        data = request.get_json(silent=True) or {}
        username = data.get('username')
        nom = data.get('nom')        # ✅ AJOUT
        prenom = data.get('prenom')              # ✅ AJOUT
        email = data.get('email')
        password = data.get('password')
        role = data.get('role', 'stagiaire')
        type_stage = data.get('type_stage')
        cin = data.get('cin')
        phone = data.get('phone')
        adresse = data.get('adresse')
        departement = data.get('departement')
        fonction = data.get('fonction')

        
        # ✅ Validation des champs requis
        if not all([username, email, password]):
            return jsonify({'error': 'Champs requis manquants: username, email, password'}), 400
        
        # ✅ Validation de prenom et nom
        if not prenom:
            return jsonify({'error': 'Le prénom est requis'}), 400
        if not nom:
            return jsonify({'error': 'Le nom est requis'}), 400
        
        # ✅ Valider le rôle : l'inscription publique est strictement réservée au rôle stagiaire
        if role in ['RH', 'admin', 'encadrant']:
            logger.warning(f"[REGISTER] ⚠️ Tentative non autorisée d'attribution de rôle ({role}) depuis {request.remote_addr}")
            return jsonify({'error': f"Création non autorisée : le rôle '{role}' ne peut pas être attribué via l'inscription publique."}), 403

        if role != 'stagiaire':
            return jsonify({'error': "Rôle invalide. L'inscription publique est exclusivement réservée aux stagiaires."}), 400
        
        # ✅ Si stagiaire, vérifier le type_stage
        if role == 'stagiaire' and not type_stage:
            return jsonify({'error': 'Type de stage requis pour un stagiaire'}), 400
        if role == 'stagiaire' and type_stage not in ['Stage été', 'Stage technicien', 'PFE']:
            return jsonify({'error': 'Type de stage invalide'}), 400
        
        if cin and not re.match(r'^[0-9]{8}$', cin):
            return jsonify({'error': 'Le CIN doit être composé de 8 chiffres exactement'}), 400
        
        # ✅ Vérifier les doublons
        if User.query.filter_by(username=username).first():
            return jsonify({'error': 'Username already exists'}), 400
        if User.query.filter_by(email=email).first():
            return jsonify({'error': 'Email already exists'}), 400

        
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        
        # ✅ Créer l'utilisateur complet
        user = User(
            username=username,
            nom=nom,
            prenom=prenom,
            email=email,
            password=hashed_password,
            role=role,
            type_stage=type_stage if role == 'stagiaire' else None,
            cin=cin if cin else None,
            phone=phone if phone else None,
            adresse=adresse if adresse else None,
            departement=departement if departement else None,
            fonction=fonction if fonction else (
                'Stagiaire' if role == 'stagiaire' else ('Encadrant' if role == 'encadrant' else 'Responsable RH')
            ),
            is_verified=True
        )
        
        db.session.add(user)
        db.session.commit()

        
        logger.info(f"[REGISTER] ✅ Utilisateur créé: {username} (rôle: {role})")
        return jsonify({'message': 'Inscription réussie'}), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[REGISTER] ❌ Erreur: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/login', methods=['POST'])
@limit_route('10 per minute')
def login():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No JSON data provided'}), 400
            
        username = data.get('username')
        password = data.get('password')
        
        if not username or not password:
            return jsonify({'error': 'Username and password required'}), 400
        
        user = User.query.filter_by(username=username).first()
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)
            logger.info(f"[LOGIN] ✅ Utilisateur connecté: {username} (ID: {user.id}, Rôle: {user.role})")
            return jsonify({
                'message': 'Login successful',
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'role': user.role,
                    'departement': user.departement,
                    'type_stage': user.type_stage
                }
            }), 200
        else:
            logger.warning(f"[LOGIN] ❌ Tentative de connexion échouée pour: {username}")
            return jsonify({'error': 'Invalid credentials'}), 401
    except Exception as e:
        logger.error(f"[LOGIN] ❌ Erreur: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.after_request
def after_request(response):
    origin = request.headers.get('Origin')
    if _is_origin_allowed(origin):
        response.headers['Access-Control-Allow-Origin'] = origin if origin else ALLOWED_ORIGINS[0]
        response.headers['Vary'] = 'Origin'
        response.headers['Access-Control-Allow-Credentials'] = 'true'
    
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type,Authorization'
    response.headers['Access-Control-Allow-Methods'] = 'GET,PUT,POST,DELETE,OPTIONS'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
    
    if app.config.get('SESSION_COOKIE_SECURE'):
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    
    # SUPPRIMER LE CSP - Pas de header CSP
    # Si un header CSP existe déjà, le supprimer
    response.headers.pop('Content-Security-Policy', None)
    
    return response
@app.route('/api/login', methods=['OPTIONS'])
def options_login():
    response = make_response()
    origin = request.headers.get('Origin')
    if origin:
        response.headers['Access-Control-Allow-Origin'] = origin
    else:
        response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Credentials'] = 'true'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type,Authorization'
    response.headers['Access-Control-Allow-Methods'] = 'GET,PUT,POST,DELETE,OPTIONS'
    return response

@app.route('/api/<path:path>', methods=['OPTIONS'])
def options_handler(path):
    response = make_response()
    origin = request.headers.get('Origin')
    if origin:
        response.headers['Access-Control-Allow-Origin'] = origin
    else:
        response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Credentials'] = 'true'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type,Authorization'
    response.headers['Access-Control-Allow-Methods'] = 'GET,PUT,POST,DELETE,OPTIONS'
    return response





@app.route('/api/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    return jsonify({'message': 'Logout successful'}), 200
# ============================================================
# ✅ AJOUTER ICI - CHANGER LE MOT DE PASSE
# ============================================================
@app.route('/api/change-password', methods=['POST'])
@login_required
def change_password():
    """
    Route dédiée pour changer le mot de passe de l'utilisateur connecté.
    Accessible à tous les utilisateurs authentifiés.
    """
    try:
        data = request.get_json(silent=True) or {}
        new_password = data.get('new_password')
        confirm_password = data.get('confirm_password')
        
        # Vérifier que les champs sont présents
        if not new_password:
            return jsonify({'error': 'Le nouveau mot de passe est requis.'}), 400
        
        if not confirm_password:
            return jsonify({'error': 'La confirmation du mot de passe est requise.'}), 400
        
        # Vérifier que les mots de passe correspondent
        if new_password != confirm_password:
            return jsonify({'error': 'Les mots de passe ne correspondent pas.'}), 400
        
        # Vérifier la longueur
        if len(new_password) < 8:
            return jsonify({'error': 'Le mot de passe doit contenir au moins 8 caractères.'}), 400
        
        # Vérifier que le mot de passe n'est pas trop faible
        if new_password == '000000':
            return jsonify({'error': 'Le mot de passe "000000" est trop faible. Veuillez choisir un mot de passe plus sécurisé.'}), 400
        
        # Vérifier que le nouveau mot de passe est différent de l'ancien
        if bcrypt.check_password_hash(current_user.password, new_password):
            return jsonify({'error': 'Le nouveau mot de passe doit être différent de l\'ancien.'}), 400
        
        # Mettre à jour le mot de passe
        current_user.password = bcrypt.generate_password_hash(new_password).decode('utf-8')
        db.session.commit()
        
        logger.info(f"[CHANGE_PASSWORD] ✅ Utilisateur {current_user.id} ({current_user.username}) a changé son mot de passe")
        
        # Envoyer un email de confirmation
        try:
            from flask_mail import Message
            msg = Message(
                subject='Confirmation de changement de mot de passe — ESPRIT Gestion des stages',
                recipients=[current_user.email],
                body=(
                    f"Bonjour {current_user.username},\n\n"
                    f"Votre mot de passe a été changé avec succès.\n\n"
                    f"Si vous n'êtes pas à l'origine de cette modification, contactez immédiatement le Service des stages.\n\n"
                    f"Cordialement,\nLe Service des stages — ESPRIT"
                ),
            )
            mail.send(msg)
            logger.info(f"[CHANGE_PASSWORD] Email de confirmation envoyé à {current_user.email}")
        except Exception as e:
            logger.warning(f"[CHANGE_PASSWORD] Échec envoi email confirmation: {e}")
        
        return jsonify({'message': 'Mot de passe changé avec succès'}), 200
        
    except Exception as e:
        logger.error(f"[CHANGE_PASSWORD] Erreur: {e}", exc_info=True)
        db.session.rollback()
        return jsonify({'error': 'Erreur serveur lors du changement de mot de passe.'}), 500

@app.route('/api/user')
def get_user():
    if not current_user.is_authenticated:
        logger.info('[API_USER] anonymous request authenticated=False')
        return jsonify({'authenticated': False, 'error': 'Non authentifié'}), 401
    
    logger.info(
    '[API_USER] authenticated=True id=%s username=%s role=%s email=%s departement=%r type_stage=%r',
    current_user.id,
    current_user.username,
    current_user.role,
    current_user.email,
    current_user.departement,
    current_user.type_stage,
)
    return jsonify({
        'authenticated': True,
        'user': {
            'id': current_user.id,
            'username': current_user.username,
            'prenom': getattr(current_user, 'prenom', None),
            'nom': getattr(current_user, 'nom', None),
            'email': current_user.email,
            'role': current_user.role,
            'departement': current_user.departement,
            'fonction': getattr(current_user, 'fonction', None),
            'type_stage': current_user.type_stage,
            'cin': getattr(current_user, 'cin', None),
            'phone': getattr(current_user, 'phone', None),
            'adresse': getattr(current_user, 'adresse', None),
            'created_at': current_user.created_at.isoformat() if getattr(current_user, 'created_at', None) else None
        }
    }), 200

    
    # ============================================================
# CHANGEMENT DE MOT DE PASSE AVEC VÉRIFICATION PAR EMAIL
# ============================================================

@app.route('/api/change-password/init', methods=['POST'])
@login_required
def change_password_init():
    """
    Étape 1: Initialisation du changement de mot de passe
    Vérifie l'ancien mot de passe et envoie un code par email
    """
    try:
        data = request.get_json(silent=True) or {}
        old_password = data.get('old_password')
        new_password = data.get('new_password')
        confirm_password = data.get('confirm_password')
        
        # Vérification des champs
        if not old_password:
            return jsonify({'error': 'L\'ancien mot de passe est requis.'}), 400
        if not new_password:
            return jsonify({'error': 'Le nouveau mot de passe est requis.'}), 400
        if not confirm_password:
            return jsonify({'error': 'La confirmation du mot de passe est requise.'}), 400
        
        # Vérifier que l'ancien mot de passe est correct
        if not bcrypt.check_password_hash(current_user.password, old_password):
            return jsonify({'error': 'Ancien mot de passe incorrect.'}), 400
        
        # Vérifier que les nouveaux mots de passe correspondent
        if new_password != confirm_password:
            return jsonify({'error': 'Les mots de passe ne correspondent pas.'}), 400
        
        # Vérifier la longueur
        if len(new_password) < 8:
            return jsonify({'error': 'Le mot de passe doit contenir au moins 8 caractères.'}), 400
        
        # Vérifier que le mot de passe n'est pas trop faible
        if new_password in ['000000', '123456', 'password']:
            return jsonify({'error': 'Le mot de passe est trop faible. Veuillez en choisir un plus sécurisé.'}), 400
        
        # Vérifier que le nouveau mot de passe est différent de l'ancien
        if bcrypt.check_password_hash(current_user.password, new_password):
            return jsonify({'error': 'Le nouveau mot de passe doit être différent de l\'ancien.'}), 400
        
        # Générer un code de vérification
        code = generate_verification_code()
        
        # Supprimer les anciens codes non utilisés
        PasswordChangeVerification.query.filter_by(
            user_id=current_user.id,
            used=False
        ).delete()
        
        # Créer une nouvelle vérification
        verification = PasswordChangeVerification(
            user_id=current_user.id,
            email=current_user.email,
            code=code,
            expires_at=datetime.utcnow() + timedelta(minutes=10)
        )
        db.session.add(verification)
        db.session.commit()
        
        # Envoyer le code par email
        sent = send_password_change_email(current_user.email, code, current_user.username)
        
        if not sent:
            logger.warning(f"[CHANGE_PASSWORD] Échec d'envoi du code à {current_user.email}")
            return jsonify({'error': 'Erreur lors de l\'envoi du code de vérification.'}), 500
        
        logger.info(f"[CHANGE_PASSWORD] Code envoyé à {current_user.email} pour l'utilisateur {current_user.id}")
        
        return jsonify({
            'message': f'Code de vérification envoyé à {current_user.email}',
            'verification_id': verification.id,
            'expires_in': 600
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[CHANGE_PASSWORD_INIT] Erreur: {e}", exc_info=True)
        return jsonify({'error': 'Erreur serveur lors de l\'initialisation.'}), 500


@app.route('/api/change-password/verify', methods=['POST'])
@login_required
def change_password_verify():
    """
    Étape 2: Vérification du code et changement du mot de passe
    """
    try:
        data = request.get_json(silent=True) or {}
        verification_id = data.get('verification_id')
        code = data.get('code', '').strip()
        new_password = data.get('new_password')
        
        if not verification_id or not code:
            return jsonify({'error': 'ID de vérification et code requis.'}), 400
        
        if not new_password:
            return jsonify({'error': 'Le nouveau mot de passe est requis.'}), 400
        
        # Vérifier la vérification
        verification = db.session.get(PasswordChangeVerification, verification_id)
        
        if not verification:
            return jsonify({'error': 'Session de vérification invalide.'}), 400
        
        if verification.user_id != current_user.id:
            return jsonify({'error': 'Accès non autorisé.'}), 403
        
        if verification.used:
            return jsonify({'error': 'Ce code a déjà été utilisé.'}), 400
        
        if verification.expires_at < datetime.utcnow():
            return jsonify({'error': 'Le code a expiré. Veuillez recommencer.'}), 400
        
        # Vérifier le code
        verification.attempts += 1
        
        if verification.attempts > 5:
            verification.expires_at = datetime.utcnow()
            db.session.commit()
            return jsonify({'error': 'Trop de tentatives. Veuillez recommencer.'}), 400
        
        if verification.code != code:
            db.session.commit()
            return jsonify({'error': 'Code invalide.'}), 400
        
        # Marquer comme utilisé
        verification.used = True
        
        # Mettre à jour le mot de passe
        current_user.password = bcrypt.generate_password_hash(new_password).decode('utf-8')
        db.session.commit()
        
        logger.info(f"[CHANGE_PASSWORD] ✅ Mot de passe changé pour l'utilisateur {current_user.id} ({current_user.username})")
        
        # ✅ ENVOYER L'EMAIL DE CONFIRMATION
        try:
            html_content = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <style>
                    body {{ font-family: Arial, sans-serif; background: #f5f5f5; margin: 0; padding: 20px; }}
                    .container {{ max-width: 600px; margin: 0 auto; background: white; border-radius: 12px; padding: 30px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); }}
                    .header {{ background: linear-gradient(135deg, #ED1C24 0%, #b5060c 100%); color: white; padding: 20px; border-radius: 10px 10px 0 0; text-align: center; margin: -30px -30px 20px -30px; }}
                    .header h2 {{ margin: 0; font-size: 24px; }}
                    .header p {{ margin: 5px 0 0 0; opacity: 0.8; }}
                    .content {{ padding: 10px 0; }}
                    .success-icon {{ font-size: 48px; text-align: center; color: #28a745; margin: 10px 0; }}
                    .footer {{ text-align: center; margin-top: 20px; padding-top: 20px; border-top: 1px solid #e9ecef; font-size: 12px; color: #6c757d; }}
                    .alert {{ background: #fff3cd; padding: 12px; border-radius: 6px; border: 1px solid #ffc107; margin: 15px 0; color: #856404; }}
                    .info-box {{ background: #f8f9fa; padding: 12px; border-radius: 6px; border: 1px solid #e9ecef; margin: 10px 0; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <h2>ESPRIT</h2>
                        <p>Confirmation de changement de mot de passe</p>
                    </div>
                    <div class="content">
                        <div class="success-icon">✅</div>
                        <h3 style="text-align:center;color:#1a1a1a;">Bonjour {current_user.username},</h3>
                        <p style="text-align:center;font-size:16px;">Votre mot de passe a été <strong style="color:#ED1C24;">changé avec succès</strong>.</p>
                        
                        <div class="info-box">
                            <p style="margin:0;font-size:13px;color:#495057;">
                                <strong>📌 Détails du changement :</strong><br>
                                • Utilisateur : <strong>{current_user.username}</strong><br>
                                • Email : <strong>{current_user.email}</strong><br>
                                • Date : <strong>{datetime.now().strftime('%d/%m/%Y à %H:%M')}</strong>
                            </p>
                        </div>
                        
                        <div class="alert">
                            ⚠️ <strong>Attention :</strong> Si vous n'êtes pas à l'origine de cette modification, contactez immédiatement le Service des stages.
                        </div>
                        
                        <p style="font-size:14px;color:#6c757d;text-align:center;">
                            Pour toute question, contactez le Service des stages.
                        </p>
                    </div>
                    <div class="footer">
                        ESPRIT — Gestion des stages<br>
                        Ceci est un message automatique, ne pas y répondre.
                    </div>
                </div>
            </body>
            </html>
            """
            
            msg = Message(
                subject='Confirmation de changement de mot de passe — ESPRIT Gestion des stages',
                recipients=[current_user.email],
                html=html_content,
                body=(
                    f"Bonjour {current_user.username},\n\n"
                    f"Votre mot de passe a été changé avec succès.\n\n"
                    f"📌 Détails du changement :\n"
                    f"  • Utilisateur : {current_user.username}\n"
                    f"  • Email : {current_user.email}\n"
                    f"  • Date : {datetime.now().strftime('%d/%m/%Y à %H:%M')}\n\n"
                    f"Si vous n'êtes pas à l'origine de cette modification, contactez immédiatement le Service des stages.\n\n"
                    f"Cordialement,\nLe Service des stages — ESPRIT"
                )
            )
            mail.send(msg)
            logger.info(f"[CHANGE_PASSWORD] ✅ Email de confirmation HTML envoyé à {current_user.email}")
        except Exception as e:
            logger.warning(f"[CHANGE_PASSWORD] ⚠️ Échec envoi email confirmation: {e}")
            # Ne pas bloquer la procédure si l'email échoue
        
        return jsonify({
            'message': 'Mot de passe changé avec succès ! Un email de confirmation vous a été envoyé.'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[CHANGE_PASSWORD_VERIFY] Erreur: {e}", exc_info=True)
        return jsonify({'error': 'Erreur serveur lors de la vérification.'}), 500


@app.route('/api/change-password/resend', methods=['POST'])
@login_required
def change_password_resend():
    """
    Renvoyer le code de vérification par email
    """
    try:
        data = request.get_json(silent=True) or {}
        verification_id = data.get('verification_id')
        
        if not verification_id:
            return jsonify({'error': 'ID de vérification requis.'}), 400
        
        verification = db.session.get(PasswordChangeVerification, verification_id)
        
        if not verification:
            return jsonify({'error': 'Session de vérification invalide.'}), 400
        
        if verification.user_id != current_user.id:
            return jsonify({'error': 'Accès non autorisé.'}), 403
        
        if verification.used:
            return jsonify({'error': 'Cette session est déjà validée.'}), 400
        
        # Vérifier le taux de renvoi
        if verification.attempts > 0:
            last_attempt = verification.created_at + timedelta(seconds=30 * verification.attempts)
            if last_attempt > datetime.utcnow():
                remaining = int((last_attempt - datetime.utcnow()).total_seconds())
                return jsonify({
                    'error': f'Veuillez attendre {remaining} secondes avant de renvoyer un code.'
                }), 429
        
        # Générer un nouveau code
        new_code = generate_verification_code()
        verification.code = new_code
        verification.expires_at = datetime.utcnow() + timedelta(minutes=10)
        verification.attempts += 1
        db.session.commit()
        
        # Envoyer le nouveau code
        sent = send_password_change_email(current_user.email, new_code, current_user.username)
        
        if not sent:
            logger.warning(f"[CHANGE_PASSWORD] Échec renvoi du code à {current_user.email}")
            return jsonify({'error': 'Erreur lors de l\'envoi du code.'}), 500
        
        return jsonify({
            'message': f'Nouveau code envoyé à {current_user.email}',
            'expires_in': 600
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[CHANGE_PASSWORD_RESEND] Erreur: {e}", exc_info=True)
        return jsonify({'error': 'Erreur serveur.'}), 500


def send_password_change_email(email, code, username):
    """
    Envoie le code de vérification pour le changement de mot de passe
    """
    try:
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; background: #f5f5f5; margin: 0; padding: 20px; }}
                .container {{ max-width: 600px; margin: 0 auto; background: white; border-radius: 12px; padding: 30px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); }}
                .header {{ background: linear-gradient(135deg, #ED1C24 0%, #b5060c 100%); color: white; padding: 20px; border-radius: 10px 10px 0 0; text-align: center; margin: -30px -30px 20px -30px; }}
                .code {{ font-size: 48px; font-weight: 900; color: #ED1C24; text-align: center; padding: 20px; background: #f8f9fa; border-radius: 8px; letter-spacing: 8px; margin: 20px 0; }}
                .info {{ color: #6c757d; font-size: 14px; text-align: center; }}
                .warning {{ background: #fff3cd; padding: 12px; border-radius: 6px; border: 1px solid #ffc107; margin: 15px 0; color: #856404; }}
                .footer {{ text-align: center; margin-top: 20px; padding-top: 20px; border-top: 1px solid #e9ecef; font-size: 12px; color: #6c757d; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2 style="margin:0;">ESPRIT</h2>
                    <p style="margin:5px 0 0 0;opacity:0.8;">Changement de mot de passe</p>
                </div>
                
                <h3 style="color:#1a1a1a;">Bonjour {username},</h3>
                
                <p>Nous avons reçu une demande de changement de mot de passe pour votre compte.</p>
                
                <div class="warning">
                    ⚠️ <strong>Attention :</strong> Si vous n'êtes pas à l'origine de cette demande, contactez immédiatement le Service des stages.
                </div>
                
                <p style="font-weight:600;color:#1a1a1a;">Votre code de vérification est :</p>
                
                <div class="code">{code}</div>
                
                <div class="info">
                    ⏰ Ce code expire dans <strong>10 minutes</strong>.<br>
                    🔒 Ne le partagez avec personne.
                </div>
                
                <div class="footer">
                    ESPRIT — Gestion des stages<br>
                    Ceci est un message automatique, ne pas y répondre.
                </div>
            </div>
        </body>
        </html>
        """
        
        msg = Message(
            subject="🔐 Code de vérification — Changement de mot de passe — ESPRIT Gestion des stages",
            recipients=[email],
            html=html_content
        )
        mail.send(msg)
        logger.info(f"[CHANGE_PASSWORD_EMAIL] Code envoyé à {email}")
        return True
        
    except Exception as e:
        logger.error(f"[CHANGE_PASSWORD_EMAIL] Erreur: {e}")
        return False

# ================== ROUTES D'INSCRIPTION AVEC EMAIL ==================

@app.route('/api/register/init', methods=['POST'])
@limit_route('5 per minute')
def init_registration():
    """
    Étape 1: Initialisation de l'inscription
    Envoie le code par EMAIL à l'adresse saisie
    """
    try:
        data = request.get_json(silent=True) or {}
        
        # Récupérer les données
        prenom = (data.get('prenom') or '').strip()
        nom = (data.get('nom') or '').strip()
        email = (data.get('email') or '').strip().lower()
        phone = (data.get('phone') or '').strip()
        cin = (data.get('cin') or '').strip()
        username = (data.get('username') or '').strip()
        password = data.get('password', '')
        type_stage = (data.get('type_stage') or '').strip()
        role = (data.get('role') or '').strip()
        
        # Validation
        errors = []
        
        if not prenom:
            errors.append("Prénom requis")
        if not nom:
            errors.append("Nom requis")
        if not email:
            errors.append("Email requis")
        if not phone:
            errors.append("Numéro de téléphone requis")
        if not cin:
            errors.append("Numéro CIN requis")
        if not username:
            errors.append("Nom d'utilisateur requis")
        if not password or len(password) < 6:
            errors.append("Mot de passe (min 6 caractères)")
        
        if role in ['RH', 'admin', 'encadrant']:
            errors.append(f"Le rôle '{role}' ne peut pas être attribué via l'inscription publique.")
        elif role != 'stagiaire':
            errors.append("Rôle non autorisé. L'inscription publique est exclusivement réservée aux stagiaires.")
        
        if role == 'stagiaire' and not type_stage:
            errors.append("Type de stage requis pour les stagiaires")
        
        if role == 'stagiaire' and type_stage not in ['Stage été', 'Stage technicien', 'PFE']:
            errors.append("Type de stage invalide")
        
        if not re.match(r'^[0-9]{8}$', cin):
            errors.append("Le CIN doit être composé de 8 chiffres exactement")
        
        if not validate_phone(phone):
            errors.append("Numéro de téléphone invalide (ex: +216XXXXXXXX ou 0XXXXXXXX)")
        
        if User.query.filter(db.func.lower(User.email) == email).first():
            errors.append("Cet email est déjà utilisé")
        
        if User.query.filter_by(username=username).first():
            errors.append("Ce nom d'utilisateur est déjà pris")
        
        if User.query.filter_by(cin=cin).first():
            errors.append("Ce numéro CIN est déjà utilisé")
        
        if User.query.filter_by(phone=phone).first():
            errors.append("Ce numéro de téléphone est déjà utilisé")
        
        if errors:
            return jsonify({'errors': errors}), 400
        
        # Vérifier les tentatives d'inscription
        ip = request.remote_addr
        attempt = RegistrationAttempt.query.filter_by(ip=ip).first()
        if attempt and attempt.blocked_until and attempt.blocked_until > datetime.utcnow():
            return jsonify({
                'error': f'Trop de tentatives. Veuillez réessayer après {attempt.blocked_until.strftime("%H:%M")}'
            }), 429
        
        # Générer un code de vérification
        code = generate_verification_code()
        
        # Créer une entrée de vérification temporaire
        verification = PhoneVerification(
            phone=phone,
            code=code,
            type_stage=type_stage if role == 'stagiaire' else None,
            prenom=prenom,
            nom=nom,
            email=email,
            cin=cin,
            username=username,
            password=bcrypt.generate_password_hash(password).decode('utf-8'),
            expires_at=datetime.utcnow() + timedelta(minutes=5)
        )
        db.session.add(verification)
        db.session.commit()
        
        # ✅ Envoyer le code par EMAIL à l'adresse saisie
        sent = send_verification_email(email, code, prenom, nom)
        
        if not sent:
            # En cas d'échec, on log le code mais on continue
            logger.warning(f"[EMAIL] Échec d'envoi à {email}, code: {code}")
        
        return jsonify({
            'message': f'Code de vérification envoyé à {email}',
            'verification_id': verification.id,
            'expires_in': 300
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[REGISTER_INIT] Erreur: {e}", exc_info=True)
        return jsonify({'error': f'Erreur serveur: {str(e)}'}), 500

@app.route('/api/register/verify', methods=['POST'])
@limit_route('5 per minute')
def verify_registration():

    # Étape 2: Vérification du code reçu par email
    try:
        data = request.get_json(silent=True) or {}
        verification_id = data.get('verification_id')
        code = data.get('code', '').strip()
        
        if not verification_id or not code:
            return jsonify({'error': 'ID de vérification et code requis'}), 400
        
        verification = db.session.get(PhoneVerification, verification_id)
        
        if not verification:
            return jsonify({'error': 'Session de vérification invalide'}), 400
        
        if verification.used:
            return jsonify({'error': 'Ce code a déjà été utilisé'}), 400
        
        if verification.is_verified:
            return jsonify({'error': 'Ce numéro est déjà vérifié'}), 400
        
        if verification.expires_at < datetime.utcnow():
            return jsonify({'error': 'Le code a expiré. Veuillez recommencer.'}), 400
        
        verification.attempts += 1
        
        if verification.attempts > 5:
            verification.expires_at = datetime.utcnow()
            db.session.commit()
            return jsonify({'error': 'Trop de tentatives. Veuillez recommencer.'}), 400
        
        if verification.code != code:
            db.session.commit()
            return jsonify({'error': 'Code invalide'}), 400
        
        verification.is_verified = True
        verification.used = True
        db.session.commit()
        
        hashed_password = verification.password or bcrypt.generate_password_hash('000000').decode('utf-8')
        
        # ✅ SÉCURISATION PHASE 6.2 : L'auto-inscription est strictement réservée au rôle stagiaire
        verif_role = getattr(verification, 'role', None)
        if verif_role and verif_role in ['RH', 'admin', 'encadrant']:
            logger.warning(
                f"[REGISTER] ⚠️ Tentative non autorisée de finalisation d'inscription avec rôle '{verif_role}' pour {verification.email} depuis {request.remote_addr}"
            )
            return jsonify({'error': f"Création non autorisée : le rôle '{verif_role}' ne peut pas être attribué via l'inscription publique."}), 403

        user_role = 'stagiaire'
        
        # ✅ VALIDATION DU TYPE DE STAGE (PHASE 6.2.1)
        # Le type de stage est obligatoire pour tout stagiaire. Une demande incomplète ou incohérente
        # est rejetée proprement plutôt que d'être masquée par une valeur par défaut arbitraire.
        if not verification.type_stage or verification.type_stage not in ['Stage été', 'Stage technicien', 'PFE']:
            logger.warning(
                f"[REGISTER] ⚠️ Tentative de finalisation d'inscription avec type de stage invalide ou manquant ({verification.type_stage}) pour {verification.email} depuis {request.remote_addr}"
            )
            return jsonify({'error': "Demande d'inscription invalide : le type de stage est obligatoire et doit être valide (Stage été, Stage technicien, PFE)."}), 400

        user = User(
            username=verification.username,
            prenom=verification.prenom,
            nom=verification.nom,
            email=verification.email,
            cin=verification.cin,
            phone=verification.phone,
            password=hashed_password,
            role=user_role,
            type_stage=verification.type_stage,
            fonction='Stagiaire',
            is_verified=True
        )
        
        db.session.add(user)
        db.session.commit()
        login_user(user)
        db.session.delete(verification)
        db.session.commit()
        
        # ✅ ENVOYER L'EMAIL DE BIENVENUE POUR AUTO-INSCRIPTION
        try:
            logger.info(f"[DEBUG] Tentative d'envoi email de bienvenue à {user.email}")
            _send_self_registration_email(user.username, user.email, user.role)
            logger.info(f"[DEBUG] ✅ Email de bienvenue envoyé avec succès à {user.email}")
        except Exception as e:
            logger.error(f"[DEBUG] ❌ Erreur envoi email de bienvenue: {e}")
            logger.warning(f"[REGISTER] Erreur envoi email bienvenue: {e}")
        
        return jsonify({
            'message': 'Inscription réussie',
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': user.role,
                'type_stage': user.type_stage
            }
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[REGISTER_VERIFY] Erreur: {e}", exc_info=True)
        return jsonify({'error': f'Erreur serveur: {str(e)}'}), 500
@app.route('/api/register/resend', methods=['POST'])
@limit_route('3 per minute')
def resend_verification_code():
    # Renvoyer le code de vérification par email
    try:
        data = request.get_json(silent=True) or {}
        verification_id = data.get('verification_id')
        
        if not verification_id:
            return jsonify({'error': 'ID de vérification requis'}), 400
        
        verification = db.session.get(PhoneVerification, verification_id)
        
        if not verification:
            return jsonify({'error': 'Session de vérification invalide'}), 400
        
        if verification.used or verification.is_verified:
            return jsonify({'error': 'Cette session est déjà validée'}), 400
        
        if verification.attempts > 0:
            last_attempt = verification.created_at + timedelta(seconds=30 * verification.attempts)
            if last_attempt > datetime.utcnow():
                remaining = int((last_attempt - datetime.utcnow()).total_seconds())
                return jsonify({
                    'error': f'Veuillez attendre {remaining} secondes avant de renvoyer un code'
                }), 429
        
        new_code = generate_verification_code()
        verification.code = new_code
        verification.expires_at = datetime.utcnow() + timedelta(minutes=5)
        verification.attempts += 1
        db.session.commit()
        
        # ✅ Renvoyer par EMAIL à l'adresse stockée
        sent = send_verification_email(
            verification.email,
            new_code,
            verification.prenom,
            verification.nom
        )
        
        if not sent:
            logger.warning(f"[EMAIL] Échec renvoi à {verification.email}, code: {new_code}")
        
        return jsonify({
            'message': f'Nouveau code envoyé à {verification.email}',
            'expires_in': 300
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[REGISTER_RESEND] Erreur: {e}", exc_info=True)
        return jsonify({'error': f'Erreur serveur: {str(e)}'}), 500


@app.route('/api/forgot-password', methods=['POST'])
@limit_route('5 per minute')
def forgot_password():
    """Route pour demander la réinitialisation du mot de passe."""
    try:
        data = request.get_json(silent=True) or {}
        email = (data.get('email') or '').strip().lower()
        
        if not email:
            return jsonify({'error': 'Email requis'}), 400
        
        generic_msg = 'Si cet email existe, un lien de réinitialisation a été envoyé.'
        
        user = User.query.filter(db.func.lower(User.email) == email).first()
        
        if not user:
            return jsonify({'message': generic_msg}), 200
        
        token = serializer.dumps(user.email, salt='password-reset-salt')
        reset_url = url_for('reset_password_page', token=token, _external=True)
        
        if not app.config.get('MAIL_USERNAME') or not app.config.get('MAIL_PASSWORD'):
            logger.warning('[FORGOT_PASSWORD] SMTP not configured.')
            return jsonify({'message': generic_msg}), 200
        
        html_body = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{
            font-family: Arial, sans-serif;
            background: #f5f5f5;
            margin: 0;
            padding: 20px;
        }}
        .container {{
            max-width: 600px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            padding: 30px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        }}
        .header {{
            background: linear-gradient(135deg, #ED1C24 0%, #b5060c 100%);
            color: white;
            padding: 20px;
            border-radius: 10px 10px 0 0;
            text-align: center;
            margin: -30px -30px 20px -30px;
        }}
        .header h2 {{
            margin: 0;
            font-size: 24px;
        }}
        .header p {{
            margin: 5px 0 0 0;
            opacity: 0.8;
        }}
        .content {{
            padding: 20px;
            border: 1px solid #ddd;
            border-radius: 0 0 10px 10px;
        }}
        .warning {{
            background: #fff3cd;
            padding: 10px;
            border-radius: 5px;
            border: 1px solid #ffc107;
            margin: 15px 0;
            color: #856404;
        }}
        .button {{
            display: inline-block;
            padding: 12px 30px;
            background: #ED1C24;
            color: white;
            text-decoration: none;
            border-radius: 5px;
            font-weight: bold;
        }}
        .button:hover {{
            background: #b5060c;
        }}
        .footer {{
            margin-top: 20px;
            font-size: 12px;
            color: #999;
            text-align: center;
            border-top: 1px solid #ddd;
            padding-top: 10px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h2 style="margin:0;">ESPRIT</h2>
            <p style="margin:5px 0 0 0;opacity:0.8;">Réinitialisation des identifiants</p>
        </div>
        <div class="content">
            <h3>Bonjour {user.username},</h3>
            <p>Nous avons reçu une demande de réinitialisation de vos identifiants.</p>
            <div class="warning">
                <strong>Ce lien expire dans 1 heure.</strong>
            </div>
            <p style="text-align:center;margin:30px 0;">
                <a href="{reset_url}" class="button">Réinitialiser mes identifiants</a>
            </p>
            <p style="font-size:14px;color:#666;">
                Si vous n'avez pas demandé cette réinitialisation, ignorez cet email.
            </p>
            <div class="footer">
                ESPRIT — Gestion des stages<br>
                Ceci est un message automatique, ne pas y répondre.
            </div>
        </div>
    </div>
</body>
</html>
"""
        
        msg = Message(
            subject='Réinitialisation de vos identifiants — ESPRIT Gestion des stages',
            recipients=[user.email],
            html=html_body,
            body=(
                f"Bonjour {user.username},\n\n"
                f"Pour réinitialiser vos identifiants, cliquez sur ce lien : {reset_url}\n\n"
                f"Ce lien expire dans 1 heure."
            ),
        )
        mail.send(msg)
        logger.info(f"[FORGOT_PASSWORD] Email envoyé à {user.email}")
        return jsonify({'message': generic_msg}), 200
        
    except Exception as e:
        logger.error(f"[FORGOT_PASSWORD] Erreur: {e}", exc_info=True)
        return jsonify({'error': 'Erreur lors de l\'envoi de l\'email.'}), 500

# ================== PAGE DE RÉINITIALISATION ==================

@app.route('/reset-password/<token>')
def reset_password_page(token):
    """Affiche la page de réinitialisation du mot de passe."""
    try:
        serializer.loads(token, salt='password-reset-salt', max_age=3600)
        return render_template('reset_password.html')
    except SignatureExpired:
        return render_template('reset_password_invalid.html'), 400
    except BadSignature:
        return render_template('reset_password_invalid.html'), 400

# ================== API DE RÉINITIALISATION ==================

@app.route('/api/reset-password/<token>', methods=['POST'])
@limit_route('5 per minute')
def api_reset_password(token):
    try:
        data = request.get_json(silent=True) or {}
        new_password = data.get('password')
        new_username = data.get('username', '').strip()
        
        try:
            email = serializer.loads(token, salt='password-reset-salt', max_age=3600)
        except SignatureExpired:
            return jsonify({'error': 'Le lien de réinitialisation a expiré (1h). Veuillez refaire une demande.'}), 400
        except BadSignature:
            return jsonify({'error': 'Lien de réinitialisation invalide.'}), 400
        
        user = User.query.filter_by(email=email).first()
        if not user:
            return jsonify({'error': 'Utilisateur non trouvé.'}), 404
        
        updates = []
        
        if new_password:
            if len(new_password) < 8:
                return jsonify({'error': 'Le mot de passe doit contenir au moins 8 caractères'}), 400
            
            import re
            if not re.search(r'[A-Z]', new_password):
                return jsonify({'error': 'Le mot de passe doit contenir au moins une majuscule'}), 400
            if not re.search(r'[a-z]', new_password):
                return jsonify({'error': 'Le mot de passe doit contenir au moins une minuscule'}), 400
            if not re.search(r'\d', new_password):
                return jsonify({'error': 'Le mot de passe doit contenir au moins un chiffre'}), 400
            
            if bcrypt.check_password_hash(user.password, new_password):
                return jsonify({'error': 'Le nouveau mot de passe doit être différent de l\'ancien.'}), 400
            
            user.password = bcrypt.generate_password_hash(new_password).decode('utf-8')
            updates.append('mot de passe')
        
        if new_username:
            existing_user = User.query.filter(
                db.func.lower(User.username) == new_username.lower(),
                User.id != user.id
            ).first()
            
            if existing_user:
                return jsonify({'error': 'Ce nom d\'utilisateur est déjà pris.'}), 400
            
            if len(new_username) < 3:
                return jsonify({'error': 'Le nom d\'utilisateur doit contenir au moins 3 caractères.'}), 400
            
            if not re.match(r'^[a-zA-Z0-9._-]+$', new_username):
                return jsonify({'error': 'Le nom d\'utilisateur ne peut contenir que des lettres, chiffres, points, tirets et underscores.'}), 400
            
            if new_username.lower() == user.username.lower():
                return jsonify({'error': 'Le nouveau nom d\'utilisateur doit être différent de l\'ancien.'}), 400
            
            old_username = user.username
            user.username = new_username
            updates.append(f'nom d\'utilisateur (de "{old_username}" à "{new_username}")')
        
        if not updates:
            return jsonify({'error': 'Aucune modification demandée.'}), 400
        
        db.session.commit()
        
        try:
            update_text = " et ".join(updates)
            confirm_msg = Message(
                subject='Confirmation de modification d\'identifiants — ESPRIT Gestion des stages',
                recipients=[user.email],
                body=(
                    f"Bonjour {user.username if new_username else user.username},\n\n"
                    f"Votre {update_text} a{' été' if len(updates) > 1 else ''} modifié{'s' if len(updates) > 1 else ''} avec succès.\n\n"
                    f"📌 Nouveaux identifiants :\n"
                    f"  Nom d'utilisateur : {user.username}\n"
                    f"  {'Mot de passe : [MODIFIÉ]' if new_password else 'Mot de passe : [INCHANGÉ]'}\n\n"
                    f"Si vous n'êtes pas à l'origine de cette modification, contactez immédiatement le Service des stages.\n\n"
                    f"Cordialement,\nLe Service des stages — ESPRIT"
                ),
            )
            mail.send(confirm_msg)
            logger.info(f"[RESET_PASSWORD] Email de confirmation envoyé à {user.email} - Modifications: {update_text}")
        except Exception as e:
            logger.warning(f"[RESET_PASSWORD] Échec envoi email confirmation: {e}")
        
        return jsonify({
            'message': f'Modification(s) effectuée(s) avec succès: {", ".join(updates)}.',
            'updated_username': user.username if new_username else None,
            'updated_password': bool(new_password)
        }), 200
        
    except Exception as e:
        logger.error(f"[RESET_PASSWORD] Exception: {e}", exc_info=True)
        return jsonify({'error': 'Erreur serveur lors de la réinitialisation.'}), 500

# ================== ADMIN ROUTES ==================

@app.route('/admin')
@require_roles('admin')
def admin_page():
    resp = make_response(render_template('admin.html'))
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = '0'
    return resp

@app.route('/api/admin/overview', methods=['GET'])
@require_roles('admin')
def admin_overview():
    total_users = User.query.count()
    total_admins = User.query.filter_by(role='admin').count()
    total_rh = User.query.filter_by(role='RH').count()
    total_encadrants = User.query.filter_by(role='encadrant').count()
    total_stagiaires = User.query.filter_by(role='stagiaire').count()
    total_projets = Projet.query.count()
    total_affectations = AffectationStagiaireEncadrant.query.count()
    total_rapports = RapportStage.query.count()
    total_attestations = AttestationStage.query.filter_by(is_deleted=False).count()

    recent_users = User.query.order_by(User.created_at.desc().nullslast(), User.id.desc()).limit(10).all()
    recent_rapports = RapportStage.query.order_by(RapportStage.date_depot.desc().nullslast(), RapportStage.id.desc()).limit(10).all()
    recent_attestations = AttestationStage.query.filter_by(is_deleted=False).order_by(AttestationStage.date.desc().nullslast(), AttestationStage.id.desc()).limit(10).all()

    window_days = 14
    start_day = date.today() - timedelta(days=window_days - 1)

    users_by_day_rows = (
        db.session.query(db.func.date(User.created_at), db.func.count(User.id))
        .filter(User.created_at.isnot(None))
        .filter(db.func.date(User.created_at) >= start_day)
        .group_by(db.func.date(User.created_at))
        .all()
    )
    users_by_day_map = {str(day): int(count) for day, count in users_by_day_rows}

    rapports_by_day_rows = (
        db.session.query(db.func.date(RapportStage.date_depot), db.func.count(RapportStage.id))
        .filter(RapportStage.date_depot.isnot(None))
        .filter(db.func.date(RapportStage.date_depot) >= start_day)
        .group_by(db.func.date(RapportStage.date_depot))
        .all()
    )
    rapports_by_day_map = {str(day): int(count) for day, count in rapports_by_day_rows}

    users_by_day = []
    rapports_by_day = []
    for i in range(window_days):
        day = start_day + timedelta(days=i)
        day_key = day.isoformat()
        users_by_day.append({'date': day_key, 'count': users_by_day_map.get(day_key, 0)})
        rapports_by_day.append({'date': day_key, 'count': rapports_by_day_map.get(day_key, 0)})

    users_by_role_rows = db.session.query(User.role, db.func.count(User.id)).group_by(User.role).all()
    users_by_role = {str(role or 'inconnu'): int(count) for role, count in users_by_role_rows}

    attestations_by_status_rows = (
        db.session.query(AttestationStage.statut, db.func.count(AttestationStage.id))
        .filter(AttestationStage.is_deleted.is_(False))
        .group_by(AttestationStage.statut)
        .all()
    )
    attestations_by_status = {
        'en attente': 0,
        'traitée': 0,
        'émise': 0,
        'refusée': 0,
    }
    for statut, count in attestations_by_status_rows:
        key = str(statut or '').strip().lower()
        if not key:
            key = 'inconnu'
        if key == 'émise':
            attestations_by_status['traitée'] = attestations_by_status.get('traitée', 0) + int(count)
        else:
            attestations_by_status[key] = attestations_by_status.get(key, 0) + int(count)
    
    return jsonify({
        'counts': {
            'users': total_users,
            'admins': total_admins,
            'rh': total_rh,
            'encadrants': total_encadrants,
            'stagiaires': total_stagiaires,
            'projets': total_projets,
            'affectations': total_affectations,
            'rapports': total_rapports,
            'attestations': total_attestations,
        },
        'recent': {
            'users': [{
                'id': u.id,
                'username': u.username,
                'email': u.email,
                'role': u.role,
                'created_at': u.created_at.isoformat() if u.created_at else None,
            } for u in recent_users],
            'rapports': [{
                'id': r.id,
                'stagiaire_id': r.stagiaire_id,
                'version': r.version,
                'titre': r.titre,
                'pdf_path': r.pdf_path if _pdf_exists(r.pdf_path) else None,
                'date_depot': r.date_depot.isoformat() if r.date_depot else None,
            } for r in recent_rapports],
            'attestations': [{
                'id': a.id,
                'stagiaire_id': a.stagiaire_id,
                'statut': a.statut,
                'date': a.date.isoformat() if a.date else None,
            } for a in recent_attestations],
        },
        'charts': {
            'users_by_day': users_by_day,
            'rapports_by_day': rapports_by_day,
            'users_by_role': users_by_role,
            'attestations_by_status': attestations_by_status,
        },
    })

@app.route('/api/admin/users', methods=['GET', 'POST'])
@require_roles('admin')
def admin_list_users():
    if request.method == 'POST':
        data = request.get_json(silent=True) or {}
        username = (data.get('username') or '').strip()
        prenom = (data.get('prenom') or '').strip()
        nom = (data.get('nom') or '').strip()
        email = (data.get('email') or '').strip().lower()
        password = data.get('password') or '000000'
        role = (data.get('role') or '').strip()
        departement = (data.get('departement') or '').strip()
        fonction = (data.get('fonction') or '').strip()
        type_stage = (data.get('type_stage') or '').strip()
        cin = (data.get('cin') or '').strip()
        phone = (data.get('phone') or '').strip()
        adresse = (data.get('adresse') or '').strip()
        password_was_generated = False

        missing = []
        if not username:
            missing.append('username')
        if not prenom:
            missing.append('prenom')
        if not nom:
            missing.append('nom')
        if not email:
            missing.append('email')
        if not role:
            missing.append('role')
        if missing:
            return jsonify({'error': f"Champs requis manquants: {', '.join(missing)}"}), 400
        
        if role not in {'RH', 'encadrant', 'stagiaire', 'employé', 'admin'}:
            return jsonify({'error': 'Rôle invalide'}), 400
        
        if role in {'encadrant', 'RH'} and not departement:
            return jsonify({'error': 'Le département est requis pour un encadrant ou un RH'}), 400
        
        if role == 'stagiaire' and not fonction:
            fonction = 'Stagiaire'
        
        if role != 'stagiaire' and not fonction:
            return jsonify({'error': 'La fonction est requise pour cet utilisateur.'}), 400
        
        if not password or len(password) < 6:
            password = '000000'
        
        if User.query.filter(db.func.lower(User.email) == email).first():
            return jsonify({'error': 'Email déjà utilisé'}), 400
        if User.query.filter_by(username=username).first():
            return jsonify({'error': 'Username déjà utilisé'}), 400
        
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        
        user = User(
            username=username,
            prenom=prenom,
            nom=nom,
            email=email,
            password=hashed_password,
            role=role,
            departement=departement if departement else None,
            fonction=fonction if fonction else None,
            type_stage=type_stage if type_stage else None,
            cin=cin if cin else None,
            phone=phone if phone else None,
            adresse=adresse if adresse else None
        )
        db.session.add(user)
        db.session.commit()
        
        try:
            _send_welcome_email(username, email, password, role)
        except Exception as e:
            logger.warning(f"[ADMIN_CREATE_USER] Erreur lors de l'envoi de l'email de bienvenue: {e}")
        
        resp = {'message': 'Compte créé', 'id': user.id}
        if password_was_generated:
            resp['temporary_password'] = password
        return jsonify(resp), 201

    
    # ✅ GET - Récupérer la liste des utilisateurs
    q = (request.args.get('q') or '').strip()
    role = (request.args.get('role') or '').strip()
    departement_filter = (request.args.get('departement') or '').strip()
    fonction_filter = (request.args.get('fonction') or '').strip()
    
    users_q = User.query
    
    if role:
        users_q = users_q.filter_by(role=role)
    
    if departement_filter:
        users_q = users_q.filter_by(departement=departement_filter)
    
    if fonction_filter:
        users_q = users_q.filter_by(fonction=fonction_filter)
    
    if q:
        q_lower = q.lower()
        search_terms = q_lower.split()
        for term in search_terms:
            term_like = f"%{term}%"
            users_q = users_q.filter(
                db.or_(
                    db.func.lower(User.username).like(term_like),
                    db.func.lower(User.email).like(term_like),
                    db.func.lower(User.prenom).like(term_like),
                    db.func.lower(User.nom).like(term_like),
                    db.func.lower(User.departement).like(term_like),
                    db.func.lower(User.fonction).like(term_like),
                    db.func.concat(db.func.lower(User.prenom), ' ', db.func.lower(User.nom)).like(term_like),
                    db.func.concat(db.func.lower(User.nom), ' ', db.func.lower(User.prenom)).like(term_like)
                )
            )
    
    users = users_q.order_by(User.id.asc()).limit(500).all()
    
    # ✅ Récupérer toutes les affectations pour ajouter encadrant_id aux stagiaires
    affectations = AffectationStagiaireEncadrant.query.all()
    stagiaire_encadrant_map = {a.stagiaire_id: a.encadrant_id for a in affectations}
    
    return jsonify([{
        'id': u.id,
        'username': u.username,
        'prenom': getattr(u, 'prenom', None),
        'nom': getattr(u, 'nom', None),
        'email': u.email,
        'role': u.role,
        'departement': u.departement,
        'fonction': u.fonction,
        'type_stage': getattr(u, 'type_stage', None),
        'cin': getattr(u, 'cin', None),
        'phone': getattr(u, 'phone', None),
        'adresse': getattr(u, 'adresse', None),
        'created_at': u.created_at.isoformat() if u.created_at else None,
        'encadrant_id': stagiaire_encadrant_map.get(u.id) if u.role == 'stagiaire' else None,
    } for u in users]), 200

@app.route('/api/admin/missing-rapports', methods=['GET'])
@require_roles('admin')
def admin_missing_rapports():
    limit = _clamp_limit(request.args.get('limit'), default=50, max_value=200)

    rows = (
        User.query
        .filter_by(role='stagiaire')
        .outerjoin(RapportStage, RapportStage.stagiaire_id == User.id)
        .filter(RapportStage.id.is_(None))
        .order_by(User.created_at.desc().nullslast(), User.id.desc())
        .limit(limit)
        .all()
    )

    return jsonify([{
        'id': u.id,
        'username': u.username,
        'email': u.email,
        'created_at': u.created_at.isoformat() if u.created_at else None,
    } for u in rows]), 200

@app.route('/api/admin/unassigned-stagiaires', methods=['GET'])
@require_roles('admin')
def admin_unassigned_stagiaires():
    limit = _clamp_limit(request.args.get('limit'), default=50, max_value=200)

    rows = (
        User.query
        .filter_by(role='stagiaire')
        .outerjoin(AffectationStagiaireEncadrant, AffectationStagiaireEncadrant.stagiaire_id == User.id)
        .filter(AffectationStagiaireEncadrant.id.is_(None))
        .order_by(User.created_at.desc().nullslast(), User.id.desc())
        .limit(limit)
        .all()
    )

    return jsonify([{
        'id': u.id,
        'username': u.username,
        'email': u.email,
        'created_at': u.created_at.isoformat() if u.created_at else None,
    } for u in rows]), 200

@app.route('/api/admin/broken-pdfs', methods=['GET'])
@require_roles('admin')
def admin_broken_pdfs():
    limit = _clamp_limit(request.args.get('limit'), default=50, max_value=200)
    scan = _clamp_limit(request.args.get('scan'), default=1000, max_value=5000)

    scanned_rows = (
        db.session.query(RapportStage, User.email)
        .join(User, User.id == RapportStage.stagiaire_id)
        .filter(RapportStage.pdf_path.isnot(None))
        .order_by(RapportStage.date_depot.desc().nullslast(), RapportStage.id.desc())
        .limit(scan)
        .all()
    )

    items = []
    for rapport, stagiaire_email in scanned_rows:
        if _pdf_exists(rapport.pdf_path):
            continue
        items.append({
            'id': rapport.id,
            'stagiaire_email': stagiaire_email,
            'version': rapport.version,
            'pdf_path': rapport.pdf_path,
            'date_depot': rapport.date_depot.isoformat() if rapport.date_depot else None,
        })
        if len(items) >= limit:
            break

    return jsonify({'scanned': len(scanned_rows), 'items': items}), 200

@app.route('/api/admin/pending-attestations', methods=['GET'])
@require_roles('admin')
def admin_pending_attestations():
    limit = _clamp_limit(request.args.get('limit'), default=50, max_value=200)

    rows = (
        db.session.query(AttestationStage, User.email)
        .join(User, User.id == AttestationStage.stagiaire_id)
        .filter(AttestationStage.statut == 'en attente', AttestationStage.is_deleted.is_(False))
        .order_by(AttestationStage.date.desc().nullslast(), AttestationStage.id.desc())
        .limit(limit)
        .all()
    )

    return jsonify([{
        'id': a.id,
        'stagiaire_email': email,
        'statut': a.statut,
        'date': a.date.isoformat() if a.date else None,
    } for a, email in rows]), 200

@app.route('/api/admin/stagiaires-documents', methods=['GET'])
@require_roles('admin')
def admin_stagiaires_documents():
    limit = _clamp_limit(request.args.get('limit'), default=200, max_value=1000)

    stagiaires = (
        User.query
        .filter_by(role='stagiaire')
        .order_by(User.created_at.desc().nullslast(), User.id.desc())
        .limit(limit)
        .all()
    )

    affectations = AffectationStagiaireEncadrant.query.all()
    stagiaire_to_encadrant_id = {}
    encadrant_to_stagiaire_ids = {}
    related_user_ids = set()

    for a in affectations:
        stagiaire_to_encadrant_id[a.stagiaire_id] = a.encadrant_id
        encadrant_to_stagiaire_ids.setdefault(a.encadrant_id, []).append(a.stagiaire_id)
        related_user_ids.add(a.encadrant_id)
        related_user_ids.add(a.stagiaire_id)

    related_users = User.query.filter(User.id.in_(related_user_ids)).all() if related_user_ids else []
    user_name_by_id = {u.id: u.username for u in related_users}

    result = []
    for s in stagiaires:
        rapports = (
            RapportStage.query
            .filter_by(stagiaire_id=s.id)
            .order_by(RapportStage.version.asc(), RapportStage.id.asc())
            .all()
        )
        attestations = (
            AttestationStage.query
            .filter_by(stagiaire_id=s.id, is_deleted=False)
            .order_by(AttestationStage.date.desc().nullslast(), AttestationStage.id.desc())
            .all()
        )

        rapport_items = []
        for r in rapports:
            if not _pdf_exists(r.pdf_path):
                continue
            rapport_items.append({
                'id': r.id,
                'version': r.version,
                'titre': r.titre,
                'date_depot': r.date_depot.isoformat() if r.date_depot else None,
                'pdf_url': f"/pdfs/{r.pdf_path}",
            })

        attestation_items = [{
            'id': a.id,
            'statut': a.statut,
            'date': a.date.isoformat() if a.date else None,
            'pdf_url': f"/api/attestation-stage/{a.id}/pdf",
        } for a in attestations]

        dossier_pdf_url = f"/pdfs/{s.pdf_path}" if _pdf_exists(s.pdf_path) else None
        encadrant_id = stagiaire_to_encadrant_id.get(s.id)
        encadrant_nom = user_name_by_id.get(encadrant_id) if encadrant_id else None
        stagiaires_encadrant = []
        if encadrant_id:
            for sid in encadrant_to_stagiaire_ids.get(encadrant_id, []):
                name = user_name_by_id.get(sid)
                if name:
                    stagiaires_encadrant.append(name)

        result.append({
            'id': s.id,
            'username': s.username,
            'prenom': getattr(s, 'prenom', None),
            'nom': getattr(s, 'nom', None),
            'email': s.email,
            'encadrant_nom': encadrant_nom,
            'stagiaires_encadrant': stagiaires_encadrant,
            'dossier_pdf_url': dossier_pdf_url,
            'rapports': rapport_items,
            'attestations': attestation_items,
            'departement': s.departement,
            'fonction': s.fonction,
            'type_stage': s.type_stage,
            'encadrant_id': encadrant_id
        })

    return jsonify(result), 200

@app.route('/api/admin/users/<int:user_id>/role', methods=['PUT'])
@require_roles('admin')
def admin_update_user_role(user_id):
    data = request.get_json(silent=True) or {}
    role = (data.get('role') or '').strip()

    if role not in {'encadrant', 'stagiaire', 'employé'}:
        return jsonify({'error': 'Rôle invalide'}), 400
    if current_user.id == user_id:
        return jsonify({'error': 'Impossible de modifier votre propre rôle.'}), 400

    user = db.session.get(User, user_id)
    if not user:
        return jsonify({'error': 'Utilisateur non trouvé'}), 404
    if user.role in {'admin', 'RH'}:
        return jsonify({'error': 'Modification de ce rôle interdite.'}), 403
    if user.role == 'encadrant' and role == 'stagiaire':
        return jsonify({'error': "Un encadrant ne peut pas être changé en stagiaire."}), 400

    user.role = role
    db.session.commit()
    return jsonify({'message': 'Rôle mis à jour avec succès'}), 200

@app.route('/api/admin/users/<int:user_id>/password', methods=['PUT'])
@require_roles('admin')
def admin_update_user_password(user_id):
    data = request.get_json(silent=True) or {}
    password = data.get('password') or ''

    if len(password) < 6:
        return jsonify({'error': 'Mot de passe trop court (min 6)'}), 400

    user = db.session.get(User, user_id)
    if not user:
        return jsonify({'error': 'Utilisateur non trouvé'}), 404

    user.password = bcrypt.generate_password_hash(password).decode('utf-8')
    db.session.commit()
    return jsonify({'message': 'Mot de passe mis à jour avec succès'}), 200

@app.route('/api/admin/users/<int:user_id>', methods=['DELETE'])
@require_roles('admin')
def admin_delete_user(user_id):
    if current_user.id == user_id:
        return jsonify({'error': "Suppression de votre propre compte interdite."}), 400
    
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({'error': 'Utilisateur non trouvé'}), 404
    
    if user.role == 'admin':
        return jsonify({'error': "Suppression d'un compte admin interdite."}), 403
    
    try:
        # 🔍 LOG pour déboguer
        logger.info(f"[ADMIN_DELETE_USER] Tentative de suppression de l'utilisateur {user_id} ({user.username})")
        
        # Supprimer les dépendances
        rapport_ids = [rid for (rid,) in db.session.query(RapportStage.id).filter_by(stagiaire_id=user_id).all()]

        if rapport_ids:
            RemarqueRapport.query.filter(RemarqueRapport.rapport_id.in_(rapport_ids)).delete(synchronize_session=False)

        RemarqueRapport.query.filter_by(encadrant_id=user_id).delete(synchronize_session=False)
        AffectationStagiaireProjet.query.filter_by(stagiaire_id=user_id).delete(synchronize_session=False)
        AffectationStagiaireEncadrant.query.filter_by(stagiaire_id=user_id).delete(synchronize_session=False)
        AffectationStagiaireEncadrant.query.filter_by(encadrant_id=user_id).delete(synchronize_session=False)
        AttestationStage.query.filter_by(stagiaire_id=user_id).delete(synchronize_session=False)
        RapportStage.query.filter_by(stagiaire_id=user_id).delete(synchronize_session=False)

        if user.role == 'encadrant':
            projet_ids = [pid for (pid,) in db.session.query(Projet.id).filter_by(encadrant_id=user_id).all()]
            if projet_ids:
                AffectationStagiaireProjet.query.filter(
                    AffectationStagiaireProjet.projet_id.in_(projet_ids)
                ).delete(synchronize_session=False)
            Projet.query.filter_by(encadrant_id=user_id).delete(synchronize_session=False)

        db.session.delete(user)
        db.session.commit()
        
        logger.info(f"[ADMIN_DELETE_USER] ✅ Utilisateur {user_id} supprimé avec succès")
        return jsonify({'message': 'Utilisateur supprimé avec succès'}), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[ADMIN_DELETE_USER] ❌ Échec: {e}", exc_info=True)
        return jsonify({'error': f'Erreur serveur lors de la suppression: {str(e)}'}), 500
    
    # ✅ AJOUTER ICI LA ROUTE OPTIONS
@app.route('/api/admin/users/<int:user_id>', methods=['OPTIONS'])
@require_roles('admin')
def admin_delete_user_options(user_id):
    response = make_response()
    origin = request.headers.get('Origin')
    if origin:
        response.headers['Access-Control-Allow-Origin'] = origin
    else:
        response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Credentials'] = 'true'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type,Authorization'
    response.headers['Access-Control-Allow-Methods'] = 'DELETE,OPTIONS'
    return response

# ================== USERS API ==================

@app.route('/api/users', methods=['GET', 'POST'])
@login_required
def get_users():
    if current_user.role not in {'RH', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403

    if request.method == 'POST':
        try:
            data = request.get_json(silent=True) or {}
            
            # ✅ LOG DÉTAILLÉ des données reçues
            logger.info(f"[CREATE_USER] Données reçues: {data}")
            
            username = (data.get('username') or '').strip()
            prenom = (data.get('prenom') or '').strip()
            nom = (data.get('nom') or '').strip()
            email = (data.get('email') or '').strip().lower()
            password = data.get('password') or '000000'
            role = (data.get('role') or '').strip()
            departement = (data.get('departement') or '').strip()
            fonction = (data.get('fonction') or '').strip()
            type_stage = (data.get('type_stage') or '').strip()
            cin = (data.get('cin') or '').strip()
            phone = (data.get('phone') or '').strip()
            adresse = (data.get('adresse') or '').strip()
            
            # ✅ VALIDATION DES CHAMPS OBLIGATOIRES
            missing = []
            if not username:
                missing.append('username')
            if not email:
                missing.append('email')
            if not role:
                missing.append('role')
            
            if missing:
                logger.warning(f"[CREATE_USER] Champs manquants: {missing}")
                return jsonify({'error': f"Champs requis manquants: {', '.join(missing)}"}), 400
            
            # ✅ VALIDATION DU RÔLE
            if role not in {'encadrant', 'stagiaire', 'employé', 'RH'}:
                logger.warning(f"[CREATE_USER] Rôle invalide: {role}")
                return jsonify({'error': f'Rôle "{role}" invalide'}), 400
            
            # ✅ VALIDATION SPÉCIFIQUE PAR RÔLE
            if role in {'encadrant', 'RH'} and not departement:
                logger.warning(f"[CREATE_USER] Département manquant pour {role}")
                return jsonify({'error': f'Le département est requis pour un {role}'}), 400
            
            if role == 'stagiaire':
                fonction = 'Stagiaire'
                if not type_stage:
                    logger.warning("[CREATE_USER] Type de stage manquant pour stagiaire")
                    return jsonify({'error': 'Le type de stage est requis pour un stagiaire'}), 400
                if type_stage not in ['Stage été', 'Stage technicien', 'PFE', 'Stage PFE']:
                    return jsonify({'error': 'Type de stage invalide'}), 400
            elif not fonction:
                return jsonify({'error': 'La fonction est requise pour cet utilisateur.'}), 400
            
            # ✅ VÉRIFICATION DES DOUBLONS
            if User.query.filter(db.func.lower(User.email) == email).first():
                logger.warning(f"[CREATE_USER] Email déjà utilisé: {email}")
                return jsonify({'error': 'Email déjà utilisé'}), 400
            
            if User.query.filter_by(username=username).first():
                logger.warning(f"[CREATE_USER] Username déjà utilisé: {username}")
                return jsonify({'error': 'Username déjà utilisé'}), 400

            # ✅ CRÉATION DE L'UTILISATEUR
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
            
            user = User(
                username=username,
                prenom=prenom or None,
                nom=nom or None,
                email=email,
                password=hashed_password,
                role=role,
                departement=departement or None,
                fonction=fonction,
                type_stage=type_stage if role == 'stagiaire' else None,
                cin=cin if cin else None,
                phone=phone if phone else None,
                adresse=adresse if adresse else None,
                is_verified=True
            )

            
            db.session.add(user)
            db.session.commit()
            
            logger.info(f"[CREATE_USER] ✅ Utilisateur créé: {username} (rôle: {role})")
            
            # ✅ ENVOI DE L'EMAIL DE BIENVENUE
            try:
                _send_welcome_email(username, email, password, role)
            except Exception as e:
                logger.warning(f"[CREATE_USER] Échec envoi email: {e}")
            
            return jsonify({
                'message': 'Compte créé avec succès',
                'id': user.id
            }), 201
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"[CREATE_USER] ❌ Erreur: {e}", exc_info=True)
            return jsonify({'error': f'Erreur serveur: {str(e)}'}), 500
    
    # GET - Récupérer les utilisateurs
    students = User.query.filter_by(role='stagiaire').all()
    encadrants = User.query.filter_by(role='encadrant').all()
    
    encadrants_data = []
    for u in encadrants:
        stagiaires_count = AffectationStagiaireEncadrant.query.filter_by(encadrant_id=u.id).count()
        projets_count = Projet.query.filter_by(encadrant_id=u.id).count()
        encadrants_data.append({
            'id': u.id,
            'username': u.username,
            'prenom': u.prenom,
            'nom': u.nom,
            'email': u.email,
            'role': u.role,
            'departement': u.departement,
            'fonction': u.fonction,
            'stagiaires_count': stagiaires_count,
            'projets_count': projets_count
        })
    
    students_data = []
    for u in students:
        affectation = AffectationStagiaireEncadrant.query.filter_by(stagiaire_id=u.id).first()
        encadrant_nom = None
        encadrant_id = None
        if affectation:
            encadrant = db.session.get(User, affectation.encadrant_id)
            encadrant_nom = encadrant.username if encadrant else None
            encadrant_id = affectation.encadrant_id
        students_data.append({
            'id': u.id,
            'username': u.username,
            'prenom': u.prenom,
            'nom': u.nom,
            'email': u.email,
            'role': u.role,
            'departement': u.departement,
            'type_stage': u.type_stage,
            'fonction': u.fonction,
            'pdf_path': _safe_latest_rapport_pdf_path_for(u.id),
            'dossier_pdf_path': u.pdf_path,
            'encadrant_nom': encadrant_nom,
            'encadrant_id': encadrant_id
        })
    
    return jsonify({
        'students': students_data,
        'encadrants': encadrants_data
    })

@app.route('/api/users/<int:user_id>', methods=['PUT', 'DELETE'])
@login_required
def update_user(user_id):
    logger.info(f"[UPDATE_USER] === DÉBUT ===")
    logger.info(f"[UPDATE_USER] user_id demandé: {user_id}")
    logger.info(f"[UPDATE_USER] current_user.id: {current_user.id}")
    logger.info(f"[UPDATE_USER] current_user.role: {current_user.role}")
    logger.info(f"[UPDATE_USER] current_user.username: {current_user.username}")
    
    if current_user.role not in {'RH', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403
    
    user = db.session.get(User, user_id)
    if not user or user.role not in ['stagiaire', 'encadrant', 'employé', 'RH']:
        return jsonify({'error': 'Utilisateur non trouvé ou non autorisé'}), 404

    is_admin_editing_rh = (user.role == 'RH' and current_user.role == 'admin')
    if user.role == 'RH' and not is_admin_editing_rh:
        return jsonify({'error': "Seul l'admin peut modifier un compte RH"}), 403

    # ✅ SUPPRESSION
    if request.method == 'DELETE':
        # ✅ Vérifier que l'utilisateur n'est pas admin
        if user.role == 'admin':
            return jsonify({'error': "Suppression d'un compte admin interdite."}), 403
        
        # ✅ Vérifier que l'utilisateur ne se supprime pas lui-même
        if current_user.id == user_id:
            return jsonify({'error': "Impossible de supprimer votre propre compte."}), 400
        
        try:
            logger.info(f"[DELETE_USER_RH] Tentative de suppression de l'utilisateur {user_id} ({user.username})")
            
            rapport_ids = [rid for (rid,) in db.session.query(RapportStage.id).filter_by(stagiaire_id=user_id).all()]

            if rapport_ids:
                RemarqueRapport.query.filter(RemarqueRapport.rapport_id.in_(rapport_ids)).delete(synchronize_session=False)

            RemarqueRapport.query.filter_by(encadrant_id=user_id).delete(synchronize_session=False)
            AffectationStagiaireProjet.query.filter_by(stagiaire_id=user_id).delete(synchronize_session=False)
            AffectationStagiaireEncadrant.query.filter_by(stagiaire_id=user_id).delete(synchronize_session=False)
            AffectationStagiaireEncadrant.query.filter_by(encadrant_id=user_id).delete(synchronize_session=False)
            AttestationStage.query.filter_by(stagiaire_id=user_id).delete(synchronize_session=False)
            RapportStage.query.filter_by(stagiaire_id=user_id).delete(synchronize_session=False)

            if user.role == 'encadrant':
                projet_ids = [pid for (pid,) in db.session.query(Projet.id).filter_by(encadrant_id=user_id).all()]
                if projet_ids:
                    AffectationStagiaireProjet.query.filter(
                        AffectationStagiaireProjet.projet_id.in_(projet_ids)
                    ).delete(synchronize_session=False)
                Projet.query.filter_by(encadrant_id=user_id).delete(synchronize_session=False)

            db.session.delete(user)
            db.session.commit()

            
            logger.info(f"[DELETE_USER_RH] ✅ Utilisateur {user_id} supprimé avec succès")
            return jsonify({'message': 'Utilisateur supprimé avec succès'}), 200
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"[DELETE_USER_RH] ❌ Échec: {e}", exc_info=True)
            return jsonify({'error': f'Erreur serveur lors de la suppression: {str(e)}'}), 500
    
    # ✅ MISE À JOUR (PUT)
    data = request.get_json(silent=True) or {}
    username = (data.get('username') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    departement = data.get('departement')
    fonction = data.get('fonction')
    prenom = data.get('prenom')
    nom = data.get('nom')
    type_stage = data.get('type_stage')
    
    # ✅ Dictionnaire pour suivre les changements
    changes = {}
    
    # ✅ Fonction pour enregistrer un changement
    def track_change(field, old_value, new_value):
        if old_value != new_value:
            changes[field] = (old_value, new_value)
    
    logger.info(
        '[UPDATE_USER] user_id=%s target_role=%s payload_keys=%s raw_prenom=%r raw_nom=%r raw_type_stage=%r',
        user_id,
        user.role,
        sorted(list(data.keys())),
        prenom,
        nom,
        type_stage,
    )

    if current_user.role == 'RH':
        if password:
            return jsonify({'error': 'Le RH ne peut pas modifier le mot de passe'}), 403
        if username and username != user.username:
            return jsonify({'error': 'Le RH ne peut pas modifier le nom d\'utilisateur'}), 403
        if email and email.lower() != (user.email or '').lower():
            return jsonify({'error': 'Le RH ne peut pas modifier l\'adresse email'}), 403
        if prenom is not None and prenom != user.prenom:
            return jsonify({'error': 'Le RH ne peut pas modifier le prénom'}), 403
        if nom is not None and nom != user.nom:
            return jsonify({'error': 'Le RH ne peut pas modifier le nom'}), 403

    if password and len(password) < 6:
        return jsonify({'error': 'Mot de passe trop court (min 6)'}), 400


    if email:
        existing = User.query.filter(db.func.lower(User.email) == email, User.id != user.id).first()
        if existing:
            return jsonify({'error': 'Email déjà utilisé'}), 400
    
    # ✅ Mise à jour des champs avec suivi des changements
    if username:
        track_change('username', user.username, username)
        user.username = username
    
    if email:
        track_change('email', user.email, email)
        user.email = email
    
    if password:
        user.password = bcrypt.generate_password_hash(password).decode('utf-8')
        changes['password'] = ('[MASQUÉ]', '[MODIFIÉ]')
        logger.info('[UPDATE_USER] mot de passe mis à jour')
    
    if prenom is not None:
        new_prenom = str(prenom).strip() or None
        track_change('prenom', user.prenom, new_prenom)
        user.prenom = new_prenom
        logger.info('[UPDATE_USER] prenom mis à jour: %s', user.prenom)
    
    if nom is not None:
        new_nom = str(nom).strip() or None
        track_change('nom', user.nom, new_nom)
        user.nom = new_nom
        logger.info('[UPDATE_USER] nom mis à jour: %s', user.nom)
    
    if departement is not None:
        dep_clean = str(departement).strip()
        track_change('departement', user.departement, dep_clean or None)
        user.departement = dep_clean or None
        logger.info('[UPDATE_USER] departement mis à jour: %s', user.departement)
    
    if fonction is not None and user.role in {'encadrant', 'RH', 'stagiaire', 'employé'}:
        if user.role == 'stagiaire':
            new_fonction = 'Stagiaire'
        else:
            new_fonction = str(fonction).strip() or None
        track_change('fonction', user.fonction, new_fonction)
        user.fonction = new_fonction
        logger.info('[UPDATE_USER] fonction mis à jour: %s', user.fonction)
    
    cin = data.get('cin')
    phone = data.get('phone')
    adresse = data.get('adresse')

    if cin is not None:
        new_cin = str(cin).strip() or None
        track_change('cin', user.cin, new_cin)
        user.cin = new_cin

    if phone is not None:
        new_phone = str(phone).strip() or None
        track_change('phone', user.phone, new_phone)
        user.phone = new_phone

    if adresse is not None:
        new_adresse = str(adresse).strip() or None
        track_change('adresse', getattr(user, 'adresse', None), new_adresse)
        user.adresse = new_adresse

    if type_stage is not None and user.role == 'stagiaire':
        new_type_stage = str(type_stage).strip() or None
        track_change('type_stage', user.type_stage, new_type_stage)
        user.type_stage = new_type_stage
        logger.info('[UPDATE_USER] type_stage mis à jour: %s', user.type_stage)

    
    # ✅ Si des changements ont été effectués, envoyer un email de notification
    if changes:
        # Ne pas envoyer l'email si l'utilisateur modifie son propre profil
        if current_user.id != user_id:
            try:
                _send_profile_update_email(
                    user=user,
                    changes=changes,
                    modifier_username=current_user.username,
                    modifier_role=current_user.role
                )
                logger.info(f"[UPDATE_USER] ✅ Email de notification envoyé à {user.email}")
            except Exception as e:
                logger.warning(f"[UPDATE_USER] ⚠️ Échec envoi email notification: {e}")
        else:
            logger.info(f"[UPDATE_USER] ℹ️ L'utilisateur modifie son propre profil, pas d'email envoyé")
    
    db.session.commit()
    db.session.refresh(user)
    
    logger.info(
        '[UPDATE_USER] ✅ user_id=%s role=%s prenom=%s nom=%s type_stage=%s departement=%s',
        user_id,
        user.role,
        user.prenom,
        user.nom,
        user.type_stage,
        user.departement,
    )
    return jsonify({'message': 'Utilisateur modifié avec succès'}), 200
# ================== PDF ROUTES ==================

@app.route('/pdfs/<path:filename>')
@login_required
def serve_pdf(filename):
    pdf_dir = resolve_pdfs_dir()
    file_path = os.path.join(pdf_dir, filename)
    if '/' in filename or '\\' in filename:
        return jsonify({'error': 'Accès interdit'}), 403
    if not os.path.isfile(file_path):
        return jsonify({'error': 'Fichier non trouvé'}), 404
    
    try:
        owner_stagiaire_id = None
        rapport = RapportStage.query.filter_by(pdf_path=filename).first()
        if rapport:
            owner_stagiaire_id = rapport.stagiaire_id
        else:
            owner_user = User.query.filter_by(pdf_path=filename).first()
            if owner_user:
                owner_stagiaire_id = owner_user.id
        
        if owner_stagiaire_id is None:
            return jsonify({'error': 'Accès interdit'}), 403
        
        if current_user.role == 'stagiaire' and current_user.id != owner_stagiaire_id:
            return jsonify({'error': 'Accès interdit'}), 403
        if current_user.role == 'encadrant' and not _is_encadrant_of(current_user.id, owner_stagiaire_id):
            return jsonify({'error': 'Accès interdit'}), 403
    except Exception as e:
        return jsonify({'error': 'Accès interdit'}), 403
    
    return send_file(file_path, mimetype='application/pdf')

@app.route('/api/upload-pdf', methods=['POST'])
@login_required
def upload_pdf():
    if current_user.role != 'stagiaire':
        return jsonify({'error': 'Accès refusé'}), 403
    if 'pdf' not in request.files:
        return jsonify({'error': 'Aucun fichier reçu'}), 400
    
    if current_user.pdf_path and _pdf_exists(current_user.pdf_path):
        return jsonify({'error': 'Vous avez déjà téléchargé votre dossier. Une seule soumission est autorisée.'}), 400
    
    file = request.files['pdf']
    if not file or not file.filename.lower().endswith('.pdf'):
        return jsonify({'error': 'Le fichier doit être un PDF'}), 400
    
    pdf_dir = resolve_pdfs_dir()
    os.makedirs(pdf_dir, exist_ok=True)
    filename = f"{current_user.id}_{int(time.time())}.pdf"
    filepath = os.path.join(pdf_dir, filename)
    file.save(filepath)
    current_user.pdf_path = filename
    db.session.commit()
    
    _notify_rh_dossier_numérique(current_user.id)
    
    return jsonify({'message': 'Upload réussi', 'pdf_path': filename})

@app.route('/api/user/<int:user_id>/dossier-status', methods=['GET'])
@login_required
def get_dossier_status(user_id):
    if current_user.role not in {'stagiaire', 'RH', 'encadrant', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403
    
    if current_user.role == 'stagiaire' and current_user.id != user_id:
        return jsonify({'error': 'Accès refusé'}), 403
    
    user = db.session.get(User, user_id)
    if not user or user.role != 'stagiaire':
        return jsonify({'error': 'Stagiaire non trouvé'}), 404
    
    has_dossier = user.pdf_path is not None and _pdf_exists(user.pdf_path)
    
    return jsonify({
        'has_dossier': has_dossier,
        'dossier_path': user.pdf_path if has_dossier else None
    })

# ================== RAPPORT STAGE ROUTES ==================

@app.route('/api/rapport-stage', methods=['POST'])
@login_required
def creer_ou_mettre_rapport():
    if current_user.role != 'stagiaire':
        return jsonify({'error': 'Accès refusé'}), 403
    if 'pdf' not in request.files:
        return jsonify({'error': 'Aucun fichier reçu'}), 400
    
    file = request.files['pdf']
    if not file or not file.filename.lower().endswith('.pdf'):
        return jsonify({'error': 'Le fichier doit être un PDF'}), 400
    
    try:
        pdf_dir = resolve_pdfs_dir()
        os.makedirs(pdf_dir, exist_ok=True)
        titre = (request.form.get('titre') or '').strip() or None
        version_raw = request.form.get('version')
        version = _parse_rapport_version(titre, version_raw)
        ok, err = _validate_rapport_version(version)
        if not ok:
            return jsonify({'error': err}), 400
        
        existing_versions = {
            v[0] for v in (
                RapportStage.query
                .filter_by(stagiaire_id=current_user.id)
                .with_entities(RapportStage.version)
                .distinct()
                .all()
            )
        }
        
        rapport = RapportStage.query.filter_by(stagiaire_id=current_user.id, version=version).first()
        if rapport is not None:
            return jsonify({'error': f"La version {version} a déjà été soumise."}), 409
        
        if version not in existing_versions and len(existing_versions) >= 4:
            return jsonify({'error': 'Limite atteinte: 4 versions maximum.'}), 400
        
        filename = f"rapport_{current_user.id}_v{version}_{int(time.time())}.pdf"
        filepath = os.path.join(pdf_dir, filename)
        file.save(filepath)
        
        rapport = RapportStage(stagiaire_id=current_user.id, version=version)
        db.session.add(rapport)
        rapport.pdf_path = filename
        rapport.titre = titre or f"Version {version}"
        rapport.date_depot = db.func.current_timestamp()
        db.session.commit()
        
        try:
            affectation = AffectationStagiaireEncadrant.query.filter_by(stagiaire_id=current_user.id).first()
            if affectation:
                encadrant = db.session.get(User, affectation.encadrant_id)
                if encadrant and encadrant.email:
                    msg_enc = Message(
                        subject=f"📄 Nouveau rapport déposé — {current_user.username} (Version {version}) — ESPRIT",
                        recipients=[encadrant.email],
                        body=(
                            f"Bonjour {encadrant.username},\n\n"
                            f"Le stagiaire {current_user.username} vient de déposer son rapport de stage.\n\n"
                            f"  Version    : {version}\n"
                            f"  Titre      : {rapport.titre}\n\n"
                            "Connectez-vous à la plateforme pour consulter le document.\n\n"
                            "Cordialement,\nESPRIT — Gestion des stages"
                        ),
                    )
                    mail.send(msg_enc)
        except Exception as mail_err:
            logger.warning(f"[RAPPORT_NOTIF] Échec envoi email: {mail_err}")
        
        return jsonify({
            'message': 'Rapport créé',
            'rapport_id': rapport.id,
            'pdf_path': filename,
            'version': rapport.version,
            'titre': rapport.titre,
        }), 201
    except Exception as e:
        logger.error(f"[RAPPORT] Exception: {e}", exc_info=True)
        return jsonify({'error': 'Erreur serveur'}), 500

@app.route('/api/rapport-stage/<int:stagiaire_id>', methods=['GET'])
@login_required
def get_rapport(stagiaire_id):
    if current_user.role == 'stagiaire' and current_user.id != stagiaire_id:
        return jsonify({'error': 'Accès refusé'}), 403
    if current_user.role == 'encadrant' and not _is_encadrant_of(current_user.id, stagiaire_id):
        return jsonify({'error': 'Accès refusé'}), 403
    
    try:
        version_q = request.args.get('version')
        version = int(version_q) if version_q is not None and str(version_q).strip() != '' else None
    except Exception:
        return jsonify({'error': 'Paramètre version invalide'}), 400
    
    if version is not None:
        rapport = RapportStage.query.filter_by(stagiaire_id=stagiaire_id, version=version).first()
    else:
        rapport = _get_latest_rapport_for(stagiaire_id)
    
    if not rapport:
        return jsonify({'error': 'Aucun rapport trouvé'}), 404

    pair_encadrant_id = _get_assigned_encadrant_id(stagiaire_id)
    remarques_query = (
        RemarqueRapport.query
        .join(RapportStage, RemarqueRapport.rapport_id == RapportStage.id)
        .filter(RapportStage.stagiaire_id == stagiaire_id)
    )
    if pair_encadrant_id is not None:
        remarques_query = remarques_query.filter(RemarqueRapport.encadrant_id == pair_encadrant_id)
    remarques_rows = remarques_query.order_by(RemarqueRapport.date_remarque.asc(), RemarqueRapport.id.asc()).all()

    stagiaire_user = db.session.get(User, stagiaire_id)
    encadrant_user = db.session.get(User, pair_encadrant_id) if pair_encadrant_id else None
    remarques_by_rapport_id = {}
    for rm in remarques_rows:
        contenu_clean, auteur_role = _decode_remarque_contenu(rm.contenu)
        auteur_username = encadrant_user.username if auteur_role == 'encadrant' and encadrant_user else (
            stagiaire_user.username if auteur_role == 'stagiaire' and stagiaire_user else auteur_role.capitalize()
        )
        remarques_by_rapport_id.setdefault(rm.rapport_id, []).append({
            'id': rm.id,
            'contenu': contenu_clean,
            'auteur_role': auteur_role,
            'auteur_username': auteur_username,
            'date_remarque': rm.date_remarque.isoformat() if rm.date_remarque else None,
        })
    
    all_reports = RapportStage.query.filter_by(stagiaire_id=stagiaire_id).order_by(RapportStage.version.asc()).all()
    versions = [{
        'id': r.id,
        'version': r.version,
        'titre': r.titre,
        'pdf_path': r.pdf_path if _pdf_exists(r.pdf_path) else None,
        'date_depot': r.date_depot.isoformat() if r.date_depot else None,
        'remarques': remarques_by_rapport_id.get(r.id, []),
    } for r in all_reports]
    
    return jsonify({
        'id': rapport.id,
        'stagiaire_id': rapport.stagiaire_id,
        'version': rapport.version,
        'titre': rapport.titre,
        'contenu': rapport.contenu,
        'pdf_path': rapport.pdf_path if _pdf_exists(rapport.pdf_path) else None,
        'date_depot': rapport.date_depot.isoformat() if rapport.date_depot else None,
        'versions': versions,
    }), 200

@app.route('/api/rapport-stage/<int:stagiaire_id>/remarque', methods=['POST'])
@login_required
def add_remarque(stagiaire_id):
    if current_user.role not in {'encadrant', 'stagiaire'}:
        return jsonify({'error': 'Accès refusé'}), 403

    pair_encadrant_id = _get_assigned_encadrant_id(stagiaire_id)
    if pair_encadrant_id is None:
        return jsonify({'error': "Aucun encadrant affecté à ce stagiaire."}), 400

    if current_user.role == 'encadrant' and current_user.id != pair_encadrant_id:
        return jsonify({'error': 'Accès refusé'}), 403
    if current_user.role == 'stagiaire' and current_user.id != stagiaire_id:
        return jsonify({'error': 'Accès refusé'}), 403
    
    data = request.get_json() or {}
    contenu = (data.get('contenu') or '').strip()
    if not contenu:
        return jsonify({'error': 'Contenu requis'}), 400
    
    version = data.get('version', None)
    try:
        version = int(version) if version is not None and str(version).strip() != '' else None
    except Exception:
        return jsonify({'error': 'Version invalide'}), 400
    
    if version is not None:
        rapport = RapportStage.query.filter_by(stagiaire_id=stagiaire_id, version=version).first()
    else:
        rapport = _get_latest_rapport_for(stagiaire_id)
    
    if not rapport:
        return jsonify({'error': 'Aucun rapport trouvé'}), 404
    
    remarque = RemarqueRapport(
        rapport_id=rapport.id,
        encadrant_id=pair_encadrant_id,
        contenu=_encode_remarque_contenu(contenu, current_user.role),
    )
    db.session.add(remarque)
    db.session.commit()
    
    _send_remarque_email(stagiaire_id, pair_encadrant_id, contenu, current_user.role, version or 0)
    
    return jsonify({
        'message': 'Message ajouté',
        'remarque_id': remarque.id,
        'auteur_role': current_user.role,
    }), 201

@app.route('/api/rapport-stage/<int:stagiaire_id>/remarques', methods=['GET'])
@login_required
def get_remarques_historique(stagiaire_id):
    if current_user.role not in {'encadrant', 'stagiaire'}:
        return jsonify({'error': 'Accès refusé'}), 403

    pair_encadrant_id = _get_assigned_encadrant_id(stagiaire_id)
    if pair_encadrant_id is None:
        return jsonify({'error': "Aucun encadrant affecté à ce stagiaire."}), 400

    if current_user.role == 'encadrant' and current_user.id != pair_encadrant_id:
        return jsonify({'error': 'Accès refusé'}), 403
    if current_user.role == 'stagiaire' and current_user.id != stagiaire_id:
        return jsonify({'error': 'Accès refusé'}), 403

    try:
        version_q = request.args.get('version')
        version = int(version_q) if version_q is not None and str(version_q).strip() != '' else None
    except Exception:
        return jsonify({'error': 'Paramètre version invalide'}), 400

    limit = _clamp_limit(request.args.get('limit'), default=50, max_value=200)

    q = (
        RemarqueRapport.query
        .join(RapportStage, RemarqueRapport.rapport_id == RapportStage.id)
        .filter(
            RemarqueRapport.encadrant_id == pair_encadrant_id,
            RapportStage.stagiaire_id == stagiaire_id,
        )
    )
    if version is not None:
        q = q.filter(RapportStage.version == version)

    remarques = q.order_by(RemarqueRapport.date_remarque.desc(), RemarqueRapport.id.desc()).limit(limit).all()

    stagiaire_user = db.session.get(User, stagiaire_id)
    encadrant_user = db.session.get(User, pair_encadrant_id)

    payload = []
    for r in remarques:
        contenu_clean, auteur_role = _decode_remarque_contenu(r.contenu)
        payload.append({
            'id': r.id,
            'rapport_id': r.rapport_id,
            'stagiaire_id': r.rapport.stagiaire_id if r.rapport else None,
            'version': r.rapport.version if r.rapport else None,
            'titre_rapport': r.rapport.titre if r.rapport else None,
            'contenu': contenu_clean,
            'auteur_role': auteur_role,
            'auteur_username': (
                stagiaire_user.username if auteur_role == 'stagiaire' and stagiaire_user
                else (encadrant_user.username if encadrant_user else 'Encadrant')
            ),
            'date_remarque': r.date_remarque.isoformat() if r.date_remarque else None,
        })

    return jsonify(payload), 200

# ================== ATTESTATION STAGE ROUTES ==================

@app.route('/api/attestation-stage', methods=['POST'])
@login_required
def creer_attestation_stage():
    if current_user.role != 'stagiaire':
        return jsonify({'error': 'Accès refusé'}), 403
    
    count = AttestationStage.query.filter_by(stagiaire_id=current_user.id).filter(
        AttestationStage.statut.in_(['en attente', 'traitée', 'émise']),
        AttestationStage.is_deleted.is_(False)
    ).count()
    
    if count >= 3:
        return jsonify({'error': 'Vous avez atteint le maximum de 3 demandes d\'attestation'}), 400
    
    data = request.get_json() or {}
    organisation = (data.get('organisation') or '').strip()
    type_stage = (data.get('type_stage') or '').strip()
    sujet = (data.get('sujet') or '').strip()
    date_debut_str = data.get('date_debut')
    date_fin_str = data.get('date_fin')
    cin = (data.get('cin') or '').strip()
    
    if not all([organisation, type_stage, sujet, date_debut_str, date_fin_str, cin]):
        missing = []
        if not organisation: missing.append('organisation')
        if not type_stage: missing.append('type_stage')
        if not sujet: missing.append('sujet')
        if not date_debut_str: missing.append('date_debut')
        if not date_fin_str: missing.append('date_fin')
        if not cin: missing.append('cin')
        return jsonify({'error': f'Champs requis manquants: {", ".join(missing)}'}), 400
    
    if len(organisation) > 255:
        return jsonify({'error': "Le nom de l'organisation ne peut pas dépasser 255 caractères"}), 400
    
    if len(sujet) < 3:
        return jsonify({'error': 'Le sujet doit contenir au moins 3 caractères'}), 400
    if len(sujet) > 255:
        return jsonify({'error': 'Le sujet ne peut pas dépasser 255 caractères'}), 400
    
    if not re.match(r'^[0-9]{8}$', cin):
        return jsonify({'error': 'Le CIN doit être composé de 8 chiffres exactement'}), 400

    type_stage_norm = type_stage.lower().replace('é', 'e').replace('è', 'e').replace('ê', 'e').replace("'", "").replace(" ", "")
    if type_stage_norm not in {'stageete', 'pfe', 'stagetechnicien'}:
        return jsonify({'error': 'Type de stage invalide (Stage été, Stage technicien ou PFE).'}), 400
    
    try:
        date_debut = datetime.strptime(date_debut_str, '%Y-%m-%d').date()
        date_fin = datetime.strptime(date_fin_str, '%Y-%m-%d').date()
    except Exception:
        return jsonify({'error': 'Format de date invalide'}), 400
    
    if date_fin < date_debut:
        return jsonify({'error': 'date_fin < date_debut'}), 400
    
    diff_days = (date_fin - date_debut).days
    
    if 'stageete' in type_stage_norm:
        if diff_days < 58 or diff_days > 62:
            return jsonify({'error': 'Un stage d\'été doit durer exactement 2 mois (environ 60 jours)'}), 400
    elif 'stagetechnicien' in type_stage_norm:
        if diff_days < 28 or diff_days > 32:
            return jsonify({'error': 'Un stage technicien doit durer exactement 1 mois (environ 30 jours)'}), 400
    elif 'pfe' in type_stage_norm:
        if diff_days < 175 or diff_days > 185:
            return jsonify({'error': 'Un stage PFE doit durer exactement 6 mois (environ 180 jours)'}), 400
    
    prenom = (data.get('prenom') or '').strip()
    nom = (data.get('nom') or '').strip()
    if prenom and nom:
        nom_complet = f"{prenom} {nom}"
    elif current_user.prenom and current_user.nom:
        nom_complet = f"{current_user.prenom} {current_user.nom}"
    else:
        nom_complet = current_user.username

    contenu = (
        f"ATTESTATION DE FIN DE STAGE\n\n"
        f"Nous soussignés, {organisation}, attestons par la présente que {nom_complet} "
        f"(CIN: {cin}) a effectué un stage au sein de notre établissement,\n"
        f"du {date_debut.strftime('%d/%m/%Y')} au {date_fin.strftime('%d/%m/%Y')}, "
        f"portant sur le sujet : {sujet} ({type_stage}).\n\n"
        "La présente attestation est délivrée pour servir et valoir ce que de droit.\n\n"
        f"Fait le {datetime.now().strftime('%d/%m/%Y')}"
    )
    
    attestation = AttestationStage(
        stagiaire_id=current_user.id,
        contenu=contenu,
        organisation=organisation,
        type_stage=type_stage,
        sujet=sujet,
        date_debut=date_debut,
        date_fin=date_fin,
        cin=cin,
        statut='en attente'
    )
    db.session.add(attestation)
    db.session.flush()

    _record_attestation_event(
        attestation_id=attestation.id,
        action='CREATION',
        details={
            'type_stage': type_stage,
            'organisation': organisation,
            'sujet': sujet,
            'date_debut': str(date_debut),
            'date_fin': str(date_fin),
            'statut_initial': 'en attente'
        },
        acteur_id=current_user.id,
        acteur_role=current_user.role
    )
    db.session.commit()
    
    _notify_rh_attestation_demande(current_user.id)
    
    return jsonify({'message': 'Attestation créée'}), 201


@app.route('/api/attestations-stage', methods=['GET'])
@login_required
def lister_attestations_stage():
    query = AttestationStage.query.filter(AttestationStage.is_deleted.is_(False))
    if current_user.role in {'RH', 'admin'}:
        attestations = query.order_by(AttestationStage.date.desc()).all()
    elif current_user.role == 'stagiaire':
        attestations = query.filter_by(stagiaire_id=current_user.id).order_by(AttestationStage.date.desc()).all()
    else:
        return jsonify({'error': 'Accès refusé'}), 403
    
    return jsonify([{
        'id': a.id,
        'stagiaire_id': a.stagiaire_id,
        'stagiaire_username': a.stagiaire.username if a.stagiaire else f"Stagiaire #{a.stagiaire_id}",
        'stagiaire_prenom': getattr(a.stagiaire, 'prenom', '') if a.stagiaire else '',
        'stagiaire_nom': getattr(a.stagiaire, 'nom', '') if a.stagiaire else '',
        'contenu': a.contenu,
        'organisation': a.organisation,
        'type_stage': getattr(a, 'type_stage', None) or 'Stage',
        'sujet': a.sujet,
        'date_debut': a.date_debut.strftime('%Y-%m-%d') if a.date_debut else None,
        'date_fin': a.date_fin.strftime('%Y-%m-%d') if a.date_fin else None,
        'cin': a.cin,
        'statut': a.statut,
        'commentaire_rh': a.commentaire_rh,
        'date': a.date.strftime('%Y-%m-%d %H:%M') if a.date else None
    } for a in attestations])



@app.route('/api/attestation-stage/<int:attestation_id>', methods=['PUT'])
@login_required
def traiter_attestation_stage(attestation_id):
    if current_user.role not in {'RH', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403
    
    attestation = db.session.get(AttestationStage, attestation_id)
    if not attestation or attestation.is_deleted:
        return jsonify({'error': 'Attestation non trouvée'}), 404
    
    data = request.get_json() or {}
    statut = data.get('statut')
    commentaire = data.get('commentaire_rh')
    
    ancien_statut = attestation.statut
    ancien_commentaire = attestation.commentaire_rh
    ancien_org = attestation.organisation
    ancien_sujet = attestation.sujet
    ancien_type = attestation.type_stage
    ancien_debut = attestation.date_debut
    ancien_fin = attestation.date_fin
    ancien_cin = attestation.cin

    champs_modifies = []

    # ✅ Modification des champs de l'attestation
    organisation = data.get('organisation')
    sujet = data.get('sujet')
    type_stage = data.get('type_stage')
    date_debut = data.get('date_debut')
    date_fin = data.get('date_fin')
    cin = data.get('cin')
    
    # Mise à jour des champs si présents
    if organisation is not None:
        org_clean = organisation.strip()
        if not org_clean:
            return jsonify({'error': "Le nom de l'organisation ne peut pas être vide"}), 400
        if len(org_clean) > 255:
            return jsonify({'error': "Le nom de l'organisation ne peut pas dépasser 255 caractères"}), 400
        if org_clean != (ancien_org or ''):
            champs_modifies.append('organisation')
        attestation.organisation = org_clean

    if sujet is not None:
        sujet_clean = sujet.strip()
        if not sujet_clean:
            return jsonify({'error': 'Le sujet ne peut pas être vide'}), 400
        if len(sujet_clean) > 255:
            return jsonify({'error': 'Le sujet ne peut pas dépasser 255 caractères'}), 400
        if sujet_clean != (ancien_sujet or ''):
            champs_modifies.append('sujet')
        attestation.sujet = sujet_clean

    if type_stage is not None:
        type_clean = type_stage.strip()
        if type_clean != (ancien_type or ''):
            champs_modifies.append('type_stage')
        attestation.type_stage = type_clean

    if date_debut is not None:
        try:
            d_deb = datetime.strptime(date_debut, '%Y-%m-%d').date()
            if d_deb != ancien_debut:
                champs_modifies.append('date_debut')
            attestation.date_debut = d_deb
        except:
            pass

    if date_fin is not None:
        try:
            d_fin = datetime.strptime(date_fin, '%Y-%m-%d').date()
            if d_fin != ancien_fin:
                champs_modifies.append('date_fin')
            attestation.date_fin = d_fin
        except:
            pass

    if cin is not None:
        cin_clean = cin.strip()
        if cin_clean != (ancien_cin or ''):
            champs_modifies.append('cin')
        attestation.cin = cin_clean
    
    # ✅ Gestion du statut et commentaire
    if statut not in ['traitée', 'émise', 'refusée', 'en attente']:
        return jsonify({'error': 'Statut invalide'}), 400
    
    if statut == 'refusée':
        if not commentaire or not commentaire.strip():
            return jsonify({'error': 'Un commentaire est obligatoire pour refuser une attestation'}), 400
        attestation.commentaire_rh = commentaire.strip()
    else:
        # Si commentaire envoyé (pour mise à jour), on le garde
        if commentaire is not None:
            attestation.commentaire_rh = commentaire.strip() or None
    
    # Mise à jour du statut
    attestation.statut = statut

    # Audit traçable dans la même transaction
    details = {}
    actions = []
    if champs_modifies:
        details['champs_modifies'] = champs_modifies
        actions.append('MODIFICATION_RH')

    if statut != ancien_statut:
        details['ancien_statut'] = ancien_statut
        details['nouveau_statut'] = statut
        actions.append('CHANGEMENT_STATUT')

    nouveau_comm = attestation.commentaire_rh
    if nouveau_comm != ancien_commentaire:
        details['commentaire_rh'] = (nouveau_comm or '')[:255]
        if 'MODIFICATION_RH' not in actions and 'CHANGEMENT_STATUT' not in actions:
            actions.append('COMMENTAIRE_RH')

    if actions or details:
        primary_action = 'CHANGEMENT_STATUT' if 'CHANGEMENT_STATUT' in actions else ('MODIFICATION_RH' if 'MODIFICATION_RH' in actions else 'COMMENTAIRE_RH')
        _record_attestation_event(
            attestation_id=attestation.id,
            action=primary_action,
            details=details,
            acteur_id=current_user.id,
            acteur_role=current_user.role
        )
    
    db.session.commit()
    
    # Envoyer l'email si le statut est 'émise' ou 'refusée'
    if statut in ['émise', 'refusée']:
        _send_attestation_traitee_email(attestation_id)
    
    return jsonify({'message': 'Attestation mise à jour avec succès'}), 200


@app.route('/api/attestation-stage/<int:attestation_id>/historique', methods=['GET'])
@login_required
def historique_attestation_stage(attestation_id):
    attestation = db.session.get(AttestationStage, attestation_id)
    if not attestation:
        return jsonify({'error': 'Attestation non trouvée'}), 404

    # Contrôle d'accès strict : RH/admin ou stagiaire propriétaire uniquement
    if current_user.role not in {'RH', 'admin'} and not (
        current_user.role == 'stagiaire' and attestation.stagiaire_id == current_user.id
    ):
        return jsonify({'error': 'Accès refusé'}), 403

    order = (request.args.get('order') or 'desc').lower()
    if order == 'asc':
        logs = AttestationAuditLog.query.filter_by(attestation_id=attestation.id).order_by(AttestationAuditLog.created_at.asc(), AttestationAuditLog.id.asc()).all()
    else:
        logs = AttestationAuditLog.query.filter_by(attestation_id=attestation.id).order_by(AttestationAuditLog.created_at.desc(), AttestationAuditLog.id.desc()).all()

    return jsonify([log.to_dict() for log in logs]), 200

@app.route('/api/attestation-stage/<int:attestation_id>', methods=['DELETE'])
@login_required
def supprimer_attestation_stage(attestation_id):
    attestation = db.session.get(AttestationStage, attestation_id)
    if not attestation or attestation.is_deleted:
        return jsonify({'error': 'Attestation non trouvée'}), 404
    
    if current_user.role in {'RH', 'admin'}:
        pass
    elif current_user.role == 'stagiaire':
        if attestation.stagiaire_id != current_user.id:
            return jsonify({'error': 'Non autorisé'}), 403
        if attestation.statut != 'en attente':
            return jsonify({'error': 'Impossible de supprimer une attestation traitée'}), 400
    else:
        return jsonify({'error': 'Non autorisé'}), 403
    
    # Soft delete (Phase 7.11) : préservation de l'enregistrement et de l'historique d'audit
    attestation.is_deleted = True
    attestation.deleted_at = datetime.utcnow()
    attestation.deleted_by_id = current_user.id

    _record_attestation_event(
        attestation_id=attestation.id,
        action='SUPPRESSION_LOGIQUE',
        details={
            'statut_avant_suppression': attestation.statut,
            'organisation': attestation.organisation,
            'sujet': attestation.sujet
        },
        acteur_id=current_user.id,
        acteur_role=current_user.role
    )
    db.session.commit()
    return jsonify({'message': 'Attestation supprimée'}), 200


@app.route('/api/attestation-stage/<int:attestation_id>/pdf', methods=['GET'])
@login_required
def pdf_attestation_stage(attestation_id):
    attestation = db.session.get(AttestationStage, attestation_id)
    if not attestation or attestation.is_deleted:
        return jsonify({'error': 'Attestation non trouvée'}), 404
    
    if current_user.role not in {'RH', 'admin'} and not (
        current_user.role == 'stagiaire' and attestation.stagiaire_id == current_user.id
    ):
        return jsonify({'error': 'Accès refusé'}), 403
    
    # Liste positive des statuts autorisés au téléchargement
    statut_actuel = (attestation.statut or '').strip().lower()
    if statut_actuel not in {'émise', 'traitée'}:
        if statut_actuel == 'refusée':
            return jsonify({'error': "Impossible de générer le PDF d'une attestation refusée"}), 403
        elif statut_actuel == 'en attente':
            return jsonify({'error': "Cette attestation est en attente de validation et ne peut pas être téléchargée"}), 403
        else:
            return jsonify({'error': "Cette attestation n'est pas dans un état permettant son téléchargement"}), 403
    
    try:
        stagiaire = attestation.stagiaire or db.session.get(User, attestation.stagiaire_id)
        pdf_data = _generate_attestation_stage_pdf(attestation, stagiaire)
        
        username_slug = stagiaire.username if stagiaire else f"stagiaire_{attestation.stagiaire_id}"
        return send_file(
            BytesIO(pdf_data),
            download_name=f"attestation_stage_{username_slug}_{attestation.id}.pdf",
            mimetype='application/pdf'
        )
    except Exception as e:
        logger.error(f"[ATTESTATION_PDF] Erreur: {e}", exc_info=True)
        return jsonify({'error': 'Erreur génération PDF'}), 500

# ================== PROJETS ROUTES ==================

@app.route('/api/projets', methods=['GET'])
@login_required
def get_projets():
    if current_user.role != 'encadrant':
        return jsonify({'error': 'Accès refusé'}), 403
    projets = Projet.query.filter_by(encadrant_id=current_user.id).all()
    return jsonify([{
        'id': p.id,
        'type': p.type,
        'titre': p.titre,
        'objet': p.objet,
        'outils': p.outils,
        'created_at': p.created_at
    } for p in projets])

@app.route('/api/projets', methods=['POST'])
@login_required
def create_projet():
    if current_user.role != 'encadrant':
        return jsonify({'error': 'Accès refusé'}), 403
    
    data = request.get_json(silent=True) or {}
    type_ = data.get('type')
    titre = data.get('titre')
    objet = data.get('objet')
    outils = data.get('outils')
    
    if not all([type_, titre, objet, outils]):
        return jsonify({'error': 'Champs obligatoires manquants'}), 400
    
    try:
        projet = Projet(type=type_, titre=titre, objet=objet, outils=outils, encadrant_id=current_user.id)
        db.session.add(projet)
        db.session.commit()
        return jsonify({'message': 'Projet créé', 'id': projet.id}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/projets/<int:projet_id>', methods=['PUT'])
@login_required
def update_projet(projet_id):
    if current_user.role != 'encadrant':
        return jsonify({'error': 'Accès refusé'}), 403
    
    projet = Projet.query.filter_by(id=projet_id, encadrant_id=current_user.id).first()
    if not projet:
        return jsonify({'error': 'Projet non trouvé'}), 404
    
    data = request.get_json(silent=True) or {}
    projet.type = data.get('type', projet.type)
    projet.titre = data.get('titre', projet.titre)
    projet.objet = data.get('objet', projet.objet)
    projet.outils = data.get('outils', projet.outils)
    db.session.commit()
    return jsonify({'message': 'Projet modifié'})

@app.route('/api/projets/<int:projet_id>', methods=['DELETE'])
@login_required
def delete_projet(projet_id):
    if current_user.role != 'encadrant':
        return jsonify({'error': 'Accès refusé'}), 403
    
    projet = Projet.query.filter_by(id=projet_id, encadrant_id=current_user.id).first()
    if not projet:
        return jsonify({'error': 'Projet non trouvé'}), 404
    
    db.session.delete(projet)
    db.session.commit()
    return jsonify({'message': 'Projet supprimé'})

# ================== AFFECTATIONS ROUTES ==================

@app.route('/api/affectations', methods=['GET'])
@login_required
def get_affectations():
    try:
        # ✅ Utiliser l'ORM - Pas de SQL du tout
        affectations = AffectationStagiaireEncadrant.query.all()
        
        result = []
        for aff in affectations:
            stagiaire = db.session.get(User, aff.stagiaire_id)
            encadrant = db.session.get(User, aff.encadrant_id)
            
            result.append({
                'id': aff.id,
                'stagiaire_id': aff.stagiaire_id,
                'stagiaire_username': stagiaire.username if stagiaire else 'Inconnu',
                'stagiaire_email': stagiaire.email if stagiaire else '',
                'stagiaire_prenom': stagiaire.prenom if stagiaire else '',
                'stagiaire_nom': stagiaire.nom if stagiaire else '',
                'encadrant_id': aff.encadrant_id,
                'encadrant_username': encadrant.username if encadrant else 'Inconnu',
                'encadrant_email': encadrant.email if encadrant else '',
                'encadrant_prenom': encadrant.prenom if encadrant else '',
                'encadrant_nom': encadrant.nom if encadrant else '',
                'created_at': aff.created_at.isoformat() if aff.created_at else None
            })
        
        return jsonify(result), 200
    except Exception as e:
        logger.error(f"❌ Erreur get_affectations: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/stagiaires/disponibles', methods=['GET'])
@login_required
def get_stagiaires_disponibles():
    """Récupère la liste des stagiaires non affectés à un encadrant"""
    if current_user.role not in {'RH', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403
    
    try:
        # Récupérer tous les stagiaires
        all_stagiaires = User.query.filter_by(role='stagiaire').all()
        
        # Récupérer les IDs des stagiaires déjà affectés
        affectes_ids = [a.stagiaire_id for a in AffectationStagiaireEncadrant.query.all()]
        
        # Filtrer les stagiaires non affectés
        disponibles = [s for s in all_stagiaires if s.id not in affectes_ids]
        
        # Construire la réponse
        result = []
        for s in disponibles:
            result.append({
                'id': s.id,
                'username': s.username,
                'prenom': getattr(s, 'prenom', None),
                'nom': getattr(s, 'nom', None),
                'email': s.email,
                'departement': getattr(s, 'departement', None),
                'type_stage': getattr(s, 'type_stage', None)
            })
        
        return jsonify(result), 200
        
    except Exception as e:
        logger.error(f"[GET_STAGIAIRES_DISPONIBLES] Erreur: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/affectations', methods=['POST'])
@login_required
def create_affectation():
    """Crée une nouvelle affectation stagiaire-encadrant"""
    if current_user.role not in {'RH', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403
    
    data = request.get_json(silent=True) or {}
    stagiaire_id = data.get('stagiaire_id')
    encadrant_id = data.get('encadrant_id')
    
    if not stagiaire_id or not encadrant_id:
        return jsonify({'error': 'Champs obligatoires manquants'}), 400
    
    # ✅ VÉRIFICATION 1 : L'encadrant a-t-il déjà 5 stagiaires ?
    current_count = AffectationStagiaireEncadrant.query.filter_by(encadrant_id=encadrant_id).count()
    if current_count >= 5:
        encadrant = db.session.get(User, encadrant_id)
        encadrant_nom = encadrant.username if encadrant else 'inconnu'
        return jsonify({
            'error': f'⚠️ L\'encadrant "{encadrant_nom}" a déjà atteint le maximum de 5 stagiaires.'
        }), 400
    
    # ✅ VÉRIFICATION 2 : Le stagiaire est-il déjà affecté à un encadrant ?
    exist = AffectationStagiaireEncadrant.query.filter_by(stagiaire_id=stagiaire_id).first()
    if exist:
        encadrant_actuel = db.session.get(User, exist.encadrant_id)
        encadrant_nom = encadrant_actuel.username if encadrant_actuel else 'inconnu'
        return jsonify({
            'error': f'⚠️ Ce stagiaire est déjà affecté à l\'encadrant "{encadrant_nom}". Désaffectez-le d\'abord.'
        }), 400
    
    try:
        aff = AffectationStagiaireEncadrant(stagiaire_id=stagiaire_id, encadrant_id=encadrant_id)
        db.session.add(aff)
        db.session.commit()
        
        # Envoyer les emails de notification
        _send_affectation_email(stagiaire_id, encadrant_id)
        
        return jsonify({
            'message': '✅ Affectation créée avec succès',
            'id': aff.id,
            'stagiaire_id': stagiaire_id,
            'encadrant_id': encadrant_id
        }), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"[CREATE_AFFECTATION] Erreur: {e}")
        return jsonify({'error': str(e)}), 500
@app.route('/api/affectations/<int:affectation_id>', methods=['DELETE'])
@login_required
def delete_affectation(affectation_id):
    """Supprime une affectation"""
    if current_user.role not in {'RH', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403
    
    aff = db.session.get(AffectationStagiaireEncadrant, affectation_id)
    if not aff:
        return jsonify({'error': 'Affectation non trouvée'}), 404

    # ✅ SÉCURISATION PHASE 6.3.1 (Option B) : Blocage préventif non destructif si affectation projet active
    aff_projet = (
        AffectationStagiaireProjet.query
        .join(Projet, AffectationStagiaireProjet.projet_id == Projet.id)
        .filter(
            AffectationStagiaireProjet.stagiaire_id == aff.stagiaire_id,
            Projet.encadrant_id == aff.encadrant_id
        )
        .first()
    )
    if aff_projet:
        projet_titre = aff_projet.projet.titre if aff_projet.projet else 'inconnu'
        logger.warning(
            f"[DELETE_AFFECTATION] ⚠️ Refus désaffectation (409): stagiaire {aff.stagiaire_id} affecté au projet '{projet_titre}' de l'encadrant {aff.encadrant_id}"
        )
        return jsonify({
            'error': f"Impossible de désaffecter ce stagiaire : il est actuellement affecté au projet '{projet_titre}'. Veuillez d'abord retirer son affectation au projet."
        }), 409
    
    try:
        db.session.delete(aff)
        db.session.commit()
        return jsonify({'message': 'Affectation supprimée avec succès'}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"[DELETE_AFFECTATION] Erreur: {e}")
        return jsonify({'error': str(e)}), 500


# ================== ENCADRANT STAGIAIRES ROUTES ==================

@app.route('/api/encadrant/<int:encadrant_id>/stagiaires', methods=['GET'])
@login_required
def get_encadrant_stagiaires(encadrant_id):
    """Récupère la liste des stagiaires affectés à un encadrant"""
    if current_user.role not in {'RH', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403
    
    encadrant = db.session.get(User, encadrant_id)
    if not encadrant or encadrant.role != 'encadrant':
        return jsonify({'error': 'Encadrant non trouvé'}), 404
    
    affectations = AffectationStagiaireEncadrant.query.filter_by(encadrant_id=encadrant_id).all()
    stagiaires = []
    for aff in affectations:
        stagiaire = db.session.get(User, aff.stagiaire_id)
        if stagiaire:
            stagiaires.append({
                'id': stagiaire.id,
                'username': stagiaire.username,
                'prenom': stagiaire.prenom or '',     # ✅ AJOUTÉ
                'nom': stagiaire.nom or '',           # ✅ AJOUTÉ
                'email': stagiaire.email,
                'departement': stagiaire.departement,
                'type_stage': stagiaire.type_stage,
                'affectation_id': aff.id
            })
    
    return jsonify({
        'encadrant_id': encadrant_id,
        'encadrant_username': encadrant.username,
        'encadrant_prenom': encadrant.prenom or '',   # ✅ AJOUTÉ
        'encadrant_nom': encadrant.nom or '',         # ✅ AJOUTÉ
        'stagiaires': stagiaires,
        'total': len(stagiaires)
    }), 200


    
@app.route('/api/encadrant/<int:encadrant_id>/stagiaires/<int:stagiaire_id>', methods=['DELETE'])
@login_required
def desaffecter_stagiaire_de_encadrant(encadrant_id, stagiaire_id):
    """Désaffecte un stagiaire d'un encadrant"""
    if current_user.role not in {'RH', 'admin'}:
        return jsonify({'error': 'Accès refusé'}), 403
    
    aff = AffectationStagiaireEncadrant.query.filter_by(
        encadrant_id=encadrant_id, 
        stagiaire_id=stagiaire_id
    ).first()
    
    if not aff:
        return jsonify({'error': 'Affectation non trouvée'}), 404

    # ✅ SÉCURISATION PHASE 6.3.1 (Option B) : Blocage préventif non destructif si affectation projet active
    aff_projet = (
        AffectationStagiaireProjet.query
        .join(Projet, AffectationStagiaireProjet.projet_id == Projet.id)
        .filter(
            AffectationStagiaireProjet.stagiaire_id == aff.stagiaire_id,
            Projet.encadrant_id == aff.encadrant_id
        )
        .first()
    )
    if aff_projet:
        projet_titre = aff_projet.projet.titre if aff_projet.projet else 'inconnu'
        logger.warning(
            f"[DESAFFECTER_STAGIAIRE] ⚠️ Refus désaffectation (409): stagiaire {aff.stagiaire_id} affecté au projet '{projet_titre}' de l'encadrant {aff.encadrant_id}"
        )
        return jsonify({
            'error': f"Impossible de désaffecter ce stagiaire : il est actuellement affecté au projet '{projet_titre}'. Veuillez d'abord retirer son affectation au projet."
        }), 409
    
    try:
        db.session.delete(aff)
        db.session.commit()
        return jsonify({'message': 'Stagiaire désaffecté avec succès'}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"[DESAFFECTER_STAGIAIRE] Erreur: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/mes-stagiaires', methods=['GET'])
@login_required
def get_mes_stagiaires():
    if current_user.role != 'encadrant':
        return jsonify({'error': 'Accès refusé'}), 403
    
    affectations = AffectationStagiaireEncadrant.query.filter_by(encadrant_id=current_user.id).all()
    result = []
    for a in affectations:
        projet_affectation = AffectationStagiaireProjet.query.filter_by(stagiaire_id=a.stagiaire_id).first()
        projet_titre = None
        projet_id = None
        projet_type = None
        projet_objet = None
        projet_outils = None
        affectation_projet_id = None
        if projet_affectation:
            projet = db.session.get(Projet, projet_affectation.projet_id)
            # ✅ CLOISONNEMENT PHASE 6.3.1 : Ne divulguer le projet que s'il appartient à l'encadrant connecté
            if projet and projet.encadrant_id == current_user.id:
                projet_titre = projet.titre
                projet_id = projet.id
                projet_type = projet.type
                projet_objet = projet.objet
                projet_outils = projet.outils
                affectation_projet_id = projet_affectation.id
        
        result.append({
            'id': a.stagiaire_id,
            'username': a.stagiaire.username,
            'email': a.stagiaire.email,
            'type_stage': a.stagiaire.type_stage,  
            'projet_titre': projet_titre,
            'projet_id': projet_id,
            'projet_type': projet_type,
            'projet_objet': projet_objet,
            'projet_outils': projet_outils,
            'affectation_projet_id': affectation_projet_id,
            'progression': 0
        })
    return jsonify(result)

@app.route('/api/projets/<int:projet_id>/stagiaires', methods=['GET'])
@login_required
def get_stagiaires_projet(projet_id):
    if current_user.role != 'encadrant':
        return jsonify({'error': 'Accès refusé'}), 403
    
    projet = db.session.get(Projet, projet_id)
    if not projet:
        return jsonify({'error': 'Projet non trouvé'}), 404
    
    affectations = AffectationStagiaireProjet.query.filter_by(projet_id=projet_id).all()
    return jsonify([{
        'affectation_id': a.id,
        'id': a.stagiaire_id,
        'username': a.stagiaire.username,
        'email': a.stagiaire.email
    } for a in affectations])

@app.route('/api/projets/<int:projet_id>/stagiaires', methods=['POST'])
@login_required
def affecter_stagiaire_projet(projet_id):
    if current_user.role != 'encadrant':
        return jsonify({'error': 'Accès refusé'}), 403
    
    projet = Projet.query.filter_by(id=projet_id, encadrant_id=current_user.id).first()
    if not projet:
        return jsonify({'error': 'Projet non trouvé'}), 404
    
    data = request.get_json(silent=True) or {}
    stagiaire_id = data.get('stagiaire_id')
    if not stagiaire_id:
        return jsonify({'error': 'stagiaire_id manquant'}), 400
    
    aff_enc = AffectationStagiaireEncadrant.query.filter_by(encadrant_id=current_user.id, stagiaire_id=stagiaire_id).first()
    if not aff_enc:
        return jsonify({'error': 'Ce stagiaire ne vous est pas affecté'}), 400
    
    exist = AffectationStagiaireProjet.query.filter_by(stagiaire_id=stagiaire_id).first()
    if exist:
        return jsonify({'error': 'Ce stagiaire est déjà affecté à un projet'}), 400
    
    try:
        aff = AffectationStagiaireProjet(stagiaire_id=stagiaire_id, projet_id=projet_id)
        db.session.add(aff)
        db.session.commit()
        return jsonify({'message': 'Stagiaire affecté au projet', 'id': aff.id}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/projets/<int:projet_id>/stagiaires/<int:affectation_id>', methods=['DELETE'])
@login_required
def desaffecter_stagiaire_projet(projet_id, affectation_id):
    if current_user.role != 'encadrant':
        return jsonify({'error': 'Accès refusé'}), 403
    
    projet = db.session.get(Projet, projet_id)
    if not projet:
        return jsonify({'error': 'Projet non trouvé'}), 404
    
    aff = db.session.get(AffectationStagiaireProjet, affectation_id)
    if not aff or aff.projet_id != projet_id:
        return jsonify({'error': 'Affectation non trouvée'}), 404
    
    db.session.delete(aff)
    db.session.commit()
    return jsonify({'message': 'Stagiaire désaffecté du projet'})

@app.route('/api/affectation-projet-stagiaire', methods=['GET'])
@login_required
def get_affectation_projet_stagiaire():
    if current_user.role != 'stagiaire':
        return jsonify({'error': 'Accès refusé'}), 403
    
    # ✅ Récupérer l'affectation encadrant active
    aff_enc = AffectationStagiaireEncadrant.query.filter_by(stagiaire_id=current_user.id).first()
    active_encadrant = db.session.get(User, aff_enc.encadrant_id) if aff_enc else None

    # ✅ Récupérer l'affectation projet
    aff_proj = AffectationStagiaireProjet.query.filter_by(stagiaire_id=current_user.id).first()
    projet = db.session.get(Projet, aff_proj.projet_id) if aff_proj else None

    # ✅ CLOISONNEMENT PHASE 6.3.1 : Le projet ne doit être exposé que s'il correspond à l'encadrant actif
    projet_data = None
    if projet and active_encadrant and projet.encadrant_id == active_encadrant.id:
        projet_data = {
            'id': projet.id,
            'type': projet.type,
            'titre': projet.titre,
            'objet': projet.objet,
            'outils': projet.outils
        }
    
    return jsonify({
        'projet': projet_data,
        'encadrant_username': active_encadrant.username if active_encadrant else '',
        'encadrant_email': active_encadrant.email if active_encadrant else '',
        'encadrant_departement': active_encadrant.departement if active_encadrant else '',
        'encadrant_fonction': active_encadrant.fonction if active_encadrant else ''
    })

# ================== CHATBOT ROUTES ==================

@app.route("/api/ask", methods=["POST"])
@login_required
def ask():
    from chatbot_service import chatbot_answer
    try:
        payload = request.get_json() or {}
        question = (payload.get('question') or '').strip()
        if not question:
            return jsonify({'error': 'Question manquante'}), 400

        user_role = (getattr(current_user, 'role', '') or '').strip().lower()
        requested_role = payload.get('role')

        # RBAC Enforcement:
        # Non-admin users cannot override their assigned server-side role.
        # Only admin may explicitly specify a target role for inspection/testing.
        if requested_role:
            clean_requested = requested_role.strip().lower()
            if clean_requested != user_role and user_role != 'admin':
                logger.warning(
                    f"[SECURITY_RBAC] Tentative de substitution de rôle interceptée sur /api/ask: "
                    f"user={getattr(current_user, 'username', 'inconnu')} (rôle={user_role}) a demandé rôle={clean_requested}"
                )
                return jsonify({'error': 'Accès refusé : substitution de rôle non autorisée'}), 403
            effective_role = clean_requested if user_role == 'admin' else user_role
        else:
            effective_role = 'encadrant' if user_role == 'admin' else user_role

        datasets_dir = resolve_datasets_dir()
        answer_obj = chatbot_answer(effective_role, question, datasets_dir)
        logger.info(f"[ASK] user={getattr(current_user, 'username', '')} role={effective_role} q='{question[:60]}' meta={answer_obj.get('meta')}")
        return jsonify(answer_obj)
    except Exception as e:
        logger.error(f"[ASK] Fatal error: {e}", exc_info=True)
        return jsonify({'error': 'Erreur interne'}), 500

@app.route('/api/chatbot/stats')
@login_required
def chatbot_stats():
    try:
        from chatbot_service import service as chatbot_service_instance
        user_role = (getattr(current_user, 'role', '') or '').strip().lower()
        requested_role = request.args.get('role')
        if requested_role:
            requested_role = requested_role.strip().lower()

        # RBAC Enforcement:
        # admin and rh have supervisory access to global statistics or any role-scoped stats.
        # stagiaire and encadrant may only access stats scoped to their own role.
        is_supervisor = user_role in {'admin', 'rh'}
        if requested_role:
            if not is_supervisor and requested_role != user_role:
                logger.warning(
                    f"[SECURITY_RBAC] Tentative non autorisée d'accès aux stats du rôle: "
                    f"user={getattr(current_user, 'username', 'inconnu')} (rôle={user_role}) a demandé stats rôle={requested_role}"
                )
                return jsonify({'error': 'Accès refusé : vous ne pouvez pas accéder aux statistiques de ce rôle.'}), 403
            return jsonify(chatbot_service_instance.get_stats(role=requested_role))

        if is_supervisor:
            return jsonify(chatbot_service_instance.get_stats())
        else:
            return jsonify(chatbot_service_instance.get_stats(role=user_role))
    except Exception as e:
        logger.error(f"[CHATBOT_STATS] Erreur: {e}")
        return jsonify({'error': 'Impossible de récupérer les stats'}), 500

@app.route('/api/chatbot/suggestions')
@login_required
def chatbot_suggestions():
    try:
        from chatbot_service import service as chatbot_service_instance
        user_role = (getattr(current_user, 'role', '') or '').strip().lower()
        requested_role = request.args.get('role')
        if requested_role:
            clean_requested = requested_role.strip().lower()
            if clean_requested != user_role and user_role != 'admin':
                logger.warning(
                    f"[SECURITY_RBAC] Tentative de substitution de rôle sur suggestions: "
                    f"user={getattr(current_user, 'username', 'inconnu')} (rôle={user_role}) a demandé rôle={clean_requested}"
                )
                return jsonify({'error': 'Accès refusé : substitution de rôle non autorisée'}), 403
            effective_role = clean_requested if user_role == 'admin' else user_role
        else:
            effective_role = 'encadrant' if user_role == 'admin' else user_role

        datasets_dir = resolve_datasets_dir()
        sugs = chatbot_service_instance.get_suggestions(effective_role, datasets_dir)
        return jsonify({'suggestions': sugs})
    except Exception as e:
        logger.error(f"[CHATBOT_SUGGESTIONS] Erreur: {e}")
        return jsonify({'suggestions': []})

@app.route('/api/chatbot/autocomplete', methods=['POST'])
@login_required
def chatbot_autocomplete():
    try:
        from chatbot_service import service as chatbot_service_instance
        data = request.get_json() or {}
        user_role = (getattr(current_user, 'role', '') or '').strip().lower()
        requested_role = data.get('role')
        if requested_role:
            clean_requested = requested_role.strip().lower()
            if clean_requested != user_role and user_role != 'admin':
                logger.warning(
                    f"[SECURITY_RBAC] Tentative de substitution de rôle sur autocomplete: "
                    f"user={getattr(current_user, 'username', 'inconnu')} (rôle={user_role}) a demandé rôle={clean_requested}"
                )
                return jsonify({'error': 'Accès refusé : substitution de rôle non autorisée'}), 403
            effective_role = clean_requested if user_role == 'admin' else user_role
        else:
            effective_role = 'encadrant' if user_role == 'admin' else user_role

        query = (data.get('question') or data.get('query') or '').strip()
        datasets_dir = resolve_datasets_dir()
        sugs = chatbot_service_instance.autocomplete(effective_role, query, datasets_dir)
        return jsonify({'suggestions': sugs})
    except Exception as e:
        logger.error(f"[CHATBOT_AUTOCOMPLETE] Erreur: {e}")
        return jsonify({'suggestions': []})

@app.route('/api/chatbot/feedback', methods=['POST'])
@login_required
def chatbot_feedback():
    try:
        from chatbot_service import service as chatbot_service_instance
        data = request.get_json() or {}
        user_role = (getattr(current_user, 'role', '') or '').strip().lower()
        requested_role = data.get('role')
        if requested_role:
            clean_requested = requested_role.strip().lower()
            if clean_requested != user_role and user_role != 'admin':
                return jsonify({'error': 'Accès refusé : substitution de rôle non autorisée'}), 403
            effective_role = clean_requested if user_role == 'admin' else user_role
        else:
            effective_role = 'encadrant' if user_role == 'admin' else user_role

        question = data.get('question')
        answer = data.get('answer')
        useful = bool(data.get('useful'))
        meta = data.get('meta') or {}
        chatbot_service_instance.record_feedback(effective_role, question, answer, useful, meta)
        return jsonify({'status': 'ok'})
    except Exception as e:
        logger.error(f"[CHATBOT_FEEDBACK] Erreur: {e}")
        return jsonify({'status': 'error'}), 500

@app.route("/api/health")
def health():
    db_status = "connected"
    engine_name = "postgresql" if db_url and db_url.startswith("postgresql") else "sqlite"
    try:
        db.session.execute(text("SELECT 1;"))
    except Exception as e:
        db_status = f"disconnected: {e}"
    
    is_healthy = db_status == "connected"
    return jsonify({
        "status": "healthy" if is_healthy else "unhealthy",
        "message": "Service is running",
        "database": {
            "status": db_status,
            "engine": engine_name
        }
    }), (200 if is_healthy else 503)

@app.after_request
def after_request(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response




@app.errorhandler(Exception)
def handle_unexpected_exception(error):
    if isinstance(error, HTTPException):
        return error

    logger.error("[UNHANDLED] %s %s failed: %s", request.method, request.path, error, exc_info=True)
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Erreur interne du serveur'}), 500
    return 'Une erreur interne est survenue.', 500

@app.errorhandler(405)
def handle_method_not_allowed(error):
    logger.warning('[METHOD_NOT_ALLOWED] %s %s', request.method, request.path)
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Méthode non autorisée pour cette route'}), 405
    return error, 405

# ================== CLI COMMANDS ==================

@app.cli.command('add-cin-column')
def add_cin_column():
    from sqlalchemy import inspect, text
    import logging
    logger = logging.getLogger(__name__)
    
    with app.app_context():
        try:
            insp = inspect(db.engine)
            
            if 'attestation_stage' not in insp.get_table_names():
                print('❌ La table attestation_stage n\'existe pas.')
                return
            
            columns = [c['name'] for c in insp.get_columns('attestation_stage')]
            if 'cin' in columns:
                print('ℹ️ La colonne cin existe déjà.')
                return
            
            with db.engine.begin() as conn:
                conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN cin VARCHAR(10);'))
            print('✅ Colonne cin ajoutée avec succès à la table attestation_stage.')
            logger.info('[DB_MIGRATION] Colonne attestation_stage.cin ajoutée.')
        except Exception as e:
            print(f'❌ Erreur lors de l\'ajout de la colonne cin: {e}')

@app.cli.command('migrate-pdf-path')
def migrate_pdf_path():
    from sqlalchemy import inspect, Column, String, text
    insp = inspect(db.engine)
    if 'pdf_path' not in [c['name'] for c in insp.get_columns('user')]:
        with db.engine.begin() as conn:
            conn.execute(text('ALTER TABLE "user" ADD COLUMN pdf_path VARCHAR(300);'))
        print('Colonne pdf_path ajoutée.')
    else:
        print('Colonne pdf_path déjà présente.')

@app.cli.command('fix-pdf-paths')
def fix_pdf_paths():
    users = User.query.filter(User.pdf_path != None).all()
    count = 0
    for user in users:
        if '/' in user.pdf_path or '\\' in user.pdf_path:
            user.pdf_path = user.pdf_path.replace('\\', '/').split('/')[-1]
            count += 1
    db.session.commit()
    print(f"{count} pdf_path corrigés.")

@app.cli.command('create-admin')
def create_admin():
    username = os.getenv('ADMIN_USERNAME', 'admin')
    email = (os.getenv('ADMIN_EMAIL') or '').strip().lower()
    pwd = os.getenv('ADMIN_PASSWORD') or ''
    
    if not email or not pwd:
        print('Missing env vars: ADMIN_EMAIL and ADMIN_PASSWORD')
        return
    
    existing = User.query.filter(db.func.lower(User.email) == email).first()
    if existing:
        existing.username = username or existing.username
        existing.role = 'admin'
        existing.password = bcrypt.generate_password_hash(pwd).decode('utf-8')
        db.session.commit()
        print(f"Updated user to admin: {email}")
        return
    
    u = User(
        username=username,
        email=email,
        password=bcrypt.generate_password_hash(pwd).decode('utf-8'),
        role='admin',
    )
    db.session.add(u)
    db.session.commit()
    print(f"Created admin: {email}")

@app.cli.command('migrate-user-departement')
def migrate_user_departement():
    insp = inspect(db.engine)
    if 'departement' not in [c['name'] for c in insp.get_columns('user')]:
        with db.engine.begin() as conn:
            conn.execute(text('ALTER TABLE "user" ADD COLUMN departement VARCHAR(120);'))
        print('Colonne departement ajoutée.')
    else:
        print('Colonne departement déjà présente.')

@app.cli.command('migrate-user-fonction')
def migrate_user_fonction():
    insp = inspect(db.engine)
    if 'fonction' not in [c['name'] for c in insp.get_columns('user')]:
        with db.engine.begin() as conn:
            conn.execute(text('ALTER TABLE "user" ADD COLUMN fonction VARCHAR(120);'))
        print('✅ Colonne fonction ajoutée avec succès.')
    else:
        print('ℹ️ Colonne fonction déjà présente.')

@app.cli.command('migrate-attestation-statut')
def migrate_attestation_statut():
    """Migrer les statuts des attestations de 'traitée' vers 'émise'"""
    from sqlalchemy import text
    try:
        with app.app_context():
            with db.engine.begin() as conn:
                # Compter d'abord les attestations concernées
                count_result = conn.execute(
                    text("SELECT COUNT(*) FROM attestation_stage WHERE statut = 'traitée'")
                )
                count = count_result.scalar() or 0
                
                if count > 0:
                    result = conn.execute(
                        text("UPDATE attestation_stage SET statut = 'émise' WHERE statut = 'traitée'")
                    )
                    print(f"✅ {count} attestation(s) mises à jour de 'traitée' vers 'émise'.")
                else:
                    print("ℹ️ Aucune attestation avec le statut 'traitée' à migrer.")
    except Exception as e:
        print(f"❌ Erreur lors de la migration: {e}")

@app.cli.command('add-name-columns')
def add_name_columns():
    from sqlalchemy import inspect, text
    insp = inspect(db.engine)
    
    if 'prenom' not in [c['name'] for c in insp.get_columns('user')]:
        with db.engine.begin() as conn:
            conn.execute(text('ALTER TABLE "user" ADD COLUMN prenom VARCHAR(120);'))
        print('✅ Colonne prenom ajoutée.')
    else:
        print('ℹ️ Colonne prenom déjà présente.')
    
    if 'nom' not in [c['name'] for c in insp.get_columns('user')]:
        with db.engine.begin() as conn:
            conn.execute(text('ALTER TABLE "user" ADD COLUMN nom VARCHAR(120);'))
        print('✅ Colonne nom ajoutée.')
    else:
        print('ℹ️ Colonne nom déjà présente.')
    
    print('✅ Migration terminée avec succès !')



# ================== SECTION MAIN ==================
def init_db_and_warmup():
    with app.app_context():
        try:
            db.create_all()
            insp = inspect(db.engine)
            if 'user' in insp.get_table_names():
                user_cols = [c['name'].lower() for c in insp.get_columns('user')]
                with db.engine.begin() as conn:
                    if 'adresse' not in user_cols:
                        conn.execute(text('ALTER TABLE "user" ADD COLUMN adresse VARCHAR(255);'))
                        logger.info("[DB_INIT] Colonne adresse ajoutée.")
                    if 'prenom' not in user_cols:
                        conn.execute(text('ALTER TABLE "user" ADD COLUMN prenom VARCHAR(120);'))
                        logger.info("[DB_INIT] Colonne prenom ajoutée.")
                    if 'nom' not in user_cols:
                        conn.execute(text('ALTER TABLE "user" ADD COLUMN nom VARCHAR(120);'))
                        logger.info("[DB_INIT] Colonne nom ajoutée.")
            if 'attestation_stage' in insp.get_table_names():
                att_cols = [c['name'].lower() for c in insp.get_columns('attestation_stage')]
                with db.engine.begin() as conn:
                    if 'type_stage' not in att_cols:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN type_stage VARCHAR(100);'))
                        logger.info("[DB_INIT] Colonne type_stage ajoutée à attestation_stage.")
                    if 'is_deleted' not in att_cols:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN is_deleted BOOLEAN NOT NULL DEFAULT FALSE;'))
                        logger.info("[DB_INIT] Colonne is_deleted ajoutée à attestation_stage.")
                    if 'deleted_at' not in att_cols:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN deleted_at TIMESTAMP;'))
                        logger.info("[DB_INIT] Colonne deleted_at ajoutée à attestation_stage.")
                    if 'deleted_by_id' not in att_cols:
                        conn.execute(text('ALTER TABLE attestation_stage ADD COLUMN deleted_by_id INTEGER;'))
                        logger.info("[DB_INIT] Colonne deleted_by_id ajoutée à attestation_stage.")
            logger.info("[DB_INIT] Database tables created.")

        except Exception as e:
            logger.error(f"[DB_INIT] Database initialization failed: {e}", exc_info=True)
            raise RuntimeError(f"Database initialization failed: {e}") from e

        try:
            from chatbot_service import service as chatbot_service_instance
            datasets_dir = resolve_datasets_dir()
            loaded = []
            unloaded = []
            for r in ['encadrant', 'stagiaire', 'rh']:
                d = chatbot_service_instance._load_role_dataset(r, datasets_dir)
                if d is not None:
                    loaded.append(r)
                else:
                    unloaded.append(r)
            logger.info(f'[CHATBOT_WARMUP] Datasets chargés en mémoire: {loaded} | Non montés ou indisponibles: {unloaded}')
        except Exception as e:
            logger.warning(f'[CHATBOT_WARMUP] Échec warmup: {e}')
        return True

if __name__ == "__main__":
    try:
        init_db_and_warmup()
    except Exception as e:
        logger.critical(f"Abandon du démarrage : échec critique de la base de données: {e}")
        import sys
        sys.exit(1)
    port = int(os.environ.get("PORT", 5000))
    logger.info(f"Starting Flask application on port {port}")
    debug = os.environ.get("FLASK_DEBUG", "1") not in {"0", "false", "False"}
    app.run(host="0.0.0.0", port=port, debug=debug, use_reloader=debug, threaded=True)
    
@app.cli.command('add-registration-columns')
def add_registration_columns():
    from sqlalchemy import inspect, text
    
    with app.app_context():
        try:
            insp = inspect(db.engine)
            columns = [c['name'] for c in insp.get_columns('user')]
            
            if 'cin' not in columns:
                with db.engine.begin() as conn:
                    conn.execute(text('ALTER TABLE "user" ADD COLUMN cin VARCHAR(10);'))
                print('✅ Colonne cin ajoutée')
            else:
                print('ℹ️ Colonne cin existe déjà')
            
            if 'phone' not in columns:
                with db.engine.begin() as conn:
                    conn.execute(text('ALTER TABLE "user" ADD COLUMN phone VARCHAR(20);'))
                print('✅ Colonne phone ajoutée')
            else:
                print('ℹ️ Colonne phone existe déjà')
            
            if 'is_verified' not in columns:
                with db.engine.begin() as conn:
                    conn.execute(text('ALTER TABLE "user" ADD COLUMN is_verified BOOLEAN DEFAULT FALSE;'))
                print('✅ Colonne is_verified ajoutée')
            else:
                print('ℹ️ Colonne is_verified existe déjà')
            
            db.create_all()
            print('✅ Nouvelles tables créées avec succès')
            
        except Exception as e:
            print(f'❌ Erreur: {e}')