from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException, Depends
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone
import shutil
import whisper
import tempfile
from passlib.context import CryptContext
from jose import JWTError, jwt
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pyannote.audio import Pipeline
import torch

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create uploads directory
UPLOADS_DIR = ROOT_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

# JWT and password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = os.environ.get('SECRET_KEY', 'your-secret-key-change-in-production')
ALGORITHM = "HS256"
security = HTTPBearer()

# Whisper model (lazy loaded)
whisper_model = None
diarization_pipeline = None

def get_whisper_model():
    global whisper_model
    if whisper_model is None:
        logging.info("Loading Whisper model...")
        whisper_model = whisper.load_model("base")
        logging.info("Whisper model loaded")
    return whisper_model

def get_diarization_pipeline():
    global diarization_pipeline
    if diarization_pipeline is None:
        logging.info("Loading speaker diarization model...")
        try:
            # Using pyannote's speaker diarization model
            diarization_pipeline = Pipeline.from_pretrained(
                "pyannote/speaker-diarization-3.1",
                use_auth_token=os.environ.get('HF_TOKEN')
            )
            # Move to GPU if available
            if torch.cuda.is_available():
                diarization_pipeline.to(torch.device("cuda"))
            logging.info("Diarization model loaded successfully")
        except Exception as e:
            logging.error(f"Could not load diarization model: {e}")
            logging.info("Will use fallback speaker detection")
            diarization_pipeline = None
    return diarization_pipeline

# Create the main app without a prefix
app = FastAPI()

