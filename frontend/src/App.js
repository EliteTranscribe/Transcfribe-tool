import React, { useState, useEffect, useRef, useCallback } from "react";
import "@/App.css";
import { BrowserRouter, Routes, Route, useNavigate, useParams } from "react-router-dom";
import axios from "axios";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { Toaster, toast } from "sonner";
import {
  Upload,
  FileAudio,
  Clock,
  Calendar,
  Download,
  Trash2,
  Play,
  Pause,
  SkipBack,
  SkipForward,
  Volume2,
  VolumeX,
  User,
  LogOut,
  FileText,
  StickyNote,
  ChevronDown,
  Edit3,
  Save,
  X,
  Users,
  Highlighter,
  Strikethrough,
  Type,
  Plus,
  Mic,
  Home,
  List,
  Mail,
  AlertCircle,
  Share2,
  Link,
  Copy,
  Check
} from "lucide-react";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;
const ALLOWED_DOMAIN = "eliteediting.com";

// Auth context
const useAuth = () => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sessionToken, setSessionToken] = useState(localStorage.getItem('session_token'));

  const checkAuth = useCallback(async () => {
    const token = localStorage.getItem('session_token');
    if (!token) {
      setLoading(false);
      return;
    }

    try {
      const response = await axios.get(`${API}/auth/me`, {
        headers: { Authorization: `Bearer ${token}` },
        withCredentials: true
      });
      setUser(response.data);
    } catch (error) {
      localStorage.removeItem('session_token');
      setSessionToken(null);
    } finally {
      setLoading(false);
    }
  }, []);

  const login = async (email) => {
    try {
      const response = await axios.post(`${API}/auth/login`, 
        { email },
        { withCredentials: true }
      );
      const { user, session_token } = response.data;
      localStorage.setItem('session_token', session_token);
      setSessionToken(session_token);
      setUser(user);
      return { success: true };
    } catch (error) {
      console.error('Login failed:', error);
      return { 
        success: false, 
        error: error.response?.data?.detail || 'Login failed. Please try again.'
      };
    }
  };

  const logout = async () => {
    try {
      await axios.post(`${API}/auth/logout`, {}, {
        headers: { Authorization: `Bearer ${sessionToken}` },
        withCredentials: true
      });
    } catch (error) {
      console.error('Logout error:', error);
    } finally {
      localStorage.removeItem('session_token');
      setSessionToken(null);
      setUser(null);
    }
  };

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  return { user, loading, login, logout, sessionToken };
};

