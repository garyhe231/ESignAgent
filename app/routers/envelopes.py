import json
import os
import secrets
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Document, Envelope, FieldValue, Recipient, SignatureField
from app.services import pdf_service

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


# ── HTML routes ──────────────────────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    envelopes = db.query(Envelope).order_by(Envelope.created_at.desc()).all()
    # Attach recipient counts
    env_data = []
    for env in envelopes:
        count = db.query(Recipient).filter(Recipient.envelope_id == env.id).count()
        env_data.append({"envelope": env, "recipient_count": count})
    return templates.TemplateResponse("dashboard.html", {"request": request, "env_data": env_data})


@router.get("/envelopes/new", response_class=HTMLResponse)
def new_envelope_form(request: Request):
    return templates.TemplateResponse("envelopes/new.html", {"request": request})


@router.post("/envelopes")
async def create_envelope(
    request: Request,
    title: str = Form(...),
    message: str = Form(""),
    recipients_json: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    # Parse recipients
    try:
        recipients_data = json.loads(recipients_json)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid recipients JSON")

    if not recipients_data:
        raise HTTPException(status_code=400, detail="At least one recipient required")

    # Create envelope
    env = Envelope(title=title, message=message, status="draft")
    db.add(env)
    db.flush()  # get env.id

    # Save uploaded PDF
    env_upload_dir = os.path.join(settings.UPLOAD_DIR, str(env.id))
    os.makedirs(env_upload_dir, exist_ok=True)
    pdf_filename = f"{env.id}.pdf"
    pdf_path = os.path.join(env_upload_dir, pdf_filename)

    contents = await file.read()
    with open(pdf_path, "wb") as f:
        f.write(contents)

    # Render pages
    pages_dir = os.path.join(env_upload_dir, "pages")
    _, page_count = pdf_service.render_pages(pdf_path, pages_dir, settings.RENDER_ZOOM)

    # Create document record
    doc = Document(
        envelope_id=env.id,
        filename=pdf_filename,
        original_filename=file.filename,
        page_count=page_count,
    )
    db.add(doc)

    # Create recipients
    for r in recipients_data:
        recipient = Recipient(
            envelope_id=env.id,
            name=r.get("name", ""),
            email=r.get("email", ""),
            signing_order=int(r.get("signing_order", 1)),
            token=secrets.token_urlsafe(32),
        )
        db.add(recipient)

    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/envelopes/{env.id}", status_code=303)


@router.get("/envelopes/{envelope_id}", response_class=HTMLResponse)
def envelope_detail(envelope_id: int, request: Request, db: Session = Depends(get_db)):
    env = db.query(Envelope).filter(Envelope.id == envelope_id).first()
    if not env:
        raise HTTPException(status_code=404, detail="Envelope not found")
    recipients = (
        db.query(Recipient)
        .filter(Recipient.envelope_id == envelope_id)
        .order_by(Recipient.signing_order)
        .all()
    )
    doc = db.query(Document).filter(Document.envelope_id == envelope_id).first()
    base_url = str(request.base_url).rstrip("/")
    return templates.TemplateResponse(
        "envelopes/detail.html",
        {
            "request": request,
            "env": env,
            "recipients": recipients,
            "doc": doc,
            "base_url": base_url,
        },
    )


@router.get("/envelopes/{envelope_id}/prepare", response_class=HTMLResponse)
def prepare_fields(envelope_id: int, request: Request, db: Session = Depends(get_db)):
    env = db.query(Envelope).filter(Envelope.id == envelope_id).first()
    if not env:
        raise HTTPException(status_code=404, detail="Envelope not found")
    if env.status not in ("draft", "sent"):
        raise HTTPException(status_code=400, detail="Cannot edit fields after signing has completed")
    doc = db.query(Document).filter(Document.envelope_id == envelope_id).first()
    recipients = (
        db.query(Recipient)
        .filter(Recipient.envelope_id == envelope_id)
        .order_by(Recipient.signing_order)
        .all()
    )
    recipients_json = json.dumps(
        [{"id": r.id, "name": r.name, "email": r.email} for r in recipients]
    )
    return templates.TemplateResponse(
        "envelopes/prepare.html",
        {
            "request": request,
            "env": env,
            "doc": doc,
            "recipients_json": recipients_json,
            "page_count": doc.page_count if doc else 0,
        },
    )


@router.get("/envelopes/{envelope_id}/download")
def download_signed(envelope_id: int, db: Session = Depends(get_db)):
    env = db.query(Envelope).filter(Envelope.id == envelope_id).first()
    if not env:
        raise HTTPException(status_code=404, detail="Envelope not found")
    if env.status != "completed":
        raise HTTPException(status_code=400, detail="Envelope is not yet completed")

    output_path = os.path.join(settings.OUTPUT_DIR, f"{envelope_id}_signed.pdf")
    if not os.path.exists(output_path):
        # Build the signed PDF on first download request
        _build_signed_pdf(envelope_id, db, output_path)

    return FileResponse(
        output_path,
        media_type="application/pdf",
        filename=f"signed_{envelope_id}.pdf",
    )


# ── API routes ───────────────────────────────────────────────────────────────

@router.get("/api/envelopes/{envelope_id}/fields")
def get_fields(envelope_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.envelope_id == envelope_id).first()
    if not doc:
        return JSONResponse(content=[])
    fields = db.query(SignatureField).filter(SignatureField.document_id == doc.id).all()
    return JSONResponse(content=[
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
        }
        for f in fields
    ])


