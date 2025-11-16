from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException, Depends, Request, Response as FastAPIResponse, Header
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import shutil
import assemblyai as aai
from docx import Document
from docx.shared import Pt, RGBColor
from fpdf import FPDF
import tempfile
import httpx

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create uploads directory
UPLOADS_DIR = ROOT_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

# Emergent Auth configuration
EMERGENT_AUTH_URL = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"

# AssemblyAI configuration
aai.settings.api_key = os.environ.get('ASSEMBLYAI_API_KEY')

# Whisper model (lazy loaded)
whisper_model = None

def get_whisper_model():
    global whisper_model
    if whisper_model is None:
        logging.info("Loading Whisper model...")
        whisper_model = whisper.load_model("base")
        logging.info("Whisper model loaded")
    return whisper_model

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
    picture: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserSession(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    session_token: str
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SessionRequest(BaseModel):
    session_id: str

class SessionResponse(BaseModel):
    user: dict
    session_token: str

class TranscriptionSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str
    speaker: Optional[str] = None
    words: Optional[List[dict]] = None  # Add word-level timestamps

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
    annotation_type: str = "highlight"  # "highlight" or "strikethrough"
    color: str = "#fbbf24"  # yellow for highlights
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

class TranscriptionUpdate(BaseModel):
    segments: List[TranscriptionSegment]

# ============ Auth Helpers ============

async def get_current_user(request: Request, authorization: Optional[str] = Header(None)):
    """
    Get current user from session_token in cookies or Authorization header
    """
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

@api_router.post("/auth/session", response_model=SessionResponse)
async def create_session(session_req: SessionRequest, response: FastAPIResponse):
    """
    Exchange session_id for user data and create session_token
    """
    try:
        # Call Emergent Auth API to get user data
        async with httpx.AsyncClient() as client:
            auth_response = await client.get(
                EMERGENT_AUTH_URL,
                headers={"X-Session-ID": session_req.session_id},
                timeout=10.0
            )
            
            if auth_response.status_code != 200:
                raise HTTPException(status_code=401, detail="Invalid session ID")
            
            user_data = auth_response.json()
    
    except httpx.RequestError as e:
        logging.error(f"Error calling Emergent Auth: {e}")
        raise HTTPException(status_code=500, detail="Authentication service error")
    
    # Check if user exists, if not create
    existing_user = await db.users.find_one({"email": user_data['email']}, {"_id": 0})
    
    if not existing_user:
        # Create new user
        user = User(
            id=user_data['id'],
            email=user_data['email'],
            name=user_data['name'],
            picture=user_data.get('picture')
        )
        doc = user.model_dump()
        doc['created_at'] = doc['created_at'].isoformat()
        await db.users.insert_one(doc)
        user_dict = user.model_dump()
    else:
        # Update existing user to new OAuth schema (migrate from old username/password schema)
        update_data = {
            "name": user_data['name'],
            "picture": user_data.get('picture')
        }
        await db.users.update_one(
            {"email": user_data['email']},
            {"$set": update_data, "$unset": {"username": "", "hashed_password": ""}}
        )
        # Fetch updated user
        existing_user = await db.users.find_one({"email": user_data['email']}, {"_id": 0})
        user_dict = existing_user
    
    # Create session with 7 days expiry
    session_token = user_data['session_token']
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    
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
        max_age=7 * 24 * 60 * 60,  # 7 days
        path="/"
    )
    
    return SessionResponse(
        user={
            "id": user_dict['id'],
            "email": user_dict['email'],
            "name": user_dict['name'],
            "picture": user_dict.get('picture')
        },
        session_token=session_token
    )

@api_router.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return {
        "id": current_user['id'],
        "email": current_user['email'],
        "name": current_user['name'],
        "picture": current_user.get('picture')
    }

