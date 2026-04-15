import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Document, Envelope, FieldValue, Recipient, SignatureField

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/sign/{token}", response_class=HTMLResponse)
def signing_page(token: str, request: Request, db: Session = Depends(get_db)):
    recipient = db.query(Recipient).filter(Recipient.token == token).first()
    if not recipient:
        raise HTTPException(status_code=404, detail="Invalid signing link")

    env = db.query(Envelope).filter(Envelope.id == recipient.envelope_id).first()

    # Voided
    if env.status == "voided":
        return templates.TemplateResponse("sign/voided.html", {"request": request, "env": env, "recipient": recipient})

    # Already signed
    if recipient.status == "signed":
        return templates.TemplateResponse("sign/complete.html", {"request": request, "env": env, "recipient": recipient})

    # Signing order: check if lower-order recipients have signed
    pending_before = (
        db.query(Recipient)
        .filter(
            Recipient.envelope_id == recipient.envelope_id,
            Recipient.signing_order < recipient.signing_order,
            Recipient.status == "pending",
        )
        .count()
    )
    if pending_before > 0:
        total_before = (
            db.query(Recipient)
            .filter(
                Recipient.envelope_id == recipient.envelope_id,
                Recipient.signing_order < recipient.signing_order,
            )
            .count()
        )
        signed_before = total_before - pending_before
        return templates.TemplateResponse(
            "sign/waiting.html",
            {
                "request": request,
                "env": env,
                "recipient": recipient,
                "signed_before": signed_before,
                "total_before": total_before,
            },
        )

    # Not yet sent
    if env.status == "draft":
        return templates.TemplateResponse(
            "sign/waiting.html",
            {"request": request, "env": env, "recipient": recipient, "signed_before": 0, "total_before": 0},
        )

    # Ready to sign
    doc = db.query(Document).filter(Document.envelope_id == recipient.envelope_id).first()
    all_fields = db.query(SignatureField).filter(SignatureField.document_id == doc.id).all()

    # Get all recipients for the envelope (for display context)
    all_recipients = db.query(Recipient).filter(Recipient.envelope_id == recipient.envelope_id).all()
    recipients_map = {r.id: {"name": r.name, "color_index": i} for i, r in enumerate(all_recipients)}

    fields_json = json.dumps([
        {
            "id": f.id,
            "recipient_id": f.recipient_id,
            "field_type": f.field_type,
            "page": f.page,
            "x": f.x,
            "y": f.y,
            "width": f.width,
            "height": f.height,
            "required": f.required,
            "label": f.label,
            "is_mine": f.recipient_id == recipient.id,
        }
        for f in all_fields
    ])

    return templates.TemplateResponse(
        "sign/sign.html",
        {
            "request": request,
            "env": env,
            "recipient": recipient,
            "doc": doc,
            "fields_json": fields_json,
            "recipients_map": json.dumps(recipients_map),
            "token": token,
        },
    )


@router.post("/sign/{token}")
async def submit_signing(token: str, request: Request, db: Session = Depends(get_db)):
    recipient = db.query(Recipient).filter(Recipient.token == token).first()
    if not recipient:
        raise HTTPException(status_code=404, detail="Invalid signing link")

    env = db.query(Envelope).filter(Envelope.id == recipient.envelope_id).first()
    if env.status == "voided":
        raise HTTPException(status_code=400, detail="Envelope has been voided")
    if recipient.status == "signed":
        raise HTTPException(status_code=400, detail="Already signed")

    data = await request.json()  # { "field_id": "value", ... }

    doc = db.query(Document).filter(Document.envelope_id == recipient.envelope_id).first()
    my_fields = (
        db.query(SignatureField)
        .filter(
            SignatureField.document_id == doc.id,
            SignatureField.recipient_id == recipient.id,
        )
        .all()
    )

    # Validate required fields
    for field in my_fields:
        if field.required and str(field.id) not in data:
            raise HTTPException(
                status_code=400, detail=f"Required field '{field.label or field.field_type}' is missing"
            )

    # Persist field values
    ip = request.client.host if request.client else None
    now = datetime.utcnow()
    for field in my_fields:
        value = data.get(str(field.id))
        if value is None:
            continue
        # Upsert
        existing = (
            db.query(FieldValue)
            .filter(FieldValue.field_id == field.id, FieldValue.recipient_id == recipient.id)
            .first()
        )
        if existing:
            existing.value = value
            existing.signed_at = now
        else:
            fv = FieldValue(
                field_id=field.id,
                recipient_id=recipient.id,
                value=value,
                signed_at=now,
                ip_address=ip,
            )
            db.add(fv)

    # Mark recipient as signed
    recipient.status = "signed"
    recipient.signed_at = now

    # Check if all recipients have signed → complete envelope
    all_recipients = db.query(Recipient).filter(Recipient.envelope_id == recipient.envelope_id).all()
    if all(r.status == "signed" or r.id == recipient.id for r in all_recipients):
        env.status = "completed"

    db.commit()
    return {"status": "ok", "redirect": f"/sign/{token}/complete"}


@router.get("/sign/{token}/complete", response_class=HTMLResponse)
def signing_complete(token: str, request: Request, db: Session = Depends(get_db)):
    recipient = db.query(Recipient).filter(Recipient.token == token).first()
    if not recipient:
        raise HTTPException(status_code=404, detail="Invalid signing link")
    env = db.query(Envelope).filter(Envelope.id == recipient.envelope_id).first()
    all_recipients = db.query(Recipient).filter(Recipient.envelope_id == recipient.envelope_id).all()
    remaining = sum(1 for r in all_recipients if r.status == "pending")
    return templates.TemplateResponse(
        "sign/complete.html",
        {
            "request": request,
            "env": env,
            "recipient": recipient,
            "remaining": remaining,
        },
    )