@router.post("/api/envelopes/{envelope_id}/fields")
async def save_fields(envelope_id: int, request: Request, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.envelope_id == envelope_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    data = await request.json()
    fields_data: List[dict] = data.get("fields", [])

    # Delete existing fields
    db.query(SignatureField).filter(SignatureField.document_id == doc.id).delete()

    # Insert new fields
    for f in fields_data:
        sf = SignatureField(
            document_id=doc.id,
            recipient_id=int(f["recipient_id"]),
            field_type=f["field_type"],
            page=int(f["page"]),
            x=float(f["x"]),
            y=float(f["y"]),
            width=float(f["width"]),
            height=float(f["height"]),
            required=bool(f.get("required", True)),
            label=f.get("label"),
        )
        db.add(sf)

    db.commit()
    return JSONResponse(content={"status": "ok", "count": len(fields_data)})


@router.post("/api/envelopes/{envelope_id}/send")
def send_envelope(envelope_id: int, db: Session = Depends(get_db)):
    env = db.query(Envelope).filter(Envelope.id == envelope_id).first()
    if not env:
        raise HTTPException(status_code=404, detail="Envelope not found")
    if env.status != "draft":
        raise HTTPException(status_code=400, detail="Only draft envelopes can be sent")

    doc = db.query(Document).filter(Document.envelope_id == envelope_id).first()
    field_count = db.query(SignatureField).filter(SignatureField.document_id == doc.id).count() if doc else 0
    if field_count == 0:
        raise HTTPException(status_code=400, detail="Add at least one field before sending")

    env.status = "sent"
    env.sent_at = datetime.utcnow()
    db.commit()
    return JSONResponse(content={"status": "sent"})


@router.get("/api/envelopes/{envelope_id}/pages/{page_num}")
def get_page_image(envelope_id: int, page_num: int):
    img_path = os.path.join(settings.UPLOAD_DIR, str(envelope_id), "pages", f"page_{page_num}.png")
    if not os.path.exists(img_path):
        raise HTTPException(status_code=404, detail="Page not found")
    return FileResponse(img_path, media_type="image/png")


@router.post("/api/envelopes/{envelope_id}/void")
def void_envelope(envelope_id: int, db: Session = Depends(get_db)):
    env = db.query(Envelope).filter(Envelope.id == envelope_id).first()
    if not env:
        raise HTTPException(status_code=404, detail="Envelope not found")
    if env.status == "completed":
        raise HTTPException(status_code=400, detail="Cannot void a completed envelope")
    env.status = "voided"
    db.commit()
    return JSONResponse(content={"status": "voided"})


# ── Helpers ──────────────────────────────────────────────────────────────────

def _build_signed_pdf(envelope_id: int, db: Session, output_path: str) -> None:
    doc = db.query(Document).filter(Document.envelope_id == envelope_id).first()
    pdf_path = os.path.join(settings.UPLOAD_DIR, str(envelope_id), doc.filename)

    fields = db.query(SignatureField).filter(SignatureField.document_id == doc.id).all()
    fields_with_values = []
    for field in fields:
        fv = (
            db.query(FieldValue)
            .filter(FieldValue.field_id == field.id)
            .first()
        )
        if fv:
            fields_with_values.append({"field": field, "value": fv.value})

    os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
    pdf_service.embed_signatures(pdf_path, fields_with_values, output_path)
