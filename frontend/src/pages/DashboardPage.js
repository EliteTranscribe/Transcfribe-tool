import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { useNavigate } from 'react-router-dom';
import { API } from '../App';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import { Progress } from '../components/ui/progress';
import { toast } from 'sonner';
import { Upload, FileAudio, Clock, Trash2, LogOut, Loader2, Download, FileText, FileType } from 'lucide-react';

const DashboardPage = ({ user, onLogout }) => {
  const [transcriptions, setTranscriptions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadStatus, setUploadStatus] = useState('');
  const fileInputRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    fetchTranscriptions();
  }, []);

  const fetchTranscriptions = async () => {
    try {
      const response = await axios.get(`${API}/transcriptions`);
      setTranscriptions(response.data);
    } catch (error) {
      toast.error('Failed to load transcriptions');
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);

    setUploading(true);
    setUploadProgress(0);
    setUploadStatus('Uploading file...');

    try {
      const response = await axios.post(`${API}/transcriptions/upload`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (progressEvent) => {
          const percentCompleted = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          setUploadProgress(percentCompleted);
          if (percentCompleted === 100) {
            setUploadStatus('Processing audio...');
          }
        },
      });
      
      setUploadStatus('Transcribing with AI...');
      toast.success('File uploaded and transcribed successfully!');
      
      // Add a small delay to show the success message
      setTimeout(() => {
        navigate(`/transcription/${response.data.transcription_id}`);
      }, 500);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Upload failed');
      setUploadProgress(0);
      setUploadStatus('');
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id) => {
    console.log('Delete button clicked for ID:', id);
    
    if (!window.confirm('Are you sure you want to delete this transcription?')) {
      console.log('Delete cancelled by user');
      return;
    }

    console.log('Attempting to delete transcription:', id);
    try {
      await axios.delete(`${API}/transcriptions/${id}`);
      setTranscriptions(transcriptions.filter((t) => t.id !== id));
      toast.success('Transcription deleted');
      console.log('Transcription deleted successfully');
    } catch (error) {
      console.error('Delete failed:', error);
      toast.error('Failed to delete transcription');
    }
  };

  const handleDownload = async (id, format) => {
    console.log('Download started:', format, 'for ID:', id);
    toast.info(`Preparing ${format.toUpperCase()} download...`);
    
    try {
      const response = await axios.get(`${API}/transcriptions/${id}/download/${format}`, {
        responseType: 'blob',
        timeout: 60000 // 60 second timeout
      });
      
      console.log('Response received:', response);
      console.log('Blob size:', response.data.size);
      console.log('Content type:', response.headers['content-type']);
      
      // Ensure we have data
      if (!response.data || response.data.size === 0) {
        throw new Error('Empty file received');
      }
      
      // Create blob with correct MIME type
      const mimeTypes = {
        'txt': 'text/plain',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'pdf': 'application/pdf'
      };
      
      const blob = new Blob([response.data], { type: mimeTypes[format] });
      const url = window.URL.createObjectURL(blob);
      
      // Get filename from Content-Disposition header
      const contentDisposition = response.headers['content-disposition'];
      let filename = `transcription.${format}`;
      if (contentDisposition) {
        const filenameMatch = contentDisposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
        if (filenameMatch && filenameMatch[1]) {
          filename = filenameMatch[1].replace(/['"]/g, '');
        }
      }
      
      console.log('Triggering download:', filename);
      
      // Create and trigger download
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      link.style.display = 'none';
      
      document.body.appendChild(link);
      link.click();
      
      // Cleanup after a delay
      setTimeout(() => {
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
      }, 100);
      
      console.log('Download triggered successfully');
      toast.success(`✅ ${filename} downloaded! Check your Downloads folder.`, {
        duration: 5000
      });
    } catch (error) {
      console.error('Download failed:', error);
      console.error('Error details:', error.response);
      toast.error(`Failed to download ${format.toUpperCase()}: ${error.message}`);
    }
  };

  const formatDuration = (seconds) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const formatDate = (dateString) => {
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-50">
      {/* Header */}
      <header className="bg-white shadow-sm border-b">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Elite TranscribeHub</h1>
            <p className="text-sm text-gray-600">Welcome back, {user.username}</p>
          </div>
          <Button
            data-testid="logout-button"
            variant="ghost"
            onClick={onLogout}
            className="flex items-center gap-2 text-gray-600 hover:text-gray-900"
          >
            <LogOut className="w-4 h-4" />
            Logout
          </Button>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Upload Section */}
        <Card className="p-8 mb-8 bg-gradient-to-br from-indigo-500 to-purple-600 border-0 shadow-xl">
          <div className="text-center text-white space-y-4">
            <div className="flex justify-center">
              <div className="p-4 bg-white/20 rounded-full backdrop-blur-sm">
                <Upload className="w-12 h-12" />
              </div>
            </div>
            <h2 className="text-3xl font-bold">Upload Audio or Video</h2>
            <p className="text-indigo-100 text-lg">Support for MP3, MP4, M4A, AIFF, WAV, and more</p>
            
            {uploading ? (
              <div className="space-y-4">
                <div className="flex items-center justify-center gap-3">
                  <Loader2 className="w-6 h-6 animate-spin" />
                  <span className="text-lg font-semibold">{uploadStatus}</span>
                </div>
                
                {/* Progress Bar */}
                <div className="max-w-md mx-auto">
                  <div className="w-full bg-white/30 rounded-full h-3 overflow-hidden">
                    <div
                      className="bg-white h-full rounded-full transition-all duration-300 ease-out flex items-center justify-end pr-2"
                      style={{ width: `${uploadProgress}%` }}
                    >
                      {uploadProgress > 0 && (
                        <span className="text-xs font-bold text-indigo-600">{uploadProgress}%</span>
                      )}
                    </div>
                  </div>
                  <p className="text-sm text-indigo-100 mt-2">
                    {uploadProgress < 100 ? 'Uploading...' : 'Processing your file with AI...'}
                  </p>
                </div>
              </div>
            ) : (
              <>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="audio/*,video/*,.mp3,.mp4,.m4a,.aiff,.wav,.aif,.flac,.ogg"
                  onChange={handleFileUpload}
                  className="hidden"
                  data-testid="file-input"
                />
                <Button
                  data-testid="upload-button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={uploading}
                  className="bg-white text-indigo-600 hover:bg-indigo-50 px-8 py-6 text-lg font-semibold rounded-xl shadow-lg"
                >
                  Choose File
                </Button>
              </>
            )}
          </div>
        </Card>

        {/* Transcriptions List */}
        <div className="space-y-4">
          <h2 className="text-2xl font-bold text-gray-900">Your Transcriptions</h2>

          {loading ? (
            <div className="text-center py-12">
              <Loader2 className="w-8 h-8 animate-spin mx-auto text-indigo-600" />
            </div>
          ) : transcriptions.length === 0 ? (
            <Card className="p-12 text-center">
              <FileAudio className="w-16 h-16 mx-auto text-gray-400 mb-4" />
              <p className="text-gray-600 text-lg">No transcriptions yet. Upload your first file!</p>
            </Card>
          ) : (
            <div className="grid gap-4" data-testid="transcriptions-list">
              {transcriptions.map((transcription) => (
                <Card
                  key={transcription.id}
                  className="p-6 hover:shadow-lg transition group"
                  data-testid={`transcription-card-${transcription.id}`}
                >
                  <div className="flex items-center justify-between gap-4">
                    <div 
                      className="flex-1 cursor-pointer"
                      onClick={() => navigate(`/transcription/${transcription.id}`)}
                    >
                      <h3 className="text-lg font-semibold text-gray-900 mb-2 group-hover:text-indigo-600 transition">
                        {transcription.filename}
                      </h3>
                      <div className="flex items-center gap-4 text-sm text-gray-600">
                        <div className="flex items-center gap-1">
                          <Clock className="w-4 h-4" />
                          {formatDuration(transcription.duration)}
                        </div>
                        <span>•</span>
                        <span>{transcription.language.toUpperCase()}</span>
                        <span>•</span>
                        <span>{formatDate(transcription.created_at)}</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      {/* Download Dropdown */}
                      <div className="relative group">
                        <button
                          type="button"
                          data-testid={`download-button-${transcription.id}`}
                          className="p-2 text-gray-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-md transition-colors"
                        >
                          <Download className="w-5 h-5" />
                        </button>
                        
                        {/* Dropdown Menu */}
                        <div className="absolute right-0 mt-1 w-40 bg-white rounded-lg shadow-lg border border-gray-200 opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all z-10">
                          <div className="py-1">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDownload(transcription.id, 'txt');
                              }}
                              className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-600 flex items-center gap-2"
                            >
                              <FileText className="w-4 h-4" />
                              Download TXT
                            </button>
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDownload(transcription.id, 'docx');
                              }}
                              className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-600 flex items-center gap-2"
                            >
                              <FileType className="w-4 h-4" />
                              Download DOCX
                            </button>
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDownload(transcription.id, 'pdf');
                              }}
                              className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-600 flex items-center gap-2"
                            >
                              <FileType className="w-4 h-4" />
                              Download PDF
                            </button>
                          </div>
                        </div>
                      </div>
                      
                      {/* Delete Button */}
                      <button
                        type="button"
                        data-testid={`delete-button-${transcription.id}`}
                        onClick={() => handleDelete(transcription.id)}
                        className="p-2 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-md transition-colors"
                      >
                        <Trash2 className="w-5 h-5" />
                      </button>
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default DashboardPage;
