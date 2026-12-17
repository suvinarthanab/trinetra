from app import create_app, db
from app.models import *

app = create_app()
with app.app_context():
    db.create_all()
    if db.session.query(Case).first():
        print("Database already seeded.")
    else:
        case = Case(
            title="The Vanishing Signal",
            description="A fictional signal station lost a critical archive before midnight.",
            background="At 22:48 fictional relay time, the museum's archive computer stopped responding. The exhibit was isolated and all physical access was logged.",
            objectives="Reconstruct the timeline, identify the responsible fictional character, and explain the motive and method.",
            guidelines="Collect evidence, solve puzzles, cite evidence in the report. Hints cost points. This is a pure fictional simulation.",
            difficulty="Medium",
            estimated_duration=45,
            status=CaseStatus.PUBLISHED,
            participant_role="Digital forensics investigator",
            deliverables="Timeline, suspect assessment and structured investigation report",
        )
        db.session.add(case)
        db.session.flush()
        location = Location(case_id=case.id, name="Archive Laboratory", unlock_rule={"type": "none"})
        db.session.add(location)
        db.session.flush()
        db.session.add(Hotspot(location_id=location.id, name="Evidence Cabinet", position={"x": -1.5, "y": 1, "z": 0}, type="evidence", linked_item="evidence:1"))
        evidence = EvidenceItem(case_id=case.id, title="Cabinet Access Record", type="Log", source="Archive Laboratory", detail="A fictional access record shows one door opening at 22:41.")
        db.session.add(evidence)
        db.session.flush()
        db.session.add(Hotspot(location_id=location.id, name="Exhibit Terminal", position={"x": 1.5, "y": 1, "z": 0}, type="device", linked_item="device:1"))
        device = Device(case_id=case.id, name="Fictional Archive Terminal", type="file_browser", data={"notice": "Fictional Simulation", "files": [
            {"name": "signal-log.txt", "timestamp": "2026-12-02T22:41:00Z", "actor": "Archive Keeper", "content": "Door opened for a scheduled preservation check."},
            {"name": "relay-note.txt", "timestamp": "2026-12-02T22:48:00Z", "actor": "Signal Operator", "content": "Relay output changed to a test pattern."},
        ]})
        db.session.add(device)
        db.session.flush()
        artifact = Artifact(device_id=device.id, title="Locked Relay Note", content="The fictional relay note is accessible after a fictional code.", metadata_json={"size": "1 KB", "created": "2026-12-02T22:48:00Z"}, is_locked=True, unlock_answer="4-TRINETRA", evidence_id=evidence.id)
        db.session.add(artifact)
        puzzle = Puzzle(case_id=case.id, title="Relay Pattern", prompt="Enter the fictional code shown on the evidence cabinet.", type="code-entry", solution="4-TRINETRA", options=None, points=100, max_attempts=5)
        db.session.add(puzzle)
        db.session.flush()
        db.session.add(Hint(puzzle_id=puzzle.id, level=1, text="Look for the number associated with the archive shift.", penalty=0))
        db.session.add(Hint(puzzle_id=puzzle.id, level=2, text="Combine the shift number with the platform name.", penalty=10))
        db.session.add(Hint(puzzle_id=puzzle.id, level=3, text="The format is number-hyphen-name.", penalty=20))
        db.session.add(Suspect(case_id=case.id, name="Mira Vale", role="Archive Keeper", profile="A fictional archivist responsible for scheduled preservation checks.", stated_account="She says she only opened the cabinet at 22:41."))
        db.session.add(Suspect(case_id=case.id, name="Orin Moss", role="Signal Operator", profile="A fictional operator monitoring the relay test patterns.", stated_account="He says he observed the output change but did not cause it."))
        db.session.add(CaseSolution(case_id=case.id, culprit="Mira Vale", key_evidence=[evidence.id], event_order=["22:41", "22:48"], scoring={"culprit": 40, "evidence": 15}))
        db.session.commit()
        print("Seeded The Vanishing Signal.")
