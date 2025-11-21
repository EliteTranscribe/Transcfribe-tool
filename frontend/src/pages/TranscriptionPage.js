import React, { useState, useEffect, useRef, useMemo } from 'react';
import axios from 'axios';
import { useParams, useNavigate } from 'react-router-dom';
import { API } from '../App';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import { Input } from '../components/ui/input';
import { toast } from 'sonner';
import { ArrowLeft, StickyNote, Trash2, Edit2, Save, Plus, Highlighter, Strikethrough } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

const TranscriptionPage = ({ user, onLogout }) => {
  const { id } = useParams();
  const navigate = useNavigate();
  const videoRef = useRef(null);

  const [transcription, setTranscription] = useState(null);
  const [notes, setNotes] = useState([]);
  const [annotations, setAnnotations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [newNote, setNewNote] = useState('');
  const [editingSpeaker, setEditingSpeaker] = useState(null);
  const [speakerName, setSpeakerName] = useState('');
  const [applyToAll, setApplyToAll] = useState(true); // Default to applying to all
  const [originalSpeakerLabel, setOriginalSpeakerLabel] = useState('');
  const [selectedText, setSelectedText] = useState(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [isEditMode, setIsEditMode] = useState(false);
  const autoSaveTimeoutRef = useRef(null);

  useEffect(() => {
    fetchData();
  }, [id]);

  // DON'T group segments - show each one individually for easy editing
  const displaySegments = React.useMemo(() => {
    if (!transcription) return [];
    return transcription.segments;
  }, [transcription]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const handleTimeUpdate = () => {
      setCurrentTime(video.currentTime);
    };

    video.addEventListener('timeupdate', handleTimeUpdate);
    return () => video.removeEventListener('timeupdate', handleTimeUpdate);
  }, [transcription]);

  const fetchData = async () => {
    try {
      const [transRes, notesRes, annotationsRes] = await Promise.all([
        axios.get(`${API}/transcriptions/${id}`),
        axios.get(`${API}/notes/${id}`),
        axios.get(`${API}/annotations/${id}`),
      ]);
      setTranscription(transRes.data);
      setNotes(notesRes.data);
      setAnnotations(annotationsRes.data);
    } catch (error) {
      toast.error('Failed to load transcription');
      navigate('/');
    } finally {
      setLoading(false);
    }
  };

  const seekToTime = (time) => {
    console.log('Seeking to time:', time, 'seconds');
    if (videoRef.current) {
      console.log('Video/Audio element found:', videoRef.current);
      try {
        videoRef.current.currentTime = time;
        console.log('Current time set to:', videoRef.current.currentTime);
        videoRef.current.play().then(() => {
          console.log('Playback started successfully');
        }).catch((error) => {
          console.error('Play failed:', error);
        });
      } catch (error) {
        console.error('Seek failed:', error);
      }
    } else {
      console.error('Video/Audio ref is null');
    }
  };

  const handleAddNote = async () => {
    if (!newNote.trim()) return;

    try {
      const response = await axios.post(`${API}/notes`, {
        transcription_id: id,
        content: newNote,
        timestamp: currentTime,
      });
      setNotes([...notes, response.data]);
      setNewNote('');
      toast.success('Note added');
    } catch (error) {
      toast.error('Failed to add note');
    }
  };

  const handleDeleteNote = async (noteId) => {
    try {
      await axios.delete(`${API}/notes/${noteId}`);
      setNotes(notes.filter((n) => n.id !== noteId));
      toast.success('Note deleted');
    } catch (error) {
      toast.error('Failed to delete note');
    }
  };

  const handleDeleteTranscription = async () => {
    console.log('Delete transcription button clicked');
    
    if (!window.confirm('Are you sure you want to delete this transcription? This action cannot be undone.')) {
      console.log('Delete cancelled by user');
      return;
    }

    console.log('Attempting to delete transcription:', id);
    try {
      await axios.delete(`${API}/transcriptions/${id}`);
      toast.success('Transcription deleted');
      console.log('Transcription deleted, navigating to dashboard');
      navigate('/');
    } catch (error) {
      console.error('Failed to delete transcription:', error);
      toast.error('Failed to delete transcription');
    }
  };

  const handleMergeAllSpeakers = async () => {
    if (!window.confirm('Merge all speakers into Speaker 1? This will treat the entire transcription as a single speaker.')) {
      return;
    }

    try {
      // Update all segments to Speaker 1
      for (const segment of transcription.segments) {
        await axios.put(`${API}/transcriptions/${id}/speaker`, {
          segment_id: segment.id,
          speaker: 'Speaker 1',
        });
      }
      
      // Refresh the page
      await fetchData();
      toast.success('All speakers merged into Speaker 1');
    } catch (error) {
      toast.error('Failed to merge speakers');
    }
  };

  const handleUpdateSpeaker = async (segmentId) => {
    if (!speakerName.trim()) return;

    try {
      if (applyToAll) {
        // Update ALL segments with the same speaker label
        console.log(`Updating all segments with speaker "${originalSpeakerLabel}" to "${speakerName}"`);
        
        const segmentsToUpdate = transcription.segments.filter(
          seg => seg.speaker === originalSpeakerLabel
        );
        
        for (const segment of segmentsToUpdate) {
          await axios.put(`${API}/transcriptions/${id}/speaker`, {
            segment_id: segment.id,
            speaker: speakerName,
          });
        }
        
        toast.success(`Updated all "${originalSpeakerLabel}" to "${speakerName}"`);
      } else {
        // Update only this segment
        await axios.put(`${API}/transcriptions/${id}/speaker`, {
          segment_id: segmentId,
          speaker: speakerName,
        });
        
        toast.success('Speaker updated');
      }

      // Refresh transcription data
      await fetchData();
      setEditingSpeaker(null);
      setSpeakerName('');
      setApplyToAll(true);
    } catch (error) {
      console.error('Failed to update speaker:', error);
      toast.error('Failed to update speaker');
    }
  };

  const handleSegmentTextChange = (segmentId, newText) => {
    // Update local state immediately
    const updatedSegments = transcription.segments.map(seg => 
      seg.id === segmentId ? { ...seg, text: newText } : seg
    );
    setTranscription({ ...transcription, segments: updatedSegments });

    // Clear existing timeout
    if (autoSaveTimeoutRef.current) {
      clearTimeout(autoSaveTimeoutRef.current);
    }

    // Set new timeout for auto-save (5 seconds after editing ends)
    autoSaveTimeoutRef.current = setTimeout(() => {
      saveTranscription(updatedSegments);
    }, 5000);
  };

  const saveTranscription = async (segments) => {
    try {
      await axios.put(`${API}/transcriptions/${id}`, {
        segments: segments
      });
      toast.success('Changes saved');
    } catch (error) {
      console.error('Failed to save transcription:', error);
      toast.error('Failed to save changes');
    }
  };

  const handleTextSelection = () => {
    const selection = window.getSelection();
    const text = selection.toString().trim();

    if (text) {
      setSelectedText({
        text,
        range: selection.getRangeAt(0),
      });
    }
  };

  const handleHighlight = async () => {
    if (!selectedText) return;

    // Find which segment contains the selected text
    const segment = transcription.segments.find((s) => s.text.includes(selectedText.text));
    if (!segment) {
      toast.error('Could not find segment');
      return;
    }

    // Calculate proper offsets
    const startOffset = segment.text.indexOf(selectedText.text);
    if (startOffset === -1) {
      toast.error('Could not locate text in segment');
      return;
    }
    const endOffset = startOffset + selectedText.text.length;

    try {
      const response = await axios.post(`${API}/annotations`, {
        transcription_id: id,
        segment_id: segment.id,
        text: selectedText.text,
        start_offset: startOffset,
        end_offset: endOffset,
        annotation_type: 'highlight',
        color: '#fbbf24',
      });
      setAnnotations([...annotations, response.data]);
      toast.success('Text highlighted');
      setSelectedText(null);
      window.getSelection().removeAllRanges();
    } catch (error) {
      toast.error('Failed to highlight text');
    }
  };

  const handleStrikethrough = async () => {
    if (!selectedText) return;

    // Find which segment contains the selected text
    const segment = transcription.segments.find((s) => s.text.includes(selectedText.text));
    if (!segment) {
      toast.error('Could not find segment');
      return;
    }

    // Calculate proper offsets
    const startOffset = segment.text.indexOf(selectedText.text);
    if (startOffset === -1) {
      toast.error('Could not locate text in segment');
      return;
    }
    const endOffset = startOffset + selectedText.text.length;

    try {
      const response = await axios.post(`${API}/annotations`, {
        transcription_id: id,
        segment_id: segment.id,
        text: selectedText.text,
        start_offset: startOffset,
        end_offset: endOffset,
        annotation_type: 'strikethrough',
        color: '#ef4444',  // Red color for strikethrough
      });
      setAnnotations([...annotations, response.data]);
      toast.success('Text marked with strikethrough');
      setSelectedText(null);
      window.getSelection().removeAllRanges();
    } catch (error) {
      toast.error('Failed to apply strikethrough');
    }
  };

  const handleDeleteAnnotation = async (annotationId) => {
    try {
      await axios.delete(`${API}/annotations/${annotationId}`);
      setAnnotations(annotations.filter(a => a.id !== annotationId));
      toast.success('Annotation deleted');
    } catch (error) {
      toast.error('Failed to delete annotation');
    }
  };

  const formatTime = (seconds) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const isSegmentActive = (segment) => {
    return currentTime >= segment.start && currentTime <= segment.end;
  };

  const isTextHighlighted = (segmentId, text) => {
    return annotations.some((a) => a.segment_id === segmentId && a.text === text);
  };

  const getAnnotationsForSegment = (segmentId) => {
    return annotations.filter((a) => a.segment_id === segmentId);
  };

  const isWordInAnnotation = (word, annotation, segmentText) => {
    // Check if this specific word is part of the annotation
    // by finding the word's position in the segment text
    const wordIndex = segmentText.indexOf(word.text);
    if (wordIndex === -1) return false;
    
    // Check if the annotation text contains this word at the right position
    const annotationStartInSegment = segmentText.indexOf(annotation.text);
    const annotationEndInSegment = annotationStartInSegment + annotation.text.length;
    
    const wordEndIndex = wordIndex + word.text.length;
    
    // Word is in annotation if it's within the annotation's range
    return wordIndex >= annotationStartInSegment && wordEndIndex <= annotationEndInSegment;
  };

  const renderWordWithAnnotations = (word, wordIdx, segment) => {
    const segmentAnnotations = getAnnotationsForSegment(segment.id);
    
    // Build the segment text to check positions
    const segmentText = segment.words.map(w => w.text).join(' ');
    const wordPositionInText = segment.words.slice(0, wordIdx).map(w => w.text).join(' ').length + (wordIdx > 0 ? 1 : 0);
    
    // Check if this word is part of any annotation
    let appliedAnnotation = null;
    for (const annotation of segmentAnnotations) {
      const annotationStartInSegment = segmentText.indexOf(annotation.text);
      const annotationEndInSegment = annotationStartInSegment + annotation.text.length;
      
      const wordEndPosition = wordPositionInText + word.text.length;
      
      if (wordPositionInText >= annotationStartInSegment && wordEndPosition <= annotationEndInSegment) {
        appliedAnnotation = annotation;
        break;
      }
    }
    
    let className = "hover:bg-indigo-100 hover:text-indigo-700 cursor-pointer rounded px-0.5 transition-colors";
    
    if (appliedAnnotation) {
      if (appliedAnnotation.annotation_type === 'strikethrough') {
        className += " line-through text-red-600 bg-red-50";
      } else if (appliedAnnotation.annotation_type === 'highlight') {
        className += " bg-yellow-200";
      }
    }
    
    return (
      <span
        key={wordIdx}
        onClick={() => {
          console.log('Word clicked:', word.text, 'at', word.start);
          seekToTime(word.start);
        }}
        className={className}
        title={`Jump to ${formatTime(word.start)}`}
      >
        {word.text}
        {wordIdx < segment.words.length - 1 ? ' ' : ''}
      </span>
    );
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-900">
        <div className="text-white text-xl">Loading...</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-50" data-testid="transcription-page">
      {/* Header */}
      <header className="bg-white shadow-sm border-b sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 flex items-center justify-between">
          <div className="flex items-center gap-4">
            <Button
              data-testid="back-button"
              variant="ghost"
              onClick={() => navigate('/')}
              className="flex items-center gap-2"
            >
              <ArrowLeft className="w-4 h-4" />
              Back
            </Button>
            <div>
              <h1 className="text-xl font-bold text-gray-900">{transcription.filename}</h1>
              <p className="text-sm text-gray-600">
                {formatTime(transcription.duration)} • {transcription.language.toUpperCase()}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant={isEditMode ? "default" : "outline"}
              onClick={async () => {
                if (isEditMode) {
                  console.log('Starting save process...');
                  
                  // Save before exiting
                  const updatedSegments = transcription.segments.map(seg => {
                    const element = document.querySelector(`[data-segment-id="${seg.id}"]`);
                    if (element && element.textContent) {
                      console.log(`Segment ${seg.id}: "${element.textContent}"`);
                      return { ...seg, text: element.textContent };
                    }
                    return seg;
                  });
                  
                  console.log('Sending to server:', updatedSegments.length, 'segments');
                  
                  try {
                    // Clear words array so edited text displays instead
                    const segmentsForSave = updatedSegments.map(seg => ({
                      ...seg,
                      words: [] // Clear words array to force display of edited text
                    }));
                    
                    const response = await axios.put(`${API}/transcriptions/${id}`, {
                      segments: segmentsForSave
                    });
                    console.log('Server response:', response.status, response.data);
                    
                    // Update state with cleared words array
                    setTranscription({ ...transcription, segments: segmentsForSave });
                    
                    toast.success('Changes saved');
                    setIsEditMode(false);
                  } catch (error) {
                    console.error('Save error:', error);
                    toast.error(`Failed to save: ${error.message}`);
                  }
                } else {
                  setIsEditMode(true);
                }
              }}
              className="flex items-center gap-2"
            >
              <Edit2 className="w-4 h-4" />
              {isEditMode ? 'Save & Exit' : 'Edit Mode'}
            </Button>
            {isEditMode && (
              <Button
                type="button"
                variant="default"
                onClick={async () => {
                  // Collect text from contentEditable elements using data attributes
                  const updatedSegments = transcription.segments.map(seg => {
                    const element = document.querySelector(`[data-segment-id="${seg.id}"]`);
                    if (element && element.textContent) {
                      return { ...seg, text: element.textContent };
                    }
                    return seg;
                  });
                  
                  // Save immediately
                  try {
                    await axios.put(`${API}/transcriptions/${id}`, {
                      segments: updatedSegments
                    });
                    setTranscription({ ...transcription, segments: updatedSegments });
                    toast.success('All changes saved');
                  } catch (error) {
                    console.error('Save error:', error);
                    toast.error('Failed to save changes');
                  }
                }}
                className="flex items-center gap-2 bg-green-600 hover:bg-green-700"
              >
                <Save className="w-4 h-4" />
                Save All Changes
              </Button>
            )}
            <Button
              type="button"
              data-testid="delete-transcription-button"
              variant="ghost"
              onClick={handleDeleteTranscription}
              className="flex items-center gap-2 text-red-600 hover:text-red-700 hover:bg-red-50"
            >
              <Trash2 className="w-4 h-4" />
              Delete
            </Button>
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
        <div className="grid grid-cols-12 gap-6">
          {/* Left Column - Media Player, Annotation Tools & Notes - STICKY */}
          <div className="col-span-12 lg:col-span-3">
            <div className="sticky top-24 space-y-4 max-h-[calc(100vh-120px)] overflow-y-auto">
              {/* Media Player */}
              <Card className="p-4 bg-slate-900" data-testid="media-player">
              {transcription.file_url.match(/\.(mp4|mov|avi|mkv)$/i) ? (
                <video
                  ref={videoRef}
                  src={`${BACKEND_URL}${transcription.file_url}`}
                  controls
                  className="w-full rounded-lg"
                  data-testid="video-player"
                />
              ) : (
                <audio
                  ref={videoRef}
                  src={`${BACKEND_URL}${transcription.file_url}`}
                  controls
                  className="w-full"
                  data-testid="audio-player"
                />
              )}
            </Card>

            {/* Annotation Tools */}
            <Card className="p-4" data-testid="annotation-tools">
              <h3 className="text-sm font-semibold text-gray-900 mb-3">Text Annotation</h3>
              {selectedText ? (
                <div className="space-y-2">
                  <p className="text-xs text-gray-600 mb-2">
                    Selected: "{selectedText.text.substring(0, 50)}{selectedText.text.length > 50 ? '...' : ''}"
                  </p>
                  <Button
                    data-testid="highlight-button"
                    onClick={handleHighlight}
                    className="w-full bg-yellow-500 hover:bg-yellow-600 text-white text-sm"
                    size="sm"
                  >
                    <Highlighter className="w-4 h-4 mr-2" />
                    Highlight
                  </Button>
                  <Button
                    data-testid="strikethrough-button"
                    onClick={handleStrikethrough}
                    className="w-full bg-red-500 hover:bg-red-600 text-white text-sm"
                    size="sm"
                  >
                    <Strikethrough className="w-4 h-4 mr-2" />
                    Strikethrough
                  </Button>
                </div>
              ) : (
                <p className="text-xs text-gray-500">
                  Select text in the transcription to highlight or strikethrough
                </p>
              )}
            </Card>

            {/* Notes Panel */}
            <Card className="p-4" data-testid="notes-panel">
              <div className="flex items-center gap-2 mb-4">
                <StickyNote className="w-5 h-5 text-indigo-600" />
                <h2 className="text-lg font-semibold text-gray-900">Notes</h2>
              </div>

              {/* Add Note */}
              <div className="space-y-2 mb-4">
                <Input
                  data-testid="new-note-input"
                  placeholder="Add a note..."
                  value={newNote}
                  onChange={(e) => setNewNote(e.target.value)}
                  onKeyPress={(e) => e.key === 'Enter' && handleAddNote()}
                />
                <Button
                  data-testid="add-note-button"
                  onClick={handleAddNote}
                  className="w-full bg-indigo-600 hover:bg-indigo-700 text-white"
                  size="sm"
                >
                  <Plus className="w-4 h-4 mr-2" />
                  Add Note
                </Button>
              </div>

              {/* Notes List */}
              <div className="space-y-2">
                {notes.length === 0 ? (
                  <p className="text-sm text-gray-500 text-center py-4">No notes yet</p>
                ) : (
                  notes.map((note) => (
                    <div
                      key={note.id}
                      data-testid={`note-${note.id}`}
                      className="p-3 bg-yellow-50 border border-yellow-200 rounded-lg group hover:shadow-md transition"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-sm text-gray-700 flex-1">{note.content}</p>
                        <Button
                          data-testid={`delete-note-${note.id}`}
                          variant="ghost"
                          size="icon"
                          className="h-6 w-6 opacity-0 group-hover:opacity-100 transition"
                          onClick={() => handleDeleteNote(note.id)}
                        >
                          <Trash2 className="w-3 h-3" />
                        </Button>
                      </div>
                      {note.timestamp && (
                        <button
                          onClick={() => seekToTime(note.timestamp)}
                          className="text-xs text-indigo-600 hover:underline mt-1"
                        >
                          {formatTime(note.timestamp)}
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </Card>
            </div>
          </div>

          {/* Main Content - Right Side */}
          <div className="col-span-12 lg:col-span-9 space-y-6">
            {/* Transcription */}
            <Card className="p-6" data-testid="transcription-panel">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-xl font-semibold text-gray-900">Transcription</h2>
                <Button
                  data-testid="merge-speakers-button"
                  variant="outline"
                  size="sm"
                  onClick={handleMergeAllSpeakers}
                  className="text-sm"
                >
                  Merge All to Single Speaker
                </Button>
              </div>
              <div className="space-y-3" onMouseUp={handleTextSelection}>
                {displaySegments.map((segment) => (
                  <div
                    key={segment.id}
                    data-testid={`segment-${segment.id}`}
                    className={`p-3 rounded-lg border transition-all ${
                      isSegmentActive(segment) 
                        ? 'bg-blue-50 border-blue-500 shadow-sm' 
                        : 'bg-gray-50 border-gray-200 hover:bg-gray-100'
                    }`}
                  >
                    <div className="flex items-center gap-3 mb-2">
                      {editingSpeaker === segment.id ? (
                        <div className="flex flex-col gap-2 flex-1">
                          <div className="flex items-center gap-2">
                            <Input
                              data-testid={`speaker-input-${segment.id}`}
                              value={speakerName}
                              onChange={(e) => setSpeakerName(e.target.value)}
                              placeholder="Speaker name"
                              className="w-48 h-8"
                              autoFocus
                              onKeyPress={(e) => {
                                if (e.key === 'Enter') {
                                  handleUpdateSpeaker(segment.id);
                                }
                              }}
                            />
                            <Button
                              data-testid={`save-speaker-${segment.id}`}
                              size="sm"
                              onClick={() => handleUpdateSpeaker(segment.id)}
                              className="bg-indigo-600 hover:bg-indigo-700 text-white"
                            >
                              <Save className="w-3 h-3 mr-1" />
                              Save
                            </Button>
                          </div>
                          <div className="flex items-center gap-2">
                            <input
                              type="checkbox"
                              id={`apply-all-${segment.id}`}
                              checked={applyToAll}
                              onChange={(e) => setApplyToAll(e.target.checked)}
                              className="w-4 h-4 text-indigo-600 rounded border-gray-300 focus:ring-indigo-500"
                            />
                            <label 
                              htmlFor={`apply-all-${segment.id}`}
                              className="text-sm text-gray-700 cursor-pointer"
                            >
                              Apply to all <span className="font-semibold text-indigo-600">{originalSpeakerLabel}</span> segments
                            </label>
                          </div>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-indigo-600">{segment.speaker}</span>
                          <Button
                            data-testid={`edit-speaker-${segment.id}`}
                            variant="ghost"
                            size="icon"
                            className="h-6 w-6"
                            onClick={() => {
                              setEditingSpeaker(segment.id);
                              setSpeakerName(segment.speaker);
                              setOriginalSpeakerLabel(segment.speaker);
                              setApplyToAll(true);
                            }}
                          >
                            <Edit2 className="w-3 h-3" />
                          </Button>
                        </div>
                      )}
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        data-testid={`timestamp-${segment.id}`}
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          console.log('Timestamp button clicked! Seeking to:', segment.start);
                          seekToTime(segment.start);
                        }}
                        className="text-xs font-medium text-indigo-600 hover:bg-indigo-50 border-indigo-300 cursor-pointer"
                      >
                        🎵 {formatTime(segment.start)}
                      </Button>
                    </div>
                    {isEditMode ? (
                      // Edit mode - simple contentEditable for plain text editing
                      <div
                        data-segment-id={segment.id}
                        contentEditable={true}
                        suppressContentEditableWarning={true}
                        onBlur={(e) => {
                          handleSegmentTextChange(segment.id, e.currentTarget.textContent);
                        }}
                        className="text-gray-700 leading-relaxed outline-none bg-blue-50 p-2 rounded border border-blue-300 cursor-text"
                      >
                        {segment.text}
                      </div>
                    ) : (
                      // Display mode - shows annotations
                      <div>
                        <p 
                          className="text-gray-700 leading-relaxed"
                          onMouseUp={handleTextSelection}
                        >
                          {segment.words && segment.words.length > 0 ? (
                            // Render word-level clickable text with annotations
                            segment.words.map((word, wordIdx) => renderWordWithAnnotations(word, wordIdx, segment))
                          ) : (
                            // Fallback to plain text if no word data
                            segment.text
                          )}
                        </p>
                        
                        {/* Annotation badges with delete buttons */}
                        {getAnnotationsForSegment(segment.id).length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-2">
                            {getAnnotationsForSegment(segment.id).map((annotation) => (
                              <div
                                key={annotation.id}
                                className={`inline-flex items-center gap-1 px-2 py-1 rounded text-xs ${
                                  annotation.annotation_type === 'highlight' 
                                    ? 'bg-yellow-100 text-yellow-900 border border-yellow-300' 
                                    : 'bg-red-50 text-red-900 border border-red-300'
                                }`}
                              >
                                <span className="truncate max-w-[150px]" title={annotation.text}>
                                  {annotation.text}
                                </span>
                                <button
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleDeleteAnnotation(annotation.id);
                                  }}
                                  className="hover:bg-black/10 rounded p-0.5 transition-colors"
                                  title="Delete annotation"
                                >
                                  ✕
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
};

export default TranscriptionPage;
