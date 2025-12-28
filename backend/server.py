from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException, Depends, Request, Response as FastAPIResponse, Header
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import shutil
import assemblyai as aai
from docx import Document
from docx.shared import Pt, RGBColor
from fpdf import FPDF
import tempfile
import secrets

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create uploads directory
UPLOADS_DIR = ROOT_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

# AssemblyAI configuration
aai.settings.api_key = os.environ.get('ASSEMBLYAI_API_KEY')

# Allowed email domain for team access
ALLOWED_EMAIL_DOMAIN = "eliteediting.com"

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Mount uploads directory for serving media files with proper headers
class StaticFilesWithHeaders(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
        response.headers["Cross-Origin-Embedder-Policy"] = "unsafe-none"
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Accept-Ranges"] = "bytes"
        return response

# Mount uploads at /api/uploads so it's accessible through the backend
app.mount("/api/uploads", StaticFilesWithHeaders(directory=str(UPLOADS_DIR)), name="uploads")

# ============ Models ============

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: str
    name: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserSession(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    session_token: str
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class EmailLoginRequest(BaseModel):
    email: EmailStr

class LoginResponse(BaseModel):
    user: dict
    session_token: str

class TranscriptionSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str
    speaker: Optional[str] = None
    words: Optional[List[dict]] = None

class Transcription(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    filename: str
    file_path: str
    file_url: Optional[str] = None
    duration: float
    language: str
    full_text: Optional[str] = None
    segments: List[TranscriptionSegment]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Annotation(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    transcription_id: str
    user_id: str
    segment_id: int
    text: str
    start_offset: int
    end_offset: int
    annotation_type: str = "highlight"
    color: str = "#fbbf24"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AnnotationCreate(BaseModel):
    transcription_id: str
    segment_id: int
    text: str
    start_offset: int
    end_offset: int
    annotation_type: Optional[str] = "highlight"
    color: Optional[str] = "#fbbf24"

class Note(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    transcription_id: str
    user_id: str
    content: str
    timestamp: Optional[float] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class NoteCreate(BaseModel):
    transcription_id: str
    content: str
    timestamp: Optional[float] = None

class SpeakerUpdate(BaseModel):
    segment_id: int
    speaker: str

class BulkSpeakerUpdate(BaseModel):
    old_speaker: str
    new_speaker: str

class TranscriptionUpdate(BaseModel):
    segments: List[TranscriptionSegment]

# ============ Auth Helpers ============

def validate_email_domain(email: str) -> bool:
    """Check if email belongs to allowed domain"""
    return email.lower().endswith(f"@{ALLOWED_EMAIL_DOMAIN}")

def get_name_from_email(email: str) -> str:
    """Extract name from email address"""
    local_part = email.split('@')[0]
    # Convert john.doe to John Doe
    name_parts = local_part.replace('.', ' ').replace('_', ' ').replace('-', ' ').split()
    return ' '.join(part.capitalize() for part in name_parts)

async def get_current_user(request: Request, authorization: Optional[str] = Header(None)):
    """Get current user from session_token in cookies or Authorization header"""
    session_token = None

    # Check cookie first
    session_token = request.cookies.get("session_token")

    # Fallback to Authorization header
    if not session_token and authorization:
        if authorization.startswith("Bearer "):
            session_token = authorization.replace("Bearer ", "")

    if not session_token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    # Find session
    session = await db.user_sessions.find_one({"session_token": session_token}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")

    # Check expiry
    expires_at = session['expires_at']
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)

    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Session expired")

    # Get user
    user = await db.users.find_one({"id": session['user_id']}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user

# ============ Auth Routes ============

@api_router.get("/")
async def root():
    return {"message": "Transcribe Tool API"}

@api_router.post("/auth/login", response_model=LoginResponse)
async def email_login(login_req: EmailLoginRequest, response: FastAPIResponse):
    """Login with email - restricted to eliteediting.com domain"""
    email = login_req.email.lower().strip()
    
    # Validate email domain
    if not validate_email_domain(email):
        raise HTTPException(
            status_code=403, 
            detail=f"Access restricted to @{ALLOWED_EMAIL_DOMAIN} email addresses"
        )
    
    # Check if user exists, if not create
    existing_user = await db.users.find_one({"email": email}, {"_id": 0})
    
    if not existing_user:
        # Create new user
        user = User(
            email=email,
            name=get_name_from_email(email)
        )
        doc = user.model_dump()
        doc['created_at'] = doc['created_at'].isoformat()
        await db.users.insert_one(doc)
        user_dict = user.model_dump()
    else:
        user_dict = existing_user
    
    # Generate session token
    session_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=30)  # 30 day session
    
    session = UserSession(
        user_id=user_dict['id'],
        session_token=session_token,
        expires_at=expires_at
    )
    
    session_doc = session.model_dump()
    session_doc['expires_at'] = session_doc['expires_at'].isoformat()
    session_doc['created_at'] = session_doc['created_at'].isoformat()
    await db.user_sessions.insert_one(session_doc)
    
    # Set httpOnly cookie
    response.set_cookie(
        key="session_token",
        value=session_token,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=30 * 24 * 60 * 60,  # 30 days
        path="/"
    )
    
    logging.info(f"User logged in: {email}")
    
    return LoginResponse(
        user={
            "id": user_dict['id'],
            "email": user_dict['email'],
            "name": user_dict['name']
        },
        session_token=session_token
    )

@api_router.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return {
        "id": current_user['id'],
        "email": current_user['email'],
        "name": current_user['name']
    }

@api_router.post("/auth/logout")
async def logout(response: FastAPIResponse, current_user: dict = Depends(get_current_user), request: Request = None, authorization: Optional[str] = Header(None)):
    """Logout user by deleting session and clearing cookie"""
    session_token = None

    session_token = request.cookies.get("session_token")

    if not session_token and authorization:
        if authorization.startswith("Bearer "):
            session_token = authorization.replace("Bearer ", "")

    if session_token:
        await db.user_sessions.delete_one({"session_token": session_token})

    response.delete_cookie(key="session_token", path="/")

    return {"message": "Logged out successfully"}

# ============ Transcription Routes ============

@api_router.post("/transcriptions/upload")
async def upload_file(file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    # Validate file type
    allowed_extensions = [".mp4", ".mp3", ".m4a", ".aiff", ".wav", ".aif", ".flac", ".ogg"]
    file_ext = Path(file.filename).suffix.lower()

    if file_ext not in allowed_extensions:
        raise HTTPException(status_code=400, detail=f"File type {file_ext} not supported")

    # Save file
    file_id = str(uuid.uuid4())
    file_path = UPLOADS_DIR / f"{file_id}{file_ext}"

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Transcribe with AssemblyAI
    try:
        logging.info(f"Starting AssemblyAI transcription for {file.filename}")

        config = aai.TranscriptionConfig(
            speaker_labels=True,
            language_code="en"
        )

        transcriber = aai.Transcriber()
        transcript = transcriber.transcribe(str(file_path), config=config)

        if transcript.status == aai.TranscriptStatus.error:
            logging.error(f"Transcription failed: {transcript.error}")
            raise HTTPException(status_code=500, detail=f"Transcription failed: {transcript.error}")

        logging.info(f"Transcription completed successfully")

        # Extract speaker-labeled utterances
        segments = []
        if transcript.utterances:
            for i, utterance in enumerate(transcript.utterances):
                speaker_label = utterance.speaker
                speaker_num = ord(speaker_label) - ord('A') + 1

                utterance_words = []
                if transcript.words:
                    utterance_start_ms = utterance.start
                    utterance_end_ms = utterance.end

                    for word in transcript.words:
                        if word.start >= utterance_start_ms and word.end <= utterance_end_ms:
                            utterance_words.append({
                                'text': word.text,
                                'start': word.start / 1000.0,
                                'end': word.end / 1000.0
                            })

                segments.append(TranscriptionSegment(
                    id=i,
                    start=utterance.start / 1000.0,
                    end=utterance.end / 1000.0,
                    text=utterance.text.strip(),
                    speaker=f"Speaker {speaker_num}",
                    words=utterance_words if utterance_words else None
                ))
        else:
            for i, word in enumerate(transcript.words or []):
                segments.append(TranscriptionSegment(
                    id=i,
                    start=word.start / 1000.0,
                    end=word.end / 1000.0,
                    text=word.text,
                    speaker="Speaker 1",
                    words=[{
                        'text': word.text,
                        'start': word.start / 1000.0,
                        'end': word.end / 1000.0
                    }]
                ))

        if segments and len(segments) > 0:
            duration = segments[-1].end
        else:
            duration = transcript.audio_duration / 1000.0 if transcript.audio_duration else 0.0

        logging.info(f"Calculated duration: {duration:.2f} seconds")

        language_code = 'en'
        if hasattr(transcript, 'language_code') and transcript.language_code:
            language_code = transcript.language_code

        file_url = f"/api/uploads/{file_id}{file_ext}"
        transcription = Transcription(
            user_id=current_user['id'],
            filename=file.filename,
            file_path=str(file_path),
            file_url=file_url,
            duration=duration,
            language=language_code,
            full_text=transcript.text,
            segments=[seg.model_dump() for seg in segments]
        )

        doc = transcription.model_dump()
        doc['created_at'] = doc['created_at'].isoformat()
        doc['uploaded_by'] = current_user['name']  # Track who uploaded
        await db.transcriptions.insert_one(doc)

        logging.info(f"Transcription saved with {len(segments)} segments by {current_user['name']}")

        return {"transcription_id": transcription.id, "message": "File uploaded and transcribed successfully"}

    except Exception as e:
        if file_path.exists():
            file_path.unlink()
        logging.error(f"Transcription error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

@api_router.get("/transcriptions", response_model=List[Transcription])
async def get_transcriptions(current_user: dict = Depends(get_current_user)):
    # Return ALL transcriptions for shared library access
    transcriptions = await db.transcriptions.find(
        {},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)

    for t in transcriptions:
        if isinstance(t['created_at'], str):
            t['created_at'] = datetime.fromisoformat(t['created_at'])

        if 'segments' not in t:
            text = t.get('transcript', t.get('full_text', ''))
            t['segments'] = [{
                'id': 0,
                'start': 0.0,
                'end': t.get('duration', 0.0),
                'text': text,
                'speaker': 'Speaker',
                'words': []
            }]

        if 'file_url' not in t:
            t['file_url'] = None
        if 'full_text' not in t:
            t['full_text'] = t.get('transcript', '')

    return transcriptions

@api_router.get("/transcriptions/{transcription_id}", response_model=Transcription)
async def get_transcription(transcription_id: str, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    if isinstance(transcription['created_at'], str):
        transcription['created_at'] = datetime.fromisoformat(transcription['created_at'])

    return transcription

@api_router.put("/transcriptions/{transcription_id}/speaker")
async def update_speaker(transcription_id: str, update: SpeakerUpdate, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    segments = transcription['segments']
    for seg in segments:
        if seg['id'] == update.segment_id:
            seg['speaker'] = update.speaker
            break

    await db.transcriptions.update_one(
        {"id": transcription_id},
        {"$set": {"segments": segments}}
    )

    return {"message": "Speaker updated successfully"}

@api_router.put("/transcriptions/{transcription_id}/speaker/bulk")
async def bulk_update_speaker(transcription_id: str, update: BulkSpeakerUpdate, current_user: dict = Depends(get_current_user)):
    """Update all instances of a speaker name to a new name"""
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    segments = transcription['segments']
    updated_count = 0
    for seg in segments:
        if seg['speaker'] == update.old_speaker:
            seg['speaker'] = update.new_speaker
            updated_count += 1

    await db.transcriptions.update_one(
        {"id": transcription_id},
        {"$set": {"segments": segments}}
    )

    logging.info(f"Bulk updated {updated_count} segments from '{update.old_speaker}' to '{update.new_speaker}'")

    return {"message": f"Updated {updated_count} segments", "updated_count": updated_count}

@api_router.get("/transcriptions/{transcription_id}/speakers")
async def get_speakers(transcription_id: str, current_user: dict = Depends(get_current_user)):
    """Get list of unique speakers in a transcription"""
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    speakers = {}
    for seg in transcription['segments']:
        speaker = seg['speaker']
        if speaker not in speakers:
            speakers[speaker] = 0
        speakers[speaker] += 1

    return {"speakers": [{"name": k, "count": v} for k, v in speakers.items()]}

@api_router.put("/transcriptions/{transcription_id}")
async def update_transcription(transcription_id: str, update: TranscriptionUpdate, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    segments_dict = [seg.model_dump() if hasattr(seg, 'model_dump') else seg for seg in update.segments]

    await db.transcriptions.update_one(
        {"id": transcription_id},
        {"$set": {"segments": segments_dict}}
    )

    return {"message": "Transcription updated successfully"}

@api_router.delete("/transcriptions/{transcription_id}")
async def delete_transcription(transcription_id: str, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    file_path = Path(transcription['file_path'])
    if file_path.exists():
        file_path.unlink()

    await db.transcriptions.delete_one({"id": transcription_id})
    await db.annotations.delete_many({"transcription_id": transcription_id})
    await db.notes.delete_many({"transcription_id": transcription_id})

    return {"message": "Transcription deleted successfully"}

# ============ Download Routes ============

@api_router.get("/transcriptions/{transcription_id}/download/txt")
async def download_txt(transcription_id: str, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    content = f"{transcription['filename']}\n"
    content += f"Duration: {transcription['duration']:.2f} seconds\n"
    content += f"Date: {transcription['created_at']}\n"
    content += "=" * 60 + "\n\n"

    for segment in transcription['segments']:
        mins = int(segment['start'] // 60)
        secs = int(segment['start'] % 60)
        timestamp = f"[{mins:02d}:{secs:02d}]"
        content += f"{timestamp} {segment['speaker']}:\n{segment['text']}\n\n"

    filename = transcription['filename'].rsplit('.', 1)[0] + '.txt'
    return Response(
        content=content,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition"
        }
    )

@api_router.get("/transcriptions/{transcription_id}/download/docx")
async def download_docx(transcription_id: str, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    doc = Document()
    title = doc.add_heading(transcription['filename'], 0)

    doc.add_paragraph(f"Duration: {transcription['duration']:.2f} seconds")
    doc.add_paragraph(f"Date: {transcription['created_at']}")
    doc.add_paragraph("")

    for segment in transcription['segments']:
        mins = int(segment['start'] // 60)
        secs = int(segment['start'] % 60)
        timestamp = f"[{mins:02d}:{secs:02d}]"

        p = doc.add_paragraph()
        speaker_run = p.add_run(f"{timestamp} {segment['speaker']}: ")
        speaker_run.bold = True
        speaker_run.font.color.rgb = RGBColor(79, 70, 229)

        p.add_run(segment['text'])
        doc.add_paragraph("")

    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.docx')
    doc.save(temp_file.name)
    temp_file.close()

    filename = transcription['filename'].rsplit('.', 1)[0] + '.docx'

    return FileResponse(
        path=temp_file.name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=filename,
        background=lambda: os.unlink(temp_file.name)
    )

@api_router.get("/transcriptions/{transcription_id}/download/pdf")
async def download_pdf(transcription_id: str, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )

    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")

    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(20, 15, 20)
    pdf.set_auto_page_break(auto=True, margin=15)

    pdf.set_font("Arial", "B", 14)
    title = transcription['filename'][:60]
    pdf.cell(0, 10, title, ln=True)
    pdf.ln(2)

    pdf.set_font("Arial", "", 9)
    pdf.cell(0, 6, f"Duration: {transcription['duration']:.2f} seconds", ln=True)
    pdf.cell(0, 6, f"Date: {str(transcription['created_at'])[:19]}", ln=True)
    pdf.ln(5)

    pdf.set_font("Arial", "", 9)
    for segment in transcription['segments']:
        mins = int(segment['start'] // 60)
        secs = int(segment['start'] % 60)
        timestamp = f"[{mins:02d}:{secs:02d}]"

        pdf.set_font("Arial", "B", 9)
        pdf.set_text_color(79, 70, 229)
        speaker_text = f"{timestamp} {segment['speaker']}:"
        pdf.cell(0, 5, speaker_text, ln=True)

        pdf.set_font("Arial", "", 9)
        pdf.set_text_color(0, 0, 0)

        try:
            text = segment['text'].replace('\u2019', "'").replace('\u2018', "'")
            text = text.replace('\u201c', '"').replace('\u201d', '"')
            text = text.encode('latin-1', 'replace').decode('latin-1')
            pdf.multi_cell(0, 5, text)
        except Exception as e:
            logging.error(f"Error adding segment text: {e}")
            pdf.multi_cell(0, 5, "[Text encoding error]")

        pdf.ln(2)

    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf')
    try:
        pdf.output(temp_file.name)
    except Exception as e:
        logging.error(f"PDF generation error: {e}")
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")
    temp_file.close()

    filename = transcription['filename'].rsplit('.', 1)[0] + '.pdf'

    return FileResponse(
        path=temp_file.name,
        media_type="application/pdf",
        filename=filename,
        background=lambda: os.unlink(temp_file.name)
    )

# ============ Annotation Routes ============

@api_router.post("/annotations", response_model=Annotation)
async def create_annotation(annotation_input: AnnotationCreate, current_user: dict = Depends(get_current_user)):
    annotation = Annotation(
        transcription_id=annotation_input.transcription_id,
        user_id=current_user['id'],
        segment_id=annotation_input.segment_id,
        text=annotation_input.text,
        start_offset=annotation_input.start_offset,
        end_offset=annotation_input.end_offset,
        annotation_type=annotation_input.annotation_type or "highlight",
        color=annotation_input.color or "#fbbf24"
    )

    doc = annotation.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    await db.annotations.insert_one(doc)

    return annotation

@api_router.get("/annotations/{transcription_id}", response_model=List[Annotation])
async def get_annotations(transcription_id: str, current_user: dict = Depends(get_current_user)):
    annotations = await db.annotations.find(
        {"transcription_id": transcription_id},
        {"_id": 0}
    ).to_list(1000)

    for a in annotations:
        if isinstance(a['created_at'], str):
            a['created_at'] = datetime.fromisoformat(a['created_at'])

    return annotations

@api_router.delete("/annotations/{annotation_id}")
async def delete_annotation(annotation_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.annotations.delete_one({"id": annotation_id})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Annotation not found")

    return {"message": "Annotation deleted successfully"}

# ============ Note Routes ============

@api_router.post("/notes", response_model=Note)
async def create_note(note_input: NoteCreate, current_user: dict = Depends(get_current_user)):
    note = Note(
        transcription_id=note_input.transcription_id,
        user_id=current_user['id'],
        content=note_input.content,
        timestamp=note_input.timestamp
    )

    doc = note.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    doc['updated_at'] = doc['updated_at'].isoformat()
    await db.notes.insert_one(doc)

    return note

@api_router.get("/notes/{transcription_id}", response_model=List[Note])
async def get_notes(transcription_id: str, current_user: dict = Depends(get_current_user)):
    notes = await db.notes.find(
        {"transcription_id": transcription_id},
        {"_id": 0}
    ).sort("created_at", 1).to_list(1000)

    for n in notes:
        if isinstance(n['created_at'], str):
            n['created_at'] = datetime.fromisoformat(n['created_at'])
        if isinstance(n['updated_at'], str):
            n['updated_at'] = datetime.fromisoformat(n['updated_at'])

    return notes

@api_router.put("/notes/{note_id}", response_model=Note)
async def update_note(note_id: str, note_update: NoteCreate, current_user: dict = Depends(get_current_user)):
    note = await db.notes.find_one({"id": note_id}, {"_id": 0})

    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    await db.notes.update_one(
        {"id": note_id},
        {"$set": {
            "content": note_update.content,
            "timestamp": note_update.timestamp,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )

    updated_note = await db.notes.find_one({"id": note_id}, {"_id": 0})
    if isinstance(updated_note['created_at'], str):
        updated_note['created_at'] = datetime.fromisoformat(updated_note['created_at'])
    if isinstance(updated_note['updated_at'], str):
        updated_note['updated_at'] = datetime.fromisoformat(updated_note['updated_at'])

    return updated_note

@api_router.delete("/notes/{note_id}")
async def delete_note(note_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.notes.delete_one({"id": note_id})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Note not found")

    return {"message": "Note deleted successfully"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
