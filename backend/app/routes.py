import csv
import io
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import (
    create_access_token,
    get_jwt_identity,
    jwt_required,
    set_access_cookies,
    unset_jwt_cookies,
)
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from werkzeug.utils import secure_filename

from . import db, limiter
from .models import *

api = Blueprint("api", __name__)

def error(code, message, status=400):
    return jsonify(error={"code": code, "message": message}), status

def current_user():
    identity = get_jwt_identity()
    return db.session.get(User, int(identity)) if identity else None

def require_role(*roles):
    user = current_user()
    if not user or user.role not in roles:
        return None
    return user

def serialize_case(case):
    return {
        "id": case.id, "title": case.title, "description": case.description,
        "difficulty": case.difficulty, "estimated_duration": case.estimated_duration,
        "status": case.status.value,
    }

def normalize_answer(value):
    text = unicodedata.normalize("NFKC", str(value)).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text

def progress_for(case_id):
    user = current_user()
    if not user:
        return None
    progress = db.session.query(CaseProgress).filter_by(case_id=case_id, user_id=user.id).first()
    if not progress:
        progress = CaseProgress(case_id=case_id, user_id=user.id)
        db.session.add(progress)
        db.session.commit()
    return progress

@api.get("/health")
def health():
    return jsonify(status="ok", simulation=True)

@api.post("/auth/google")
@limiter.limit("10 per minute")
def google_login():
    payload = request.get_json(silent=True) or {}
    credential = payload.get("credential")
    if not credential:
        return error("AUTH_REQUIRED", "A Google ID credential is required.", 401)
    from flask import current_app
    try:
        verified = id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            audience=current_app.config["GOOGLE_CLIENT_ID"] or None,
        )
    except Exception:
        return error("INVALID_TOKEN", "Invalid or expired Google credential.", 401)
    email = verified.get("email")
    subject = verified.get("sub")
    if not email or not subject:
        return error("INVALID_TOKEN", "The Google credential did not include email and profile.", 401)
    user = db.session.query(User).filter((User.google_subject == subject) | (User.email == email)).first()
    if not user:
        user = User(name=verified.get("name", ""), email=email, google_subject=subject)
        db.session.add(user)
    else:
        user.google_subject = user.google_subject or subject
        user.name = verified.get("name", user.name)
        user.last_active_at = datetime.now(timezone.utc)
    db.session.commit()
    response = jsonify(user={"id": user.id, "name": user.name, "email": user.email, "role": user.role.value})
    set_access_cookies(response, create_access_token(identity=str(user.id), additional_claims={"role": user.role.value}))
    return response

@api.post("/auth/logout")
def logout():
    response = jsonify(status="logged_out")
    unset_jwt_cookies(response)
    return response

@api.get("/auth/me")
@jwt_required()
def me():
    user = current_user()
    return jsonify(user={"id": user.id, "name": user.name, "email": user.email, "role": user.role.value})

@api.get("/cases")
def cases():
    if current_user() and request.headers.get("Authorization"):
        pass
    items = db.session.query(Case).filter_by(status=CaseStatus.PUBLISHED).all()
    return jsonify(cases=[serialize_case(case) for case in items])

@api.get("/cases/<int:case_id>")
@jwt_required()
def case_detail(case_id):
    case = db.session.get(Case, case_id)
    if not case or case.status != CaseStatus.PUBLISHED:
        return error("CASE_NOT_AVAILABLE", "This case is not published.", 404)
    locations = db.session.query(Location).filter_by(case_id=case_id).all()
    return jsonify(case={
        **serialize_case(case),
        "background": case.background,
        "objectives": case.objectives,
        "guidelines": case.guidelines,
        "participant_role": case.participant_role,
        "deliverables": case.deliverables,
        "locations": [{
            "id": loc.id, "name": loc.name, "model_asset": loc.model_asset,
            "unlock_rule": loc.unlock_rule,
            "hotspots": [{
                "id": h.id, "name": h.name, "position": h.position, "type": h.type,
                "linked_item": h.linked_item, "prerequisite": h.prerequisite,
            } for h in db.session.query(Hotspot).filter_by(location_id=loc.id).all()],
        } for loc in locations],
    })

