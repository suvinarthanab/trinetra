import os
from datetime import timedelta

from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
jwt = JWTManager()
limiter = Limiter(key_func=get_remote_address, default_limits=["200 per minute"])


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///trinetra.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY", "development-only-change-me"),
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=int(os.getenv("SESSION_MINUTES", "30"))),
        JWT_TOKEN_LOCATION=["cookies", "headers"],
        JWT_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
        JWT_COOKIE_CSRF_PROTECT=True,
        JWT_COOKIE_SAMESITE="Lax",
        GOOGLE_CLIENT_ID=os.getenv("GOOGLE_CLIENT_ID", ""),
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    jwt.init_app(app)
    limiter.init_app(app)
    CORS(app, supports_credentials=True, origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","))

    from .models import User, Team, Case, Location, Hotspot, EvidenceItem, Device, Artifact, Puzzle, Hint, Suspect, CaseSolution, CaseProgress, CollectedEvidence, PuzzleAttempt, HintUsage, TimelineEvent, CorrelationLink, SuspectAssessment, Report, AuditLog, Asset
    from .routes import api
    app.register_blueprint(api, url_prefix="/api/v1")

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error={"code": "PAYLOAD_TOO_LARGE", "message": "Upload exceeds the 10 MB limit."}), 413

    @app.errorhandler(404)
    def not_found(_):
        return jsonify(error={"code": "NOT_FOUND", "message": "The requested resource was not found."}), 404

    with app.app_context():
        db.create_all()

    return app
