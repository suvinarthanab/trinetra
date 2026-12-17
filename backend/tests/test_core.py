import pytest
from app import create_app, db
from app.models import User, Role, Case, CaseStatus, Puzzle, Hint

@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "JWT_COOKIE_CSRF_PROTECT": False,
    })
    with app.app_context():
        db.create_all()
        user = User(name="Participant", email="participant@example.test", role=Role.PARTICIPANT)
        admin = User(name="Admin", email="admin@example.test", role=Role.ADMINISTRATOR)
        case = Case(title="Test Case", status=CaseStatus.PUBLISHED)
        db.session.add_all([user, admin, case])
        db.session.flush()
        db.session.add(Puzzle(case_id=case.id, title="Code", prompt="Enter code", type="code-entry",
                              solution="secret-42", points=100))
        db.session.commit()
    with app.test_client() as client:
        yield client

def auth_header(client, user_id="1"):
    with client.application.app_context():
        from flask_jwt_extended import create_access_token
        token = create_access_token(identity=user_id)
    return {"Authorization": f"Bearer {token}"}

def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.get_json()["simulation"] is True

def test_role_protected_admin_route(client):
    response = client.get("/api/v1/admin/cases", headers=auth_header(client, "1"))
    assert response.status_code == 403

def test_solution_is_not_in_puzzle_payload(client):
    with client.application.app_context():
        from app.models import CaseProgress
        progress = CaseProgress(case_id=1, user_id=1)
        db.session.add(progress)
        db.session.commit()
        progress_id = progress.id
    response = client.get(f"/api/v1/progress/{progress_id}/puzzles", headers=auth_header(client, "1"))
    assert response.status_code == 200
    payload = response.get_json()["puzzles"][0]
    assert "solution" not in payload