// API helper with auth
const apiClient = axios.create({
  baseURL: API,
  withCredentials: true
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('session_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Format duration helper
const formatDuration = (seconds) => {
  if (!seconds || seconds === 0) return "0:00";
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
};

// Format date helper
const formatDate = (dateStr) => {
  const date = new Date(dateStr);
  return date.toLocaleDateString('en-US', { 
    year: 'numeric', 
    month: 'short', 
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  });
};

// Login Page Component
const LoginPage = ({ onLogin }) => {
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    
    // Client-side validation
    if (!email.trim()) {
      setError('Please enter your email address');
      return;
    }
    
    if (!email.toLowerCase().endsWith(`@${ALLOWED_DOMAIN}`)) {
      setError(`Access is restricted to @${ALLOWED_DOMAIN} email addresses`);
      return;
    }

    setLoading(true);
    const result = await onLogin(email);
    setLoading(false);
    
    if (!result.success) {
      setError(result.error);
    }
  };
  
  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-purple-900 to-slate-900 flex items-center justify-center p-4">
      <Card className="w-full max-w-md bg-slate-800/50 border-slate-700 backdrop-blur-sm">
        <CardHeader className="text-center space-y-4">
          <div className="mx-auto w-16 h-16 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-2xl flex items-center justify-center">
            <Mic className="w-8 h-8 text-white" />
          </div>
          <CardTitle className="text-2xl font-bold text-white">TranscribeTool</CardTitle>
          <CardDescription className="text-slate-400">
            Elite Editing Team Transcription Portal
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="email" className="text-slate-300">Work Email</Label>
              <div className="relative">
                <Mail className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-slate-400" />
                <Input
                  id="email"
                  type="email"
                  placeholder={`you@${ALLOWED_DOMAIN}`}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="pl-10 bg-slate-700 border-slate-600 text-white placeholder:text-slate-500"
                  disabled={loading}
                  data-testid="email-input"
                />
              </div>
            </div>
            
            {error && (
              <div className="flex items-center space-x-2 text-red-400 text-sm bg-red-400/10 p-3 rounded-lg">
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
                <span>{error}</span>
              </div>
            )}
            
            <Button 
              type="submit" 
              className="w-full bg-indigo-600 hover:bg-indigo-500 text-white" 
              size="lg"
              disabled={loading}
              data-testid="login-btn"
            >
              {loading ? (
                <span className="flex items-center">
                  <svg className="animate-spin -ml-1 mr-2 h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  Signing in...
                </span>
              ) : (
                'Sign In'
              )}
            </Button>
          </form>
          
          <div className="text-center text-xs text-slate-500 pt-2">
            Access restricted to @{ALLOWED_DOMAIN} team members
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

// Header Component
const Header = ({ user, onLogout }) => {
  const navigate = useNavigate();
  
  return (
    <header className="sticky top-0 z-50 bg-slate-900/95 backdrop-blur-sm border-b border-slate-700">
      <div className="container mx-auto px-4 py-3 flex items-center justify-between">
        <div className="flex items-center space-x-4 cursor-pointer" onClick={() => navigate('/')}>
          <div className="w-10 h-10 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-xl flex items-center justify-center">
            <Mic className="w-5 h-5 text-white" />
          </div>
          <span className="text-xl font-bold text-white">TranscribeTool</span>
        </div>
        
        <div className="flex items-center space-x-4">
          <Button variant="ghost" className="text-slate-300 hover:text-white" onClick={() => navigate('/')} data-testid="library-btn">
            <List className="w-4 h-4 mr-2" />
            Library
          </Button>
          
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" className="flex items-center space-x-2" data-testid="user-menu-btn">
                <div className="w-8 h-8 bg-indigo-600 rounded-full flex items-center justify-center">
                  <span className="text-white text-sm font-medium">
                    {user?.name?.charAt(0)?.toUpperCase() || 'U'}
                  </span>
                </div>
                <span className="text-slate-300 hidden sm:inline">{user?.name}</span>
                <ChevronDown className="w-4 h-4 text-slate-400" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="bg-slate-800 border-slate-700">
              <DropdownMenuItem className="text-slate-300">
                <User className="w-4 h-4 mr-2" />
                {user?.email}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={onLogout} className="text-red-400 hover:text-red-300" data-testid="logout-btn">
                <LogOut className="w-4 h-4 mr-2" />
                Sign Out
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </header>
  );
};

// Upload Component
const UploadSection = ({ onUploadSuccess }) => {
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [dragActive, setDragActive] = useState(false);
  const inputRef = useRef(null);

  const handleFile = async (file) => {
    if (!file) return;
    
    const allowedExtensions = ['.mp3', '.wav', '.m4a', '.aac', '.ogg', '.flac', '.mp4', '.aiff', '.aif'];
    const fileExt = '.' + file.name.split('.').pop().toLowerCase();
    
    if (!allowedExtensions.includes(fileExt)) {
      toast.error(`File type not supported. Allowed: ${allowedExtensions.join(', ')}`);
      return;
    }

    setUploading(true);
    setProgress(10);

    const formData = new FormData();
    formData.append('file', file);

    try {
      setProgress(30);
      const response = await apiClient.post('/transcriptions/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (progressEvent) => {
          const percentCompleted = Math.round((progressEvent.loaded * 50) / progressEvent.total) + 30;
          setProgress(Math.min(percentCompleted, 80));
        }
      });
      
      setProgress(100);
      toast.success('Transcription completed!');
      onUploadSuccess(response.data.transcription_id);
    } catch (error) {
      console.error('Upload failed:', error);
      toast.error(error.response?.data?.detail || 'Upload failed. Please try again.');
    } finally {
      setUploading(false);
      setProgress(0);
    }
  };

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFile(e.dataTransfer.files[0]);
    }
  };

  return (
    <Card className={`bg-slate-800/50 border-2 border-dashed transition-colors ${dragActive ? 'border-indigo-500 bg-indigo-500/10' : 'border-slate-600 hover:border-indigo-400'}`}>
      <CardContent className="p-8">
        <div
          className="flex flex-col items-center justify-center space-y-4 cursor-pointer"
          onDragEnter={handleDrag}
          onDragLeave={handleDrag}
          onDragOver={handleDrag}
          onDrop={handleDrop}
          onClick={() => !uploading && inputRef.current?.click()}
          data-testid="upload-area"
        >
          <input
            ref={inputRef}
            type="file"
            className="hidden"
            accept=".mp3,.wav,.m4a,.aac,.ogg,.flac,.mp4,.aiff,.aif"
            onChange={(e) => handleFile(e.target.files?.[0])}
            disabled={uploading}
          />
          
          {uploading ? (
            <>
              <div className="w-16 h-16 bg-indigo-500/20 rounded-full flex items-center justify-center animate-pulse">
                <Upload className="w-8 h-8 text-indigo-400" />
              </div>
              <div className="w-full max-w-xs">
                <Progress value={progress} className="h-2" />
                <p className="text-sm text-slate-400 text-center mt-2">
                  {progress < 80 ? 'Uploading...' : 'Transcribing with AI...'}
                </p>
              </div>
            </>
          ) : (
            <>
              <div className="w-16 h-16 bg-indigo-500/20 rounded-full flex items-center justify-center">
                <Upload className="w-8 h-8 text-indigo-400" />
              </div>
              <div className="text-center">
                <p className="text-lg font-medium text-white">Drop your audio file here</p>
                <p className="text-sm text-slate-400 mt-1">or click to browse</p>
                <p className="text-xs text-slate-500 mt-2">MP3, WAV, M4A, FLAC, OGG, MP4, AIFF</p>
              </div>
            </>
          )}
        </div>
      </CardContent>
    </Card>
  );
};