@api_router.post("/auth/logout")
async def logout(response: FastAPIResponse, current_user: dict = Depends(get_current_user), request: Request = None, authorization: Optional[str] = Header(None)):
    """
    Logout user by deleting session and clearing cookie
    """
    session_token = None
    
    # Check cookie first
    session_token = request.cookies.get("session_token")
    
    # Fallback to Authorization header
    if not session_token and authorization:
        if authorization.startswith("Bearer "):
            session_token = authorization.replace("Bearer ", "")
    
    if session_token:
        await db.user_sessions.delete_one({"session_token": session_token})
    
    # Clear cookie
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
    
    # Transcribe with AssemblyAI (with speaker diarization)
    try:
        logging.info(f"Starting AssemblyAI transcription for {file.filename}")
        
        # Configure transcription with speaker labels
        config = aai.TranscriptionConfig(
            speaker_labels=True,  # Enable speaker diarization
            language_code="en"
        )
        
        # Create transcriber and submit
        transcriber = aai.Transcriber()
        transcript = transcriber.transcribe(str(file_path), config=config)
        
        if transcript.status == aai.TranscriptStatus.error:
            logging.error(f"Transcription failed: {transcript.error}")
            raise HTTPException(status_code=500, detail=f"Transcription failed: {transcript.error}")
        
        logging.info(f"Transcription completed successfully")
        
        # Extract speaker-labeled utterances with word-level timestamps
        segments = []
        if transcript.utterances:
            # Create a word lookup by timestamp for efficient matching
            word_lookup = {}
            if transcript.words:
                for word in transcript.words:
                    word_time_ms = word.start
                    word_lookup[word_time_ms] = {
                        'text': word.text,
                        'start': word.start / 1000.0,
                        'end': word.end / 1000.0
                    }
            
            for i, utterance in enumerate(transcript.utterances):
                # Convert speaker labels (A, B, C) to Speaker 1, Speaker 2, Speaker 3
                speaker_label = utterance.speaker
                speaker_num = ord(speaker_label) - ord('A') + 1
                
                # Get words for this utterance
                utterance_words = []
                if transcript.words:
                    utterance_start_ms = utterance.start
                    utterance_end_ms = utterance.end
                    
                    for word in transcript.words:
                        # Check if word falls within utterance timespan
                        if (word.start >= utterance_start_ms and 
                            word.end <= utterance_end_ms):
                            utterance_words.append({
                                'text': word.text,
                                'start': word.start / 1000.0,
                                'end': word.end / 1000.0
                            })
                
                logging.info(f"Segment {i}: {len(utterance_words)} words")
                
                segments.append(TranscriptionSegment(
                    id=i,
                    start=utterance.start / 1000.0,
                    end=utterance.end / 1000.0,
                    text=utterance.text.strip(),
                    speaker=f"Speaker {speaker_num}",
                    words=utterance_words if utterance_words else None
                ))
        else:
            # Fallback if no utterances (shouldn't happen with speaker_labels=True)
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
        
        # Get duration from segments (more reliable than audio_duration)
        if segments and len(segments) > 0:
            # Use the end time of the last segment
            duration = segments[-1].end
        else:
            # Fallback to audio_duration if no segments
            duration = transcript.audio_duration / 1000.0 if transcript.audio_duration else 0.0
        
        logging.info(f"Calculated duration: {duration:.2f} seconds ({duration/60:.2f} minutes)")
        
        # Create transcription record
        language_code = 'en'  # Default to English
        if hasattr(transcript, 'language_code') and transcript.language_code:
            language_code = transcript.language_code
        
        # Create transcription record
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
        await db.transcriptions.insert_one(doc)
        
        logging.info(f"Transcription saved to database with {len(segments)} segments")
        
        return {"transcription_id": transcription.id, "message": "File uploaded and transcribed successfully"}
        
    except Exception as e:
        # Clean up file on error
        if file_path.exists():
            file_path.unlink()
        logging.error(f"Transcription error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

@api_router.get("/transcriptions", response_model=List[Transcription])
async def get_transcriptions(current_user: dict = Depends(get_current_user)):
    # Return ALL transcriptions for shared library access (not filtered by user_id)
    transcriptions = await db.transcriptions.find(
        {},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    for t in transcriptions:
        if isinstance(t['created_at'], str):
            t['created_at'] = datetime.fromisoformat(t['created_at'])
        
        # Handle old test data that doesn't have segments field
        if 'segments' not in t:
            # Create a basic segment from the old 'transcript' field
            text = t.get('transcript', t.get('full_text', ''))
            t['segments'] = [{
                'id': 0,
                'start': 0.0,
                'end': t.get('duration', 0.0),
                'text': text,
                'speaker': 'Speaker',
                'words': []
            }]
        
        # Ensure required fields exist
        if 'file_url' not in t:
            t['file_url'] = None
        if 'full_text' not in t:
            t['full_text'] = t.get('transcript', '')
    
    return transcriptions

@api_router.get("/transcriptions/{transcription_id}", response_model=Transcription)
async def get_transcription(transcription_id: str, current_user: dict = Depends(get_current_user)):
    # Allow any authenticated user to view any transcription (shared library)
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
    # Allow any authenticated user to update speakers (shared library)
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )
    
    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")
    
    # Update speaker in segment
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

@api_router.put("/transcriptions/{transcription_id}")
async def update_transcription(transcription_id: str, update: TranscriptionUpdate, current_user: dict = Depends(get_current_user)):
    # Allow any authenticated user to update transcription text (shared library)
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )
    
    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")
    
    # Update segments with new text
    segments_dict = [seg.model_dump() if hasattr(seg, 'model_dump') else seg for seg in update.segments]
    
    await db.transcriptions.update_one(
        {"id": transcription_id},
        {"$set": {"segments": segments_dict}}
    )
    
    return {"message": "Transcription updated successfully"}

