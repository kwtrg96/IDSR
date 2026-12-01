"""record_signoff(): the human decision node (CONTRACTS.md section 11).

A reviewer approves or rejects the draft bulletin. Nothing is final until a
person approves: bulletin_final.md is written only on approval. Every decision,
approve or reject, is saved to signoff.json.

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from src.schemas import Signoff, check_signoff

DRAFT_STATUS = "DRAFT: awaiting human sign-off"


def record_signoff(out_dir: Path, reviewer: str, approved: bool, comment: str = "",
                   now: datetime | None = None) -> Signoff:
    out_dir = Path(out_dir)
    facts = json.loads((out_dir / "bulletin_facts.json").read_text())
    guard = json.loads((out_dir / "guard_result.json").read_text())
    if approved and not guard["passed"] and not comment.strip():
        raise ValueError("The draft failed the guard: explain in the comment why you approve it.")

    record = Signoff(
        epi_year=facts["epi_year"], epi_week=facts["epi_week"], approved=approved,
        reviewer=reviewer.strip(), timestamp=(now or datetime.now()).isoformat(timespec="seconds"),
        comment=comment.strip(), guard_passed=guard["passed"])
    check_signoff(record)  # reviewer named; a rejection needs a comment

    (out_dir / "signoff.json").write_text(json.dumps(asdict(record), indent=2))
    final = out_dir / "bulletin_final.md"
    if approved:
        draft = (out_dir / "bulletin_draft.md").read_text()
        status = f"APPROVED by {record.reviewer} on {record.timestamp}"
        final.write_text(draft.replace(DRAFT_STATUS, status))
    elif final.exists():
        final.unlink()  # a rejected bulletin must not stay final
    return record