@api.post("/cases/<int:case_id>/start")
@jwt_required()
def start_case(case_id):
    case = db.session.get(Case, case_id)
    if not case or case.status != CaseStatus.PUBLISHED:
        return error("CASE_NOT_AVAILABLE", "This case cannot be started.", 404)
    progress = progress_for(case_id)
    return jsonify(progress={"id": progress.id, "status": progress.status.value, "score": progress.score, "ack_guidelines": progress.ack_guidelines})

@api.post("/cases/<int:case_id>/ack-guidelines")
@jwt_required()
def ack_guidelines(case_id):
    progress = progress_for(case_id)
    progress.ack_guidelines = True
    db.session.commit()
    return jsonify(progress={"id": progress.id, "ack_guidelines": True})

@api.get("/progress/<int:progress_id>/locker")
@jwt_required()
def locker(progress_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    query = db.session.query(CollectedEvidence).filter_by(progress_id=progress_id)
    search = request.args.get("search", "").lower()
    tag = request.args.get("tag")
    sort = request.args.get("sort", "newest")
    rows = []
    for collected in query.all():
        item = db.session.get(EvidenceItem, collected.evidence_id)
        if search and search not in f"{item.title} {item.type} {item.source} {item.detail}".lower():
            continue
        if tag and tag not in collected.tags:
            continue
        rows.append({
            "id": item.id, "title": item.title, "type": item.type, "source": item.source,
            "detail": item.detail, "collected_at": collected.collected_at.isoformat(),
            "tags": collected.tags, "notes": collected.notes,
        })
    rows.sort(key=lambda row: row["collected_at"], reverse=(sort != "oldest"))
    return jsonify(evidence=rows)

@api.post("/progress/<int:progress_id>/evidence/<int:evidence_id>/collect")
@jwt_required()
def collect_evidence(progress_id, evidence_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    item = db.session.get(EvidenceItem, evidence_id)
    if not item or item.case_id != progress.case_id:
        return error("NOT_FOUND", "Evidence is not available in this case.", 404)
    existing = db.session.query(CollectedEvidence).filter_by(progress_id=progress_id, evidence_id=evidence_id).first()
    if existing:
        return jsonify(status="duplicate", evidence={"id": item.id, "title": item.title})
    collected = CollectedEvidence(progress_id=progress_id, evidence_id=evidence_id, collector_id=user.id)
    db.session.add(collected)
    db.session.commit()
    return jsonify(status="collected", evidence={"id": item.id, "title": item.title})

@api.patch("/progress/<int:progress_id>/evidence/<int:evidence_id>")
@jwt_required()
def update_evidence(progress_id, evidence_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    collected = db.session.query(CollectedEvidence).filter_by(progress_id=progress_id, evidence_id=evidence_id).first()
    if not collected:
        return error("NOT_FOUND", "Evidence has not been collected.", 404)
    body = request.get_json(silent=True) or {}
    collected.tags = [str(tag)[:30] for tag in body.get("tags", collected.tags)][:10]
    collected.notes = str(body.get("notes", collected.notes))[:5000]
    db.session.commit()
    return jsonify(status="saved")

@api.get("/progress/<int:progress_id>/devices")
@jwt_required()
def devices(progress_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    rows = db.session.query(Device).filter_by(case_id=progress.case_id).all()
    return jsonify(devices=[{"id": d.id, "name": d.name, "type": d.type, "data": d.data} for d in rows])

@api.get("/progress/<int:progress_id>/puzzles")
@jwt_required()
def puzzles(progress_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    rows = db.session.query(Puzzle).filter_by(case_id=progress.case_id).all()
    return jsonify(puzzles=[{
        "id": p.id, "title": p.title, "prompt": p.prompt, "type": p.type,
        "options": p.options, "points": p.points, "max_attempts": p.max_attempts,
        "prerequisite": p.prerequisite, "unlock_rule": p.unlock_rule,
    } for p in rows])

@api.post("/progress/<int:progress_id>/puzzles/<int:puzzle_id>/submit")
@jwt_required()
def submit_puzzle(progress_id, puzzle_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    puzzle = db.session.get(Puzzle, puzzle_id)
    if not puzzle or puzzle.case_id != progress.case_id:
        return error("NOT_FOUND", "Puzzle is not available.", 404)
    if puzzle.max_attempts:
        attempts = db.session.query(PuzzleAttempt).filter_by(progress_id=progress_id, puzzle_id=puzzle_id).count()
        if attempts >= puzzle.max_attempts:
            return error("ATTEMPT_LIMIT", "This puzzle has reached its attempt limit.", 429)
    answer = (request.get_json(silent=True) or {}).get("answer", "")
    normalized = normalize_answer(answer)
    expected = normalize_answer(puzzle.solution)
    result = "correct" if normalized == expected else "incorrect"
    attempt = PuzzleAttempt(progress_id=progress_id, puzzle_id=puzzle_id, answer=str(answer)[:1000], result=result)
    db.session.add(attempt)
    if result == "correct":
        progress.score += max(0, puzzle.points)
    db.session.commit()
    return jsonify(result=result, attempts=db.session.query(PuzzleAttempt).filter_by(progress_id=progress_id, puzzle_id=puzzle_id).count())

@api.get("/progress/<int:progress_id>/puzzles/<int:puzzle_id>/hints")
@jwt_required()
def hints(progress_id, puzzle_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    used = db.session.query(HintUsage).join(Hint).filter(HintUsage.progress_id == progress_id, Hint.puzzle_id == puzzle_id).all()
    ids = {u.hint_id for u in used}
    hints = db.session.query(Hint).filter_by(puzzle_id=puzzle_id).order_by(Hint.level).all()
    return jsonify(hints=[{"id": h.id, "level": h.level, "text": h.text if h.id in ids else None, "penalty": h.penalty, "revealed": h.id in ids} for h in hints])

@api.post("/progress/<int:progress_id>/puzzles/<int:puzzle_id>/hints/<int:hint_id>/reveal")
@jwt_required()
def reveal_hint(progress_id, puzzle_id, hint_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    hint = db.session.get(Hint, hint_id)
    if not hint or hint.puzzle_id != puzzle_id:
        return error("NOT_FOUND", "Hint is not available.", 404)
    existing = db.session.query(HintUsage).filter_by(progress_id=progress_id, hint_id=hint_id).first()
    if not existing:
        body = request.get_json(silent=True) or {}
        if hint.penalty and not body.get("confirmed"):
            return error("CONFIRMATION_REQUIRED", "This hint has a score penalty. Confirm before revealing.", 409)
        db.session.add(HintUsage(progress_id=progress_id, hint_id=hint_id))
        progress.score = max(0, progress.score - hint.penalty)
        db.session.commit()
    return jsonify(hint={"id": hint.id, "level": hint.level, "text": hint.text})

@api.get("/progress/<int:progress_id>/timeline")
@jwt_required()
def timeline(progress_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    rows = db.session.query(TimelineEvent).filter_by(progress_id=progress_id).order_by(TimelineEvent.event_time).all()
    return jsonify(events=[{"id": r.id, "event_time": r.event_time, "description": r.description, "evidence_ids": r.evidence_ids, "last_editor_id": r.last_editor_id} for r in rows])

@api.post("/progress/<int:progress_id>/timeline")
@jwt_required()
def add_timeline(progress_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    body = request.get_json(silent=True) or {}
    if not body.get("event_time") or not str(body.get("description", "")).strip():
        return error("VALIDATION", "Time and description are required.")
    event = TimelineEvent(progress_id=progress_id, event_time=str(body["event_time"])[:40],
                          description=str(body["description"])[:2000],
                          evidence_ids=[int(i) for i in body.get("evidence_ids", [])][:20],
                          last_editor_id=user.id)
    db.session.add(event)
    db.session.commit()
    return jsonify(event={"id": event.id, "event_time": event.event_time, "description": event.description})

@api.get("/progress/<int:progress_id>/suspects")
@jwt_required()
def suspects(progress_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    rows = db.session.query(Suspect).filter_by(case_id=progress.case_id).all()
    assessments = {a.suspect_id: a for a in db.session.query(SuspectAssessment).filter_by(progress_id=progress_id).all()}
    return jsonify(suspects=[{
        "id": s.id, "name": s.name, "role": s.role, "profile": s.profile,
        "stated_account": s.stated_account,
        "assessment": None if s.id not in assessments else {
            "relation": assessments[s.id].relation, "confidence": assessments[s.id].confidence,
            "evidence_ids": assessments[s.id].evidence_ids,
        },
    } for s in rows])

@api.put("/progress/<int:progress_id>/suspects/<int:suspect_id>")
@jwt_required()
def assess_suspect(progress_id, suspect_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    suspect = db.session.get(Suspect, suspect_id)
    if not suspect or suspect.case_id != progress.case_id:
        return error("NOT_FOUND", "Suspect is not available.", 404)
    body = request.get_json(silent=True) or {}
    relation = body.get("relation")
    if relation not in ("supporting", "contradicting", "neutral"):
        return error("VALIDATION", "Relation must be supporting, contradicting or neutral.")
    confidence = max(0, min(100, int(body.get("confidence", 50))))
    assessment = db.session.query(SuspectAssessment).filter_by(progress_id=progress_id, suspect_id=suspect_id).first()
    if not assessment:
        assessment = SuspectAssessment(progress_id=progress_id, suspect_id=suspect_id)
        db.session.add(assessment)
    assessment.relation = relation
    assessment.confidence = confidence
    assessment.evidence_ids = [int(i) for i in body.get("evidence_ids", [])][:20]
    db.session.commit()
    return jsonify(status="saved")

@api.route("/progress/<int:progress_id>/report", methods=["GET", "PUT"])
@jwt_required()
def report(progress_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    row = db.session.query(Report).filter_by(progress_id=progress_id).first()
    if request.method == "GET":
        if not row:
            return jsonify(report={"content": {}, "status": "Draft", "auto_score": 0, "manual_score": None, "feedback": ""})
        return jsonify(report={"content": row.content, "status": row.status.value, "auto_score": row.auto_score, "manual_score": row.manual_score, "feedback": row.feedback, "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None})
    if row and row.status == ReportStatus.LOCKED:
        return error("REPORT_LOCKED", "The submitted report is locked.", 409)
    body = request.get_json(silent=True) or {}
    if not row:
        row = Report(progress_id=progress_id)
        db.session.add(row)
    row.content = body.get("content", row.content)
    db.session.commit()
    return jsonify(status="saved")

@api.post("/progress/<int:progress_id>/report/submit")
@jwt_required()
def submit_report(progress_id):
    progress = db.session.get(CaseProgress, progress_id)
    user = current_user()
    if not progress or progress.user_id != user.id:
        return error("FORBIDDEN", "You cannot access this progress record.", 403)
    row = db.session.query(Report).filter_by(progress_id=progress_id).first()
    if not row:
        row = Report(progress_id=progress_id)
        db.session.add(row)
    content = row.content or {}
    required = ["summary", "suspects", "motive", "method", "supporting_evidence", "timeline", "recommendations"]
    missing = [field for field in required if not str(content.get(field, "")).strip()]
    if missing:
        return error("MANDATORY_FIELDS", f"Complete required fields: {', '.join(missing)}.", 422)
    row.status = ReportStatus.LOCKED
    row.submitted_at = datetime.now(timezone.utc)
    progress.status = ProgressStatus.SUBMITTED
    solution = db.session.query(CaseSolution).filter_by(case_id=progress.case_id).first()
    score = progress.score
    if solution:
        culprit = str(content.get("suspects", "")).lower()
        if normalize_answer(solution.culprit) in normalize_answer(culprit):
            score += int(solution.scoring.get("culprit", 40))
        collected = {c.evidence_id for c in db.session.query(CollectedEvidence).filter_by(progress_id=progress_id).all()}
        key_ids = set(solution.key_evidence or [])
        score += int(solution.scoring.get("evidence", 5)) * len(collected.intersection(key_ids))
    row.auto_score = score
    progress.score = score
    db.session.commit()
    return jsonify(status="locked", submitted_at=row.submitted_at.isoformat(), auto_score=row.auto_score)

@api.get("/admin/cases")
@jwt_required()
def admin_cases():
    if not require_role(Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Administrator role required.", 403)
    return jsonify(cases=[{**serialize_case(c), "locations": db.session.query(Location).filter_by(case_id=c.id).count()} for c in db.session.query(Case).all()])

@api.post("/admin/cases")
@jwt_required()
def create_case():
    if not require_role(Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Administrator role required.", 403)
    body = request.get_json(silent=True) or {}
    if not str(body.get("title", "")).strip():
        return error("VALIDATION", "Case title is required.")
    case = Case(title=str(body["title"])[:200], description=str(body.get("description", ""))[:5000],
                background=str(body.get("background", ""))[:10000],
                objectives=str(body.get("objectives", ""))[:5000],
                guidelines=str(body.get("guidelines", ""))[:10000],
                difficulty=str(body.get("difficulty", "Medium"))[:30],
                estimated_duration=max(1, min(1440, int(body.get("estimated_duration", 60)))))
    db.session.add(case)
    db.session.flush()
    db.session.add(AuditLog(user_id=current_user().id, action="case.create", detail={"case_id": case.id}))
    db.session.commit()
    return jsonify(case=serialize_case(case)), 201

@api.post("/admin/cases/<int:case_id>/<string:action>")
@jwt_required()
def case_action(case_id, action):
    if not require_role(Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Administrator role required.", 403)
    case = db.session.get(Case, case_id)
    if not case:
        return error("NOT_FOUND", "Case not found.", 404)
    allowed = {"publish": CaseStatus.PUBLISHED, "unpublish": CaseStatus.DRAFT, "archive": CaseStatus.ARCHIVED}
    if action not in allowed:
        return error("NOT_FOUND", "Unknown case action.", 404)
    case.status = allowed[action]
    db.session.add(AuditLog(user_id=current_user().id, action=f"case.{action}", detail={"case_id": case.id}))
    db.session.commit()
    return jsonify(status=case.status.value)

@api.post("/admin/cases/<int:case_id>/duplicate")
@jwt_required()
def duplicate_case(case_id):
    if not require_role(Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Administrator role required.", 403)
    source = db.session.get(Case, case_id)
    if not source:
        return error("NOT_FOUND", "Case not found.", 404)
    duplicate = Case(title=f"{source.title} (Copy)", description=source.description, background=source.background,
                     objectives=source.objectives, guidelines=source.guidelines, difficulty=source.difficulty,
                     estimated_duration=source.estimated_duration, status=CaseStatus.DRAFT)
    db.session.add(duplicate)
    db.session.flush()
    for loc in db.session.query(Location).filter_by(case_id=source.id).all():
        new_loc = Location(case_id=duplicate.id, name=loc.name, model_asset=loc.model_asset, unlock_rule=loc.unlock_rule)
        db.session.add(new_loc)
    db.session.commit()
    return jsonify(case=serialize_case(duplicate)), 201

@api.post("/teams")
@jwt_required()
def create_team():
    body = request.get_json(silent=True) or {}
    name = str(body.get("name", "")).strip()
    if not name:
        return error("VALIDATION", "Team name is required.")
    team = Team(name=name[:100], leader_id=current_user().id, max_members=int(body.get("max_members", 4)))
    db.session.add(team)
    db.session.flush()
    db.session.add(TeamMember(team_id=team.id, user_id=current_user().id))
    db.session.commit()
    return jsonify(team={"id": team.id, "name": team.name, "leader_id": team.leader_id}), 201

@api.post("/teams/<int:team_id>/members")
@jwt_required()
def add_team_member(team_id):
    team = db.session.get(Team, team_id)
    if not team or team.leader_id != current_user().id:
        return error("FORBIDDEN", "Only the team leader can add members.", 403)
    body = request.get_json(silent=True) or {}
    user = db.session.query(User).filter_by(email=str(body.get("email", "")).strip().lower()).first()
    if not user:
        return error("NOT_FOUND", "No participant account exists for that email.", 404)
    count = db.session.query(TeamMember).filter_by(team_id=team_id).count()
    if count >= team.max_members:
        return error("TEAM_LIMIT", "The team member limit has been reached.", 409)
    existing = db.session.query(TeamMember).filter_by(team_id=team_id, user_id=user.id).first()
    if existing:
        return error("DUPLICATE", "This member is already on the team.", 409)
    db.session.add(TeamMember(team_id=team_id, user_id=user.id))
    db.session.commit()
    return jsonify(status="added")

@api.get("/evaluator/reports")
@jwt_required()
def evaluator_reports():
    if not require_role(Role.EVALUATOR, Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Evaluator role required.", 403)
    reports = db.session.query(Report).filter(Report.status == ReportStatus.LOCKED).all()
    return jsonify(reports=[{
        "id": r.id, "progress_id": r.progress_id, "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
        "auto_score": r.auto_score, "manual_score": r.manual_score, "feedback": r.feedback,
    } for r in reports])

@api.get("/evaluator/reports/<int:report_id>")
@jwt_required()
def evaluator_report(report_id):
    if not require_role(Role.EVALUATOR, Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Evaluator role required.", 403)
    report = db.session.get(Report, report_id)
    if not report:
        return error("NOT_FOUND", "Report not found.", 404)
    return jsonify(report={"id": report.id, "content": report.content, "auto_score": report.auto_score,
                           "manual_score": report.manual_score, "feedback": report.feedback,
                           "submitted_at": report.submitted_at.isoformat() if report.submitted_at else None})

@api.put("/evaluator/reports/<int:report_id>/grade")
@jwt_required()
def grade_report(report_id):
    if not require_role(Role.EVALUATOR, Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Evaluator role required.", 403)
    report = db.session.get(Report, report_id)
    if not report or report.status != ReportStatus.LOCKED:
        return error("REPORT_UNAVAILABLE", "Only submitted reports can be graded.", 409)
    body = request.get_json(silent=True) or {}
    manual_score = max(0, min(1000, int(body.get("manual_score", 0))))
    report.manual_score = manual_score
    report.feedback = str(body.get("feedback", ""))[:5000]
    db.session.add(AuditLog(user_id=current_user().id, action="report.grade", detail={"report_id": report.id}))
    db.session.commit()
    return jsonify(status="graded", manual_score=manual_score)

@api.get("/admin/users")
@jwt_required()
def admin_users():
    if not require_role(Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Administrator role required.", 403)
    return jsonify(users=[{"id": u.id, "name": u.name, "email": u.email, "role": u.role.value} for u in db.session.query(User).all()])

@api.patch("/admin/users/<int:user_id>/role")
@jwt_required()
def admin_user_role(user_id):
    if not require_role(Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Administrator role required.", 403)
    user = db.session.get(User, user_id)
    if not user:
        return error("NOT_FOUND", "User not found.", 404)
    body = request.get_json(silent=True) or {}
    try:
        user.role = Role(body.get("role"))
    except ValueError:
        return error("VALIDATION", "Role must be Participant, Evaluator or Administrator.")
    db.session.add(AuditLog(user_id=current_user().id, action="user.role", detail={"target_user_id": user.id, "role": user.role.value}))
    db.session.commit()
    return jsonify(status="updated")

@api.get("/admin/results/export")
@jwt_required()
def export_results():
    if not require_role(Role.ADMINISTRATOR, Role.EVALUATOR):
        return error("FORBIDDEN", "Administrator or evaluator role required.", 403)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["progress_id", "case_id", "participant_id", "status", "auto_score", "manual_score"])
    for progress in db.session.query(CaseProgress).all():
        report = db.session.query(Report).filter_by(progress_id=progress.id).first()
        writer.writerow([progress.id, progress.case_id, progress.user_id or "", progress.status.value,
                         report.auto_score if report else progress.score,
                         report.manual_score if report else ""])
    response = jsonify(csv=output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=trinetra-results.csv"
    return response

@api.post("/admin/assets")
@jwt_required()
def upload_asset():
    if not require_role(Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Administrator role required.", 403)
    upload = request.files.get("file")
    if not upload:
        return error("VALIDATION", "No file uploaded.")
    allowed = {".glb", ".gltf", ".png", ".jpg", ".jpeg", ".webp", ".json"}
    filename = secure_filename(upload.filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in allowed:
        return error("UNSUPPORTED_FILE", "Asset type is not allowed.", 415)
    upload.stream.seek(0, 2)
    size = upload.stream.tell()
    upload.stream.seek(0)
    if size > 10 * 1024 * 1024:
        return error("PAYLOAD_TOO_LARGE", "Asset exceeds the 10 MB limit.", 413)
    directory = Path(__file__).resolve().parents[1] / "uploads"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    upload.save(path)
    asset = Asset(path=f"/uploads/{filename}", type=suffix.lstrip("."), size=size)
    db.session.add(asset)
    db.session.commit()
    return jsonify(asset={"id": asset.id, "path": asset.path, "type": asset.type}), 201

@api.get("/admin/cases/<int:case_id>/validate")
@jwt_required()
def validate_case(case_id):
    if not require_role(Role.ADMINISTRATOR):
        return error("FORBIDDEN", "Administrator role required.", 403)
    case = db.session.get(Case, case_id)
    if not case:
        return error("NOT_FOUND", "Case not found.", 404)
    issues = []
    if not case.background: issues.append("Missing case background")
    if not case.objectives: issues.append("Missing objectives")
    if not case.guidelines: issues.append("Missing investigation guidelines")
    if db.session.query(Location).filter_by(case_id=case.id).count() == 0: issues.append("No locations defined")
    if db.session.query(EvidenceItem).filter_by(case_id=case.id).count() == 0: issues.append("No evidence items defined")
    if db.session.query(CaseSolution).filter_by(case_id=case.id).first() is None: issues.append("Missing reference solution")
    return jsonify(valid=not issues, issues=issues)