// Audio Player Component - Left Sidebar Style
const AudioPlayer = React.forwardRef(({ fileUrl, currentTime, duration: propDuration, onTimeUpdate, onSeek }, ref) => {
  const audioRef = useRef(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [duration, setDuration] = useState(propDuration || 0);
  const [isMuted, setIsMuted] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);

  // Expose methods via ref
  React.useImperativeHandle(ref, () => ({
    seekAndPlay: (time) => {
      if (audioRef.current) {
        audioRef.current.currentTime = time;
        audioRef.current.play().catch(e => console.error('Play failed:', e));
        setIsPlaying(true);
      }
    },
    pause: () => {
      if (audioRef.current) {
        audioRef.current.pause();
        setIsPlaying(false);
      }
    }
  }));

  const togglePlay = () => {
    if (audioRef.current) {
      if (isPlaying) {
        audioRef.current.pause();
      } else {
        audioRef.current.play();
      }
      setIsPlaying(!isPlaying);
    }
  };

  const handleTimeUpdate = () => {
    if (audioRef.current) {
      onTimeUpdate(audioRef.current.currentTime);
    }
  };

  const handleSeek = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percentage = x / rect.width;
    const newTime = percentage * duration;
    if (audioRef.current) {
      audioRef.current.currentTime = newTime;
      onSeek(newTime);
    }
  };

  const skip = (seconds) => {
    if (audioRef.current) {
      audioRef.current.currentTime = Math.max(0, Math.min(duration, audioRef.current.currentTime + seconds));
    }
  };

  const toggleMute = () => {
    if (audioRef.current) {
      audioRef.current.muted = !isMuted;
      setIsMuted(!isMuted);
    }
  };

  const cycleSpeed = () => {
    const speeds = [0.5, 0.75, 1, 1.25, 1.5, 2];
    const currentIndex = speeds.indexOf(playbackRate);
    const nextIndex = (currentIndex + 1) % speeds.length;
    const newSpeed = speeds[nextIndex];
    setPlaybackRate(newSpeed);
    if (audioRef.current) {
      audioRef.current.playbackRate = newSpeed;
    }
  };

  const fullUrl = fileUrl?.startsWith('http') ? fileUrl : `${BACKEND_URL}${fileUrl}`;

  return (
    <div className="space-y-4">
      <audio
        ref={audioRef}
        src={fullUrl}
        preload="auto"
        onTimeUpdate={handleTimeUpdate}
        onLoadedMetadata={() => setDuration(audioRef.current?.duration || propDuration || 0)}
        onEnded={() => setIsPlaying(false)}
      />
      
      {/* Progress bar */}
      <div 
        className="h-1 bg-gray-200 rounded-full cursor-pointer relative"
        onClick={handleSeek}
        data-testid="audio-progress-bar"
      >
        <div 
          className="h-full bg-cyan-500 rounded-full transition-all"
          style={{ width: `${duration ? (currentTime / duration) * 100 : 0}%` }}
        />
      </div>
      
      {/* Time display */}
      <div className="flex justify-between text-sm text-gray-500">
        <span className="text-cyan-600">{formatDuration(currentTime)}</span>
        <span>{formatDuration(duration)}</span>
      </div>
      
      {/* Controls */}
      <div className="flex items-center justify-between border-t border-gray-100 pt-4">
        <button 
          onClick={togglePlay}
          className="flex flex-col items-center text-gray-600 hover:text-gray-900"
          data-testid="play-pause-btn"
        >
          {isPlaying ? <Pause className="w-5 h-5" /> : <Play className="w-5 h-5" />}
          <span className="text-xs mt-1">Play</span>
        </button>
        
        <button 
          onClick={() => skip(-5)} 
          className="flex flex-col items-center text-gray-600 hover:text-gray-900"
          data-testid="skip-back-btn"
        >
          <SkipBack className="w-5 h-5" />
          <span className="text-xs mt-1">Back 5s</span>
        </button>
        
        <button 
          onClick={cycleSpeed}
          className="flex flex-col items-center text-gray-600 hover:text-gray-900"
        >
          <span className="text-sm font-medium">{playbackRate}x</span>
          <span className="text-xs mt-1">Speed</span>
        </button>
        
        <button 
          onClick={toggleMute} 
          className="flex flex-col items-center text-gray-600 hover:text-gray-900"
          data-testid="mute-btn"
        >
          {isMuted ? <VolumeX className="w-5 h-5" /> : <Volume2 className="w-5 h-5" />}
          <span className="text-xs mt-1">Volume</span>
        </button>
      </div>
    </div>
  );
});

// Annotation Toolbar Component
const AnnotationToolbar = ({ position, onHighlight, onStrikethrough, onClose }) => {
  if (!position) return null;
  
  return (
    <div 
      className="fixed z-50 bg-white shadow-lg border rounded-lg p-1 flex items-center space-x-1"
      style={{ top: position.y - 45, left: position.x }}
    >
      <button
        onClick={onHighlight}
        className="p-2 hover:bg-yellow-100 rounded transition-colors"
        title="Highlight"
      >
        <Highlighter className="w-4 h-4 text-yellow-600" />
      </button>
      <button
        onClick={onStrikethrough}
        className="p-2 hover:bg-red-100 rounded transition-colors"
        title="Strikethrough"
      >
        <Strikethrough className="w-4 h-4 text-red-600" />
      </button>
      <button
        onClick={onClose}
        className="p-2 hover:bg-gray-100 rounded transition-colors"
        title="Cancel"
      >
        <X className="w-4 h-4 text-gray-600" />
      </button>
    </div>
  );
};