# Mount uploads directory for serving media files with proper headers
class StaticFilesWithHeaders(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
        response.headers["Cross-Origin-Embedder-Policy"] = "unsafe-none"
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Accept-Ranges"] = "bytes"
        return response

app.mount("/uploads", StaticFilesWithHeaders(directory=str(UPLOADS_DIR)), name="uploads")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# ============ Models ============

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    username: str
    email: str
    hashed_password: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserCreate(BaseModel):
    username: str
    email: str
    password: str

class UserLogin(BaseModel):
    email: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str
    user: dict

class TranscriptionSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str
    speaker: Optional[str] = None

class Transcription(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    filename: str
    file_path: str
    file_url: str
    duration: float
    language: str
    full_text: str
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
    color: str = "#fbbf24"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AnnotationCreate(BaseModel):
    transcription_id: str
    segment_id: int
    text: str
    start_offset: int
    end_offset: int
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

# ============ Auth Helpers ============

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict):
    return jwt.encode(data, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid authentication")
        
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if user is None:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid authentication")

# ============ Auth Routes ============

@api_router.post("/auth/register", response_model=Token)
async def register(user_input: UserCreate):
    # Check if user exists
    existing = await db.users.find_one({"email": user_input.email}, {"_id": 0})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user
    user = User(
        username=user_input.username,
        email=user_input.email,
        hashed_password=get_password_hash(user_input.password)
    )
    
    doc = user.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    await db.users.insert_one(doc)
    
    # Create token
    access_token = create_access_token({"sub": user.id})
    
    return Token(
        access_token=access_token,
        token_type="bearer",
        user={"id": user.id, "username": user.username, "email": user.email}
    )

@api_router.post("/auth/login", response_model=Token)
async def login(user_input: UserLogin):
    user = await db.users.find_one({"email": user_input.email}, {"_id": 0})
    if not user or not verify_password(user_input.password, user['hashed_password']):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    access_token = create_access_token({"sub": user['id']})
    
    return Token(
        access_token=access_token,
        token_type="bearer",
        user={"id": user['id'], "username": user['username'], "email": user['email']}
    )

@api_router.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return {"id": current_user['id'], "username": current_user['username'], "email": current_user['email']}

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
    
    # Transcribe with Whisper
    try:
        model = get_whisper_model()
        result = model.transcribe(str(file_path), language=None, task="transcribe")
        
        # Try to use pyannote for speaker diarization
        diarization = get_diarization_pipeline()
        speaker_segments = {}
        
        if diarization is not None:
            try:
                logging.info("Running speaker diarization...")
                dia_result = diarization(str(file_path))
                
                # Map each timestamp to a speaker
                for turn, _, speaker in dia_result.itertracks(yield_label=True):
                    for i, seg in enumerate(result['segments']):
                        # Check if whisper segment overlaps with diarization segment
                        seg_mid = (seg['start'] + seg['end']) / 2
                        if turn.start <= seg_mid <= turn.end:
                            speaker_segments[i] = speaker
                
                logging.info(f"Diarization found {len(set(speaker_segments.values()))} speakers")
            except Exception as e:
                logging.error(f"Diarization failed: {e}, using fallback")
                diarization = None
        
        # Convert segments with speaker labels
        segments = []
        for i, seg in enumerate(result['segments']):
            # Get speaker from diarization or use fallback
            if i in speaker_segments:
                speaker_label = f"Speaker {speaker_segments[i].split('_')[-1] if '_' in speaker_segments[i] else speaker_segments[i]}"
            else:
                # Fallback: Keep as Speaker 1 unless very long pause
                if i == 0:
                    current_speaker = 1
                else:
                    pause = seg['start'] - result['segments'][i-1]['end']
                    if pause > 5.0:
                        current_speaker += 1
                speaker_label = f"Speaker {current_speaker}"
            
            segments.append(TranscriptionSegment(
                id=i,
                start=seg['start'],
                end=seg['end'],
                text=seg['text'].strip(),
                speaker=speaker_label
            ))
        
        # Get duration from last segment
        duration = result['segments'][-1]['end'] if result['segments'] else 0.0
        
        # Create transcription
        file_url = f"/uploads/{file_id}{file_ext}"
        transcription = Transcription(
            user_id=current_user['id'],
            filename=file.filename,
            file_path=str(file_path),
            file_url=file_url,
            duration=duration,
            language=result.get('language', 'unknown'),
            full_text=result['text'],
            segments=[seg.model_dump() for seg in segments]
        )
        
        doc = transcription.model_dump()
        doc['created_at'] = doc['created_at'].isoformat()
        await db.transcriptions.insert_one(doc)
        
        return {"transcription_id": transcription.id, "message": "File uploaded and transcribed successfully"}
        
    except Exception as e:
        # Clean up file on error
        if file_path.exists():
            file_path.unlink()
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

@api_router.get("/transcriptions", response_model=List[Transcription])
async def get_transcriptions(current_user: dict = Depends(get_current_user)):
    transcriptions = await db.transcriptions.find(
        {"user_id": current_user['id']},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    for t in transcriptions:
        if isinstance(t['created_at'], str):
            t['created_at'] = datetime.fromisoformat(t['created_at'])
    
    return transcriptions

@api_router.get("/transcriptions/{transcription_id}", response_model=Transcription)
async def get_transcription(transcription_id: str, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id, "user_id": current_user['id']},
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
        {"id": transcription_id, "user_id": current_user['id']},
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

@api_router.delete("/transcriptions/{transcription_id}")
async def delete_transcription(transcription_id: str, current_user: dict = Depends(get_current_user)):
    transcription = await db.transcriptions.find_one(
        {"id": transcription_id, "user_id": current_user['id']},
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
        color=annotation_input.color or "#fbbf24"
    )
    
    doc = annotation.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    await db.annotations.insert_one(doc)
    
    return annotation

@api_router.get("/annotations/{transcription_id}", response_model=List[Annotation])
async def get_annotations(transcription_id: str, current_user: dict = Depends(get_current_user)):
    annotations = await db.annotations.find(
        {"transcription_id": transcription_id, "user_id": current_user['id']},
        {"_id": 0}
    ).to_list(1000)
    
    for a in annotations:
        if isinstance(a['created_at'], str):
            a['created_at'] = datetime.fromisoformat(a['created_at'])
    
    return annotations

@api_router.delete("/annotations/{annotation_id}")
async def delete_annotation(annotation_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.annotations.delete_one({"id": annotation_id, "user_id": current_user['id']})
    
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
        {"transcription_id": transcription_id, "user_id": current_user['id']},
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
    note = await db.notes.find_one({"id": note_id, "user_id": current_user['id']}, {"_id": 0})
    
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
    result = await db.notes.delete_one({"id": note_id, "user_id": current_user['id']})
    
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
