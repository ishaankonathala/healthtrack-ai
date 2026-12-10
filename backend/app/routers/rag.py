from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import SymptomLog
from backend.app.rag.chains import (
    RAGAuthError,
    RAGProviderError,
    RAGQuotaError,
    RAGTimeoutError,
    answer_health_question,
)
from backend.app.schemas import RAGAskRequest, RAGAskResponse

router = APIRouter(prefix="/rag", tags=["rag"])


def _patient_symptom_context(db: Session, patient_id: str) -> str:
    """Load exact patient-scoped aggregates and recent symptom details."""
    total, highest_severity = db.execute(
        select(func.count(SymptomLog.id), func.max(SymptomLog.severity)).where(
            SymptomLog.patient_id == patient_id
        )
    ).one()
    if total == 0:
        return ""

    recurring_descriptions = db.execute(
        select(SymptomLog.symptom_description, func.count(SymptomLog.id).label("entry_count"))
        .where(SymptomLog.patient_id == patient_id)
        .group_by(SymptomLog.symptom_description)
        .order_by(desc("entry_count"), SymptomLog.symptom_description)
        .limit(20)
    ).all()
    records = db.scalars(
        select(SymptomLog)
        .where(SymptomLog.patient_id == patient_id)
        .order_by(SymptomLog.timestamp.desc(), SymptomLog.id.desc())
        .limit(20)
    ).all()
    lines = [
        f"All-record summary: {total} symptom entries; highest recorded severity {highest_severity}/10.",
        "Most frequently repeated exact symptom descriptions across all entries:",
    ]
    lines.extend(f"- {description}: {count} entries" for description, count in recurring_descriptions)
    lines.append("Details for the 20 most recent entries:")
    for record in records:
        timestamp = record.timestamp.isoformat()
        category = f"; category: {record.category}" if record.category else ""
        line = (
            f"- Recorded {timestamp}: {record.symptom_description}; "
            f"severity {record.severity}/10{category}"
        )
        if record.notes:
            line += f"; patient note: {record.notes}"
        if record.possible_triggers:
            line += f"; patient-suggested possible trigger (unverified): {record.possible_triggers}"
        lines.append(line)
    return "\n".join(lines)


@router.post("/ask", response_model=RAGAskResponse)
def ask_health_assistant(
    payload: RAGAskRequest,
    db: Session = Depends(get_db),
) -> RAGAskResponse:
    """Answer from curated MedlinePlus docs and, when selected, patient symptom records."""
    try:
        if payload.patient_id is None:
            return answer_health_question(question=payload.question)
        patient_context = _patient_symptom_context(db, payload.patient_id)
        return answer_health_question(
            question=payload.question,
            patient_id=payload.patient_id,
            patient_context=patient_context,
        )
    except RAGQuotaError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except RAGAuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except RAGTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(exc),
        ) from exc
    except RAGProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