// Transcription Segment Component - Clean Style with Annotations
const TranscriptSegment = ({ segment, isActive, onClick, onSpeakerChange, onBulkSpeakerChange, onTextEdit, annotations = [], onAddAnnotation, onDeleteAnnotation }) => {
  const [editing, setEditing] = useState(false);
  const [editedText, setEditedText] = useState(segment.text);
  const [speakerDialogOpen, setSpeakerDialogOpen] = useState(false);
  const [newSpeaker, setNewSpeaker] = useState(segment.speaker);
  const [changeAll, setChangeAll] = useState(true);
  const [selection, setSelection] = useState(null);
  const [toolbarPosition, setToolbarPosition] = useState(null);
  const textRef = useRef(null);

  // Speaker colors - map by name for consistency
  const getSpeakerColor = (speaker) => {
    const colors = [
      'text-cyan-600',
      'text-blue-600', 
      'text-teal-600',
      'text-indigo-600',
      'text-purple-600',
      'text-pink-600',
      'text-orange-600',
      'text-green-600',
    ];
    // Generate consistent color based on speaker name
    let hash = 0;
    for (let i = 0; i < speaker.length; i++) {
      hash = speaker.charCodeAt(i) + ((hash << 5) - hash);
    }
    return colors[Math.abs(hash) % colors.length];
  };

  const handleSave = () => {
    onTextEdit(segment.id, editedText);
    setEditing(false);
  };

  const handleSpeakerSave = () => {
    if (changeAll) {
      onBulkSpeakerChange(segment.speaker, newSpeaker);
    } else {
      onSpeakerChange(segment.id, newSpeaker);
    }
    setSpeakerDialogOpen(false);
  };

  const openSpeakerDialog = () => {
    setNewSpeaker(segment.speaker);
    setChangeAll(true);
    setSpeakerDialogOpen(true);
  };

  // Handle text selection
  const handleMouseUp = (e) => {
    if (editing) return;
    
    const windowSelection = window.getSelection();
    const selectedText = windowSelection.toString().trim();
    
    if (selectedText && textRef.current?.contains(windowSelection.anchorNode)) {
      const range = windowSelection.getRangeAt(0);
      const textContent = textRef.current.textContent;
      
      // Calculate offsets relative to the segment text
      const preSelectionRange = range.cloneRange();
      preSelectionRange.selectNodeContents(textRef.current);
      preSelectionRange.setEnd(range.startContainer, range.startOffset);
      const startOffset = preSelectionRange.toString().length;
      const endOffset = startOffset + selectedText.length;
      
      // Get position for toolbar
      const rect = range.getBoundingClientRect();
      
      setSelection({
        text: selectedText,
        startOffset,
        endOffset
      });
      setToolbarPosition({
        x: rect.left + rect.width / 2 - 60,
        y: rect.top + window.scrollY
      });
    }
  };

  const handleHighlight = () => {
    if (selection && onAddAnnotation) {
      onAddAnnotation({
        segment_id: segment.id,
        text: selection.text,
        start_offset: selection.startOffset,
        end_offset: selection.endOffset,
        annotation_type: 'highlight',
        color: '#fef08a'
      });
    }
    clearSelection();
  };

  const handleStrikethrough = () => {
    if (selection && onAddAnnotation) {
      onAddAnnotation({
        segment_id: segment.id,
        text: selection.text,
        start_offset: selection.startOffset,
        end_offset: selection.endOffset,
        annotation_type: 'strikethrough',
        color: '#fee2e2'
      });
    }
    clearSelection();
  };

  const clearSelection = () => {
    window.getSelection().removeAllRanges();
    setSelection(null);
    setToolbarPosition(null);
  };

  // Render text with annotations
  const renderAnnotatedText = () => {
    const text = segment.text;
    const segmentAnnotations = annotations.filter(a => a.segment_id === segment.id);
    
    if (segmentAnnotations.length === 0) {
      return <span>{text}</span>;
    }

    // Sort annotations by start offset
    const sorted = [...segmentAnnotations].sort((a, b) => a.start_offset - b.start_offset);
    
    const parts = [];
    let lastEnd = 0;

    sorted.forEach((ann, idx) => {
      // Add text before annotation
      if (ann.start_offset > lastEnd) {
        parts.push(
          <span key={`text-${idx}`}>{text.slice(lastEnd, ann.start_offset)}</span>
        );
      }

      // Add annotated text
      const annotatedText = text.slice(ann.start_offset, ann.end_offset);
      if (ann.annotation_type === 'highlight') {
        parts.push(
          <span 
            key={`ann-${idx}`} 
            className="bg-yellow-200 px-0.5 rounded cursor-pointer hover:bg-yellow-300 relative group"
            onClick={(e) => {
              e.stopPropagation();
              e.preventDefault();
              if (onDeleteAnnotation) {
                onDeleteAnnotation(ann.id);
              }
            }}
            title="Click to remove highlight"
          >
            {annotatedText}
            <span className="absolute -top-6 left-1/2 transform -translate-x-1/2 bg-gray-800 text-white text-xs px-2 py-1 rounded opacity-0 group-hover:opacity-100 whitespace-nowrap pointer-events-none">
              Click to remove
            </span>
          </span>
        );
      } else if (ann.annotation_type === 'strikethrough') {
        parts.push(
          <span 
            key={`ann-${idx}`} 
            className="line-through text-gray-400 bg-red-50 px-0.5 rounded cursor-pointer hover:bg-red-100 relative group"
            onClick={(e) => {
              e.stopPropagation();
              e.preventDefault();
              if (onDeleteAnnotation) {
                onDeleteAnnotation(ann.id);
              }
            }}
            title="Click to remove strikethrough"
          >
            {annotatedText}
            <span className="absolute -top-6 left-1/2 transform -translate-x-1/2 bg-gray-800 text-white text-xs px-2 py-1 rounded opacity-0 group-hover:opacity-100 whitespace-nowrap pointer-events-none">
              Click to remove
            </span>
          </span>
        );
      }

      lastEnd = ann.end_offset;
    });

    // Add remaining text
    if (lastEnd < text.length) {
      parts.push(<span key="text-end">{text.slice(lastEnd)}</span>);
    }

    return <>{parts}</>;
  };

  return (
    <>
      <div 
        className={`py-4 border-b border-gray-100 ${isActive ? 'bg-yellow-50' : ''} cursor-pointer hover:bg-gray-50`}
        data-testid={`segment-${segment.id}`}
      >
        {/* Speaker and timestamp row */}
        <div className="flex items-center space-x-2 mb-2">
          <button
            className={`font-medium ${getSpeakerColor(segment.speaker)} hover:underline flex items-center`}
            onClick={(e) => { e.stopPropagation(); openSpeakerDialog(); }}
          >
            <Users className="w-3 h-3 mr-1" />
            {segment.speaker}
          </button>
          
          <button 
            className="flex items-center bg-cyan-50 hover:bg-cyan-100 text-cyan-700 px-2 py-1 rounded text-sm font-medium transition-colors"
            onClick={(e) => { e.stopPropagation(); onClick(segment.start); }}
            title="Click to play from here"
          >
            <Play className="w-3 h-3 mr-1 fill-current" />
            {formatDuration(segment.start)}
          </button>
          
          <button 
            className="ml-auto text-gray-400 hover:text-gray-600"
            onClick={(e) => { e.stopPropagation(); setEditing(!editing); }}
            data-testid={`edit-segment-${segment.id}`}
          >
            <Edit3 className="w-4 h-4" />
          </button>
        </div>
        
        {/* Text content */}
        {editing ? (
          <div className="space-y-2 ml-0" onClick={(e) => e.stopPropagation()}>
            <Textarea 
              value={editedText}
              onChange={(e) => setEditedText(e.target.value)}
              className="w-full"
              rows={3}
            />
            <div className="flex space-x-2">
              <Button size="sm" onClick={handleSave}>
                <Save className="w-3 h-3 mr-1" /> Save
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <p 
            ref={textRef}
            className="text-gray-700 leading-relaxed select-text cursor-text"
            onMouseUp={handleMouseUp}
            onDoubleClick={(e) => { e.stopPropagation(); onClick(segment.start); }}
          >
            {renderAnnotatedText()}
          </p>
        )}
      </div>

      {/* Annotation Toolbar */}
      {toolbarPosition && (
        <AnnotationToolbar
          position={toolbarPosition}
          onHighlight={handleHighlight}
          onStrikethrough={handleStrikethrough}
          onClose={clearSelection}
        />
      )}

      {/* Speaker Rename Dialog */}
      <Dialog open={speakerDialogOpen} onOpenChange={setSpeakerDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Rename Speaker</DialogTitle>
            <DialogDescription>
              Change the name for "{segment.speaker}"
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-4">
            <div className="space-y-2">
              <Label htmlFor="speaker-name">Speaker Name</Label>
              <Input
                id="speaker-name"
                value={newSpeaker}
                onChange={(e) => setNewSpeaker(e.target.value)}
                placeholder="Enter speaker name"
              />
            </div>
            <div className="flex items-center space-x-2">
              <Checkbox 
                id="change-all" 
                checked={changeAll}
                onCheckedChange={setChangeAll}
              />
              <label 
                htmlFor="change-all" 
                className="text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
              >
                Change all "{segment.speaker}" to "{newSpeaker || '...'}"
              </label>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setSpeakerDialogOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleSpeakerSave} disabled={!newSpeaker.trim()}>
              Save Changes
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
};

// Notes Panel Component - Clean Style
const NotesPanel = ({ transcriptionId, currentTime, onSeekToTime }) => {
  const [notes, setNotes] = useState([]);
  const [newNote, setNewNote] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchNotes();
  }, [transcriptionId]);

  const fetchNotes = async () => {
    try {
      const response = await apiClient.get(`/notes/${transcriptionId}`);
      setNotes(response.data);
    } catch (error) {
      console.error('Failed to fetch notes:', error);
    } finally {
      setLoading(false);
    }
  };

  const addNote = async () => {
    if (!newNote.trim()) return;
    
    try {
      const response = await apiClient.post('/notes', {
        transcription_id: transcriptionId,
        content: newNote,
        timestamp: currentTime
      });
      setNotes([...notes, response.data]);
      setNewNote('');
      toast.success('Note added');
    } catch (error) {
      toast.error('Failed to add note');
    }
  };

  const deleteNote = async (noteId) => {
    try {
      await apiClient.delete(`/notes/${noteId}`);
      setNotes(notes.filter(n => n.id !== noteId));
      toast.success('Note deleted');
    } catch (error) {
      toast.error('Failed to delete note');
    }
  };

  return (
    <div className="space-y-4">
      <Textarea 
        value={newNote}
        onChange={(e) => setNewNote(e.target.value)}
        placeholder="Write your notes here"
        className="w-full border-gray-200 resize-none text-gray-700"
        rows={4}
        data-testid="note-input"
        onKeyDown={(e) => {
          if (e.key === 'Enter' && e.ctrlKey) {
            addNote();
          }
        }}
      />
      <Button onClick={addNote} variant="outline" className="w-full" data-testid="add-note-btn">
        <Plus className="w-4 h-4 mr-2" /> Add Note at {formatDuration(currentTime)}
      </Button>
      
      {notes.length > 0 && (
        <div className="space-y-2 mt-4 border-t pt-4">
          {notes.map((note) => (
            <div key={note.id} className="p-3 bg-gray-50 rounded group">
              <div className="flex items-center justify-between mb-1">
                <button 
                  className="text-xs text-cyan-600 hover:text-cyan-700 font-medium"
                  onClick={() => onSeekToTime(note.timestamp)}
                >
                  ⏱ {formatDuration(note.timestamp)}
                </button>
                <Button 
                  size="sm" 
                  variant="ghost" 
                  className="opacity-0 group-hover:opacity-100 text-red-400 hover:text-red-500 h-6 w-6 p-0"
                  onClick={() => deleteNote(note.id)}
                >
                  <Trash2 className="w-3 h-3" />
                </Button>
              </div>
              <p className="text-sm text-gray-700">{note.content}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

// Transcription Detail Page
const TranscriptionDetail = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const [transcription, setTranscription] = useState(null);
  const [loading, setLoading] = useState(true);
  const [currentTime, setCurrentTime] = useState(0);
  const [annotations, setAnnotations] = useState([]);
  const [linkCopied, setLinkCopied] = useState(false);
  const audioPlayerRef = useRef(null);

  useEffect(() => {
    fetchTranscription();
    fetchAnnotations();
  }, [id]);

  // Copy link to clipboard
  const handleCopyLink = async () => {
    const url = window.location.href;
    try {
      await navigator.clipboard.writeText(url);
      setLinkCopied(true);
      toast.success('Link copied to clipboard!');
      setTimeout(() => setLinkCopied(false), 2000);
    } catch (err) {
      // Fallback for older browsers
      const textArea = document.createElement('textarea');
      textArea.value = url;
      document.body.appendChild(textArea);
      textArea.select();
      document.execCommand('copy');
      document.body.removeChild(textArea);
      setLinkCopied(true);
      toast.success('Link copied to clipboard!');
      setTimeout(() => setLinkCopied(false), 2000);
    }
  };

  // Seek to time and auto-play
  const handleSeekAndPlay = (time) => {
    setCurrentTime(time);
    if (audioPlayerRef.current) {
      audioPlayerRef.current.seekAndPlay(time);
    }
  };

  const fetchTranscription = async () => {
    try {
      const response = await apiClient.get(`/transcriptions/${id}`);
      setTranscription(response.data);
    } catch (error) {
      toast.error('Failed to load transcription');
      navigate('/library');
    } finally {
      setLoading(false);
    }
  };

  const fetchAnnotations = async () => {
    try {
      const response = await apiClient.get(`/annotations/${id}`);
      setAnnotations(response.data);
    } catch (error) {
      console.error('Failed to fetch annotations:', error);
    }
  };

  const handleAddAnnotation = async (annotationData) => {
    try {
      const response = await apiClient.post('/annotations', {
        transcription_id: id,
        ...annotationData
      });
      setAnnotations(prev => [...prev, response.data]);
      toast.success(annotationData.annotation_type === 'highlight' ? 'Text highlighted' : 'Text strikethrough added');
    } catch (error) {
      toast.error('Failed to add annotation');
    }
  };

  const handleDeleteAnnotation = async (annotationId) => {
    try {
      await apiClient.delete(`/annotations/${annotationId}`);
      setAnnotations(prev => prev.filter(a => a.id !== annotationId));
      toast.success('Annotation removed');
    } catch (error) {
      toast.error('Failed to remove annotation');
    }
  };

  const handleSpeakerChange = async (segmentId, newSpeaker) => {
    try {
      await apiClient.put(`/transcriptions/${id}/speaker`, {
        segment_id: segmentId,
        speaker: newSpeaker
      });
      setTranscription(prev => ({
        ...prev,
        segments: prev.segments.map(seg => 
          seg.id === segmentId ? { ...seg, speaker: newSpeaker } : seg
        )
      }));
      toast.success('Speaker updated');
    } catch (error) {
      toast.error('Failed to update speaker');
    }
  };

  const handleBulkSpeakerChange = async (oldSpeaker, newSpeaker) => {
    try {
      const response = await apiClient.put(`/transcriptions/${id}/speaker/bulk`, {
        old_speaker: oldSpeaker,
        new_speaker: newSpeaker
      });
      setTranscription(prev => ({
        ...prev,
        segments: prev.segments.map(seg => 
          seg.speaker === oldSpeaker ? { ...seg, speaker: newSpeaker } : seg
        )
      }));
      toast.success(`Updated ${response.data.updated_count} segments to "${newSpeaker}"`);
    } catch (error) {
      toast.error('Failed to update speakers');
    }
  };

  const handleTextEdit = async (segmentId, newText) => {
    const updatedSegments = transcription.segments.map(seg => 
      seg.id === segmentId ? { ...seg, text: newText } : seg
    );
    
    try {
      await apiClient.put(`/transcriptions/${id}`, {
        segments: updatedSegments
      });
      setTranscription(prev => ({
        ...prev,
        segments: updatedSegments
      }));
      toast.success('Text updated');
    } catch (error) {
      toast.error('Failed to update text');
    }
  };

  const handleDownload = async (format) => {
    try {
      const response = await apiClient.get(`/transcriptions/${id}/download/${format}`, {
        responseType: 'blob'
      });
      
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${transcription.filename.split('.')[0]}.${format}`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast.success(`Downloaded as ${format.toUpperCase()}`);
    } catch (error) {
      toast.error('Download failed');
    }
  };

  const handleDelete = async () => {
    if (!window.confirm('Are you sure you want to delete this transcription?')) return;
    
    try {
      await apiClient.delete(`/transcriptions/${id}`);
      toast.success('Transcription deleted');
      navigate('/library');
    } catch (error) {
      toast.error('Failed to delete transcription');
    }
  };

  const getActiveSegment = () => {
    if (!transcription?.segments) return null;
    return transcription.segments.find(seg => 
      currentTime >= seg.start && currentTime < seg.end
    );
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen bg-white">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-cyan-500"></div>
      </div>
    );
  }

  if (!transcription) return null;

  const activeSegment = getActiveSegment();

  return (
    <div className="min-h-screen bg-white">
      {/* Header */}
      <div className="border-b border-gray-200 bg-white sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-4 py-3">
          <div className="flex items-center justify-between">
            <div>
              <button 
                onClick={() => navigate('/library')}
                className="text-cyan-600 hover:text-cyan-700 text-sm mb-1 flex items-center"
              >
                ← Dashboard
              </button>
              <h1 className="text-lg font-medium text-gray-900">{transcription.filename}</h1>
            </div>
            
            <div className="flex items-center space-x-3">
              <Button 
                onClick={handleCopyLink}
                className={linkCopied ? "bg-green-500 hover:bg-green-600 text-white" : "bg-cyan-500 hover:bg-cyan-600 text-white"}
                data-testid="share-btn"
              >
                {linkCopied ? (
                  <>
                    <Check className="w-4 h-4 mr-2" />
                    Copied!
                  </>
                ) : (
                  <>
                    <Link className="w-4 h-4 mr-2" />
                    Share Link
                  </>
                )}
              </Button>
              
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button className="bg-yellow-400 hover:bg-yellow-500 text-gray-900" data-testid="download-btn">
                    <Download className="w-4 h-4 mr-2" />
                    Download
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent>
                  <DropdownMenuItem onClick={() => handleDownload('txt')}>
                    <FileText className="w-4 h-4 mr-2" /> Text (.txt)
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleDownload('docx')}>
                    <FileText className="w-4 h-4 mr-2" /> Word (.docx)
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleDownload('pdf')}>
                    <FileText className="w-4 h-4 mr-2" /> PDF (.pdf)
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex">
        {/* Left Sidebar - Audio Player & Notes */}
        <div className="w-64 border-r border-gray-200 p-4 sticky top-16 h-[calc(100vh-64px)] overflow-y-auto">
          {/* Audio Player */}
          <AudioPlayer 
            ref={audioPlayerRef}
            fileUrl={transcription.file_url}
            duration={transcription.duration}
            currentTime={currentTime}
            onTimeUpdate={setCurrentTime}
            onSeek={setCurrentTime}
          />
          
          {/* Notes Section */}
          <div className="mt-6 border-t border-gray-200 pt-4">
            <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide mb-3">Notes</h3>
            <NotesPanel 
              transcriptionId={id}
              currentTime={currentTime}
              onSeekToTime={handleSeekAndPlay}
            />
          </div>
        </div>

        {/* Right Content - Transcript */}
        <div className="flex-1 p-6 max-w-4xl">
          <div className="divide-y divide-gray-100">
            {transcription.segments.map((segment) => (
              <TranscriptSegment
                key={segment.id}
                segment={segment}
                isActive={activeSegment?.id === segment.id}
                onClick={handleSeekAndPlay}
                onSpeakerChange={handleSpeakerChange}
                onBulkSpeakerChange={handleBulkSpeakerChange}
                onTextEdit={handleTextEdit}
                annotations={annotations}
                onAddAnnotation={handleAddAnnotation}
                onDeleteAnnotation={handleDeleteAnnotation}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

// Library Page
const LibraryPage = () => {
  const navigate = useNavigate();
  const [transcriptions, setTranscriptions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [copiedId, setCopiedId] = useState(null);
  const [showUpload, setShowUpload] = useState(false);

  useEffect(() => {
    fetchTranscriptions();
  }, []);

  const fetchTranscriptions = async () => {
    try {
      const response = await apiClient.get('/transcriptions');
      setTranscriptions(response.data);
    } catch (error) {
      toast.error('Failed to load transcriptions');
    } finally {
      setLoading(false);
    }
  };

  const handleUploadSuccess = (transcriptionId) => {
    setShowUpload(false);
    navigate(`/transcription/${transcriptionId}`);
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Are you sure you want to delete this transcription?')) return;
    
    try {
      await apiClient.delete(`/transcriptions/${id}`);
      setTranscriptions(transcriptions.filter(t => t.id !== id));
      toast.success('Transcription deleted');
    } catch (error) {
      toast.error('Failed to delete transcription');
    }
  };

  const handleCopyLink = async (id) => {
    const url = `${window.location.origin}/transcription/${id}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopiedId(id);
      toast.success('Link copied to clipboard!');
      setTimeout(() => setCopiedId(null), 2000);
    } catch (err) {
      const textArea = document.createElement('textarea');
      textArea.value = url;
      document.body.appendChild(textArea);
      textArea.select();
      document.execCommand('copy');
      document.body.removeChild(textArea);
      setCopiedId(id);
      toast.success('Link copied to clipboard!');
      setTimeout(() => setCopiedId(null), 2000);
    }
  };

  if (loading) {
    return (
      <div className="container mx-auto px-4 py-8">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-500"></div>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-8 max-w-6xl">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold text-white">Team Library</h1>
          <p className="text-slate-400 mt-1">All transcriptions shared across the team</p>
        </div>
        <Button 
          onClick={() => setShowUpload(!showUpload)} 
          className={showUpload ? "bg-slate-600 hover:bg-slate-500" : "bg-indigo-600 hover:bg-indigo-500"}
        >
          {showUpload ? (
            <>
              <X className="w-4 h-4 mr-2" />
              Cancel
            </>
          ) : (
            <>
              <Upload className="w-4 h-4 mr-2" />
              New Transcription
            </>
          )}
        </Button>
      </div>

      {/* Upload Section */}
      {showUpload && (
        <div className="mb-8">
          <UploadSection onUploadSuccess={handleUploadSuccess} />
        </div>
      )}

      {transcriptions.length === 0 && !showUpload ? (
        <Card className="bg-slate-800/50 border-slate-700">
          <CardContent className="py-16 text-center">
            <FileAudio className="w-16 h-16 mx-auto text-slate-600 mb-4" />
            <h3 className="text-xl font-medium text-white mb-2">No transcriptions yet</h3>
            <p className="text-slate-400 mb-4">Upload your first audio file to get started</p>
            <Button onClick={() => setShowUpload(true)} className="bg-indigo-600 hover:bg-indigo-500">
              <Upload className="w-4 h-4 mr-2" />
              Upload File
            </Button>
          </CardContent>
        </Card>
      ) : transcriptions.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {transcriptions.map((transcription) => (
            <Card 
              key={transcription.id}
              className="bg-slate-800/50 border-slate-700 hover:border-indigo-500/50 transition-colors group"
              data-testid={`transcription-card-${transcription.id}`}
            >
              <CardContent className="p-4">
                <div className="flex items-start justify-between">
                  <div 
                    className="flex items-center space-x-3 flex-1 cursor-pointer"
                    onClick={() => navigate(`/transcription/${transcription.id}`)}
                  >
                    <div className="w-10 h-10 bg-indigo-500/20 rounded-lg flex items-center justify-center">
                      <FileAudio className="w-5 h-5 text-indigo-400" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <h3 className="font-medium text-white truncate">{transcription.filename}</h3>
                      <div className="flex items-center space-x-3 mt-1 text-xs text-slate-400">
                        <span className="flex items-center">
                          <Clock className="w-3 h-3 mr-1" />
                          {formatDuration(transcription.duration)}
                        </span>
                        <span>{transcription.segments?.length || 0} segments</span>
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center space-x-1 ml-2">
                    <button 
                      className={`p-2 rounded-md transition-colors ${copiedId === transcription.id ? "text-green-400 bg-green-400/10" : "text-cyan-400 hover:text-cyan-300 hover:bg-cyan-400/10"}`}
                      onClick={() => handleCopyLink(transcription.id)}
                      title="Copy link"
                    >
                      {copiedId === transcription.id ? (
                        <Check className="w-4 h-4" />
                      ) : (
                        <Link className="w-4 h-4" />
                      )}
                    </button>
                    <button 
                      className="p-2 rounded-md text-red-400 hover:text-red-300 hover:bg-red-400/10 transition-colors"
                      onClick={() => handleDelete(transcription.id)}
                      data-testid={`delete-${transcription.id}`}
                      title="Delete transcription"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
                <div 
                  className="mt-3 text-xs text-slate-500 cursor-pointer"
                  onClick={() => navigate(`/transcription/${transcription.id}`)}
                >
                  <Calendar className="w-3 h-3 inline mr-1" />
                  {formatDate(transcription.created_at)}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
                      <div className="flex items-center space-x-3 mt-1 text-xs text-slate-400">
                        <span className="flex items-center">
                          <Clock className="w-3 h-3 mr-1" />
                          {formatDuration(transcription.duration)}
                        </span>
                        <span>{transcription.segments?.length || 0} segments</span>
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center space-x-1 ml-2">
                    <button 
                      className={`p-2 rounded-md transition-colors ${copiedId === transcription.id ? "text-green-400 bg-green-400/10" : "text-cyan-400 hover:text-cyan-300 hover:bg-cyan-400/10"}`}
                      onClick={() => handleCopyLink(transcription.id)}
                      title="Copy link"
                    >
                      {copiedId === transcription.id ? (
                        <Check className="w-4 h-4" />
                      ) : (
                        <Link className="w-4 h-4" />
                      )}
                    </button>
                    <button 
                      className="p-2 rounded-md text-red-400 hover:text-red-300 hover:bg-red-400/10 transition-colors"
                      onClick={() => handleDelete(transcription.id)}
                      data-testid={`delete-${transcription.id}`}
                      title="Delete transcription"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
                <div 
                  className="mt-3 text-xs text-slate-500 cursor-pointer"
                  onClick={() => navigate(`/transcription/${transcription.id}`)}
                >
                  <Calendar className="w-3 h-3 inline mr-1" />
                  {formatDate(transcription.created_at)}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};

// Home Page
const HomePage = () => {
  const navigate = useNavigate();
  
  const handleUploadSuccess = (transcriptionId) => {
    navigate(`/transcription/${transcriptionId}`);
  };

  return (
    <div className="container mx-auto px-4 py-8 max-w-4xl">
      <div className="text-center mb-12">
        <h1 className="text-4xl font-bold text-white mb-4">
          Transcribe Audio with AI
        </h1>
        <p className="text-xl text-slate-400">
          Upload audio files and get accurate transcriptions with speaker detection
        </p>
      </div>

      <UploadSection onUploadSuccess={handleUploadSuccess} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-12">
        <Card className="bg-slate-800/30 border-slate-700">
          <CardContent className="p-6 text-center">
            <div className="w-12 h-12 bg-indigo-500/20 rounded-full flex items-center justify-center mx-auto mb-4">
              <Mic className="w-6 h-6 text-indigo-400" />
            </div>
            <h3 className="font-medium text-white mb-2">Speaker Detection</h3>
            <p className="text-sm text-slate-400">Automatically identify different speakers in your audio</p>
          </CardContent>
        </Card>
        
        <Card className="bg-slate-800/30 border-slate-700">
          <CardContent className="p-6 text-center">
            <div className="w-12 h-12 bg-purple-500/20 rounded-full flex items-center justify-center mx-auto mb-4">
              <Edit3 className="w-6 h-6 text-purple-400" />
            </div>
            <h3 className="font-medium text-white mb-2">Edit & Annotate</h3>
            <p className="text-sm text-slate-400">Edit transcriptions and add notes with timestamps</p>
          </CardContent>
        </Card>
        
        <Card className="bg-slate-800/30 border-slate-700">
          <CardContent className="p-6 text-center">
            <div className="w-12 h-12 bg-amber-500/20 rounded-full flex items-center justify-center mx-auto mb-4">
              <Download className="w-6 h-6 text-amber-400" />
            </div>
            <h3 className="font-medium text-white mb-2">Export Formats</h3>
            <p className="text-sm text-slate-400">Download as TXT, Word, or PDF documents</p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};

// Main App Component
function App() {
  const { user, loading, login, logout } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-500"></div>
      </div>
    );
  }

  if (!user) {
    return (
      <>
        <LoginPage onLogin={login} />
        <Toaster position="top-center" theme="dark" />
      </>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900">
      <BrowserRouter>
        <Header user={user} onLogout={logout} />
        <Routes>
          <Route path="/" element={<LibraryPage />} />
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/transcription/:id" element={<TranscriptionDetail />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="top-center" theme="dark" />
    </div>
  );
}

export default App;