@api_router.delete("/transcriptions/{transcription_id}")
async def delete_transcription(transcription_id: str, current_user: dict = Depends(get_current_user)):
    # Allow any authenticated user to delete any transcription (shared library)
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )
    
    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")
    
    # Delete file
    file_path = Path(transcription['file_path'])
    if file_path.exists():
        file_path.unlink()
    
    # Delete from database
    await db.transcriptions.delete_one({"id": transcription_id})
    await db.annotations.delete_many({"transcription_id": transcription_id})
    await db.notes.delete_many({"transcription_id": transcription_id})
    
    return {"message": "Transcription deleted successfully"}

# ============ Download Routes ============

@api_router.get("/transcriptions/{transcription_id}/download/txt")
async def download_txt(transcription_id: str, current_user: dict = Depends(get_current_user)):
    # Allow any authenticated user to download (shared library)
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )
    
    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")
    
    # Create text content
    content = f"{transcription['filename']}\n"
    content += f"Duration: {transcription['duration']:.2f} seconds\n"
    content += f"Date: {transcription['created_at']}\n"
    content += "=" * 60 + "\n\n"
    
    for segment in transcription['segments']:
        mins = int(segment['start'] // 60)
        secs = int(segment['start'] % 60)
        timestamp = f"[{mins:02d}:{secs:02d}]"
        content += f"{timestamp} {segment['speaker']}:\n{segment['text']}\n\n"
    
    # Return as downloadable file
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
    # Allow any authenticated user to download (shared library)
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )
    
    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")
    
    # Create Word document
    doc = Document()
    
    # Add title
    title = doc.add_heading(transcription['filename'], 0)
    
    # Add metadata
    doc.add_paragraph(f"Duration: {transcription['duration']:.2f} seconds")
    doc.add_paragraph(f"Date: {transcription['created_at']}")
    doc.add_paragraph("")
    
    # Add transcription
    for segment in transcription['segments']:
        mins = int(segment['start'] // 60)
        secs = int(segment['start'] % 60)
        timestamp = f"[{mins:02d}:{secs:02d}]"
        
        # Speaker and timestamp
        p = doc.add_paragraph()
        speaker_run = p.add_run(f"{timestamp} {segment['speaker']}: ")
        speaker_run.bold = True
        speaker_run.font.color.rgb = RGBColor(79, 70, 229)  # Indigo color
        
        # Text
        p.add_run(segment['text'])
        doc.add_paragraph("")
    
    # Save to temporary file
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
    # Allow any authenticated user to download (shared library)
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id},
        {"_id": 0}
    )
    
    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")
    
    # Create PDF with proper configuration
    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(20, 15, 20)  # left, top, right margins
    pdf.set_auto_page_break(auto=True, margin=15)
    
    # Add title
    pdf.set_font("Arial", "B", 14)
    # Use cell for title (shorter text)
    title = transcription['filename'][:60]  # Limit title length
    pdf.cell(0, 10, title, ln=True)
    pdf.ln(2)
    
    # Add metadata
    pdf.set_font("Arial", "", 9)
    pdf.cell(0, 6, f"Duration: {transcription['duration']:.2f} seconds", ln=True)
    pdf.cell(0, 6, f"Date: {str(transcription['created_at'])[:19]}", ln=True)
    pdf.ln(5)
    
    # Add transcription
    pdf.set_font("Arial", "", 9)
    for segment in transcription['segments']:
        mins = int(segment['start'] // 60)
        secs = int(segment['start'] % 60)
        timestamp = f"[{mins:02d}:{secs:02d}]"
        
        # Speaker and timestamp
        pdf.set_font("Arial", "B", 9)
        pdf.set_text_color(79, 70, 229)  # Indigo color
        speaker_text = f"{timestamp} {segment['speaker']}:"
        pdf.cell(0, 5, speaker_text, ln=True)
        
        # Text - clean and handle encoding
        pdf.set_font("Arial", "", 9)
        pdf.set_text_color(0, 0, 0)
        
        try:
            # Remove or replace problematic characters
            text = segment['text'].replace('\u2019', "'").replace('\u2018', "'")
            text = text.replace('\u201c', '"').replace('\u201d', '"')
            text = text.encode('latin-1', 'replace').decode('latin-1')
            pdf.multi_cell(0, 5, text)
        except Exception as e:
            logging.error(f"Error adding segment text: {e}")
            pdf.multi_cell(0, 5, "[Text encoding error]")
        
        pdf.ln(2)
    
    # Save to temporary file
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
    # Return all annotations for shared library access (not filtered by user_id)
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
    # Allow any authenticated user to delete annotations (shared library)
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
    # Return all notes for shared library access (not filtered by user_id)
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
    # Allow any authenticated user to update notes (shared library)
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
    # Allow any authenticated user to delete notes (shared library)
    result = await db.notes.delete_one({"id": note_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Note not found")
    
    return {"message": "Note deleted successfully"}

# ============ Fix Duration Route ============

@api_router.post("/transcriptions/{transcription_id}/fix-duration")
async def fix_transcription_duration(transcription_id: str, current_user: dict = Depends(get_current_user)):
    """Recalculate and fix duration based on segments"""
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id, "user_id": current_user['id']},
        {"_id": 0}
    )
    
    if not transcription:
        raise HTTPException(status_code=404, detail="Transcription not found")
    
    # Calculate correct duration from segments
    segments = transcription.get('segments', [])
    if segments and len(segments) > 0:
        correct_duration = segments[-1]['end']
    else:
        correct_duration = 0.0
    
    # Update duration in database
    await db.transcriptions.update_one(
        {"id": transcription_id},
        {"$set": {"duration": correct_duration}}
    )
    
    logging.info(f"Fixed duration for {transcription_id}: {correct_duration:.2f} seconds")
    
    return {
        "message": "Duration fixed",
        "old_duration": transcription.get('duration', 0),
        "new_duration": correct_duration
    }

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
