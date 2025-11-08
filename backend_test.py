import requests
import sys
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

class OAuthTranscriptionAPITester:
    def __init__(self, base_url="https://transcript-hub-2.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.session_token = None
        self.user_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name, success, details=""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
        
        result = {
            "test": name,
            "success": success,
            "details": details,
            "timestamp": datetime.now().isoformat()
        }
        self.test_results.append(result)
        
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} - {name}")
        if details:
            print(f"    Details: {details}")

    def run_test(self, name, method, endpoint, expected_status, data=None, files=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        headers = {'Content-Type': 'application/json'}
        if self.session_token:
            headers['Authorization'] = f'Bearer {self.session_token}'

        try:
            if method == 'GET':
                response = requests.get(url, headers=headers)
            elif method == 'POST':
                if files:
                    # Remove Content-Type for file uploads
                    headers.pop('Content-Type', None)
                    response = requests.post(url, files=files, headers=headers)
                else:
                    response = requests.post(url, json=data, headers=headers)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers)

            success = response.status_code == expected_status
            details = f"Status: {response.status_code}"
            
            if not success:
                details += f" (Expected: {expected_status})"
                try:
                    error_data = response.json()
                    details += f", Error: {error_data.get('detail', 'Unknown error')}"
                except:
                    details += f", Response: {response.text[:200]}"

            self.log_test(name, success, details)
            
            if success:
                try:
                    return True, response.json()
                except:
                    return True, {}
            else:
                return False, {}

        except Exception as e:
            self.log_test(name, False, f"Exception: {str(e)}")
            return False, {}

    def test_user_registration(self):
        """Test user registration"""
        timestamp = datetime.now().strftime('%H%M%S')
        user_data = {
            "username": f"testuser_{timestamp}",
            "email": f"test_{timestamp}@example.com",
            "password": "TestPass123!"
        }
        
        success, response = self.run_test(
            "User Registration",
            "POST",
            "auth/register",
            200,
            data=user_data
        )
        
        if success and 'access_token' in response:
            self.token = response['access_token']
            self.user_id = response['user']['id']
            return True
        return False

    def test_user_login(self):
        """Test user login with existing credentials"""
        # First register a user
        timestamp = datetime.now().strftime('%H%M%S')
        user_data = {
            "username": f"loginuser_{timestamp}",
            "email": f"login_{timestamp}@example.com",
            "password": "LoginPass123!"
        }
        
        # Register
        success, _ = self.run_test(
            "User Registration for Login Test",
            "POST",
            "auth/register",
            200,
            data=user_data
        )
        
        if not success:
            return False
        
        # Now test login
        login_data = {
            "email": user_data["email"],
            "password": user_data["password"]
        }
        
        success, response = self.run_test(
            "User Login",
            "POST",
            "auth/login",
            200,
            data=login_data
        )
        
        return success and 'access_token' in response

    def test_get_current_user(self):
        """Test getting current user info"""
        if not self.token:
            self.log_test("Get Current User", False, "No auth token available")
            return False
            
        success, response = self.run_test(
            "Get Current User",
            "GET",
            "auth/me",
            200
        )
        
        return success and 'id' in response

    def test_file_upload_transcription(self):
        """Test file upload and transcription"""
        if not self.token:
            self.log_test("File Upload", False, "No auth token available")
            return False, None
        
        # Create a small test audio file (silence)
        test_file_path = "/tmp/test_audio.wav"
        
        # Create a minimal WAV file (1 second of silence)
        import wave
        import struct
        
        try:
            with wave.open(test_file_path, 'w') as wav_file:
                wav_file.setnchannels(1)  # mono
                wav_file.setsampwidth(2)  # 16-bit
                wav_file.setframerate(16000)  # 16kHz
                
                # 1 second of silence
                frames = [0] * 16000
                wav_file.writeframes(struct.pack('<' + 'h' * len(frames), *frames))
            
            # Upload the file
            with open(test_file_path, 'rb') as f:
                files = {'file': ('test_audio.wav', f, 'audio/wav')}
                success, response = self.run_test(
                    "File Upload and Transcription",
                    "POST",
                    "transcriptions/upload",
                    200,
                    files=files
                )
            
            # Clean up
            os.unlink(test_file_path)
            
            if success and 'transcription_id' in response:
                return True, response['transcription_id']
            return False, None
            
        except Exception as e:
            self.log_test("File Upload", False, f"Failed to create test file: {str(e)}")
            return False, None

    def test_get_transcriptions(self):
        """Test getting user's transcriptions"""
        if not self.token:
            self.log_test("Get Transcriptions", False, "No auth token available")
            return False
            
        success, response = self.run_test(
            "Get Transcriptions List",
            "GET",
            "transcriptions",
            200
        )
        
        return success and isinstance(response, list)

    def test_get_single_transcription(self, transcription_id):
        """Test getting a single transcription"""
        if not self.token or not transcription_id:
            self.log_test("Get Single Transcription", False, "No auth token or transcription ID")
            return False
            
        success, response = self.run_test(
            "Get Single Transcription",
            "GET",
            f"transcriptions/{transcription_id}",
            200
        )
        
        return success and 'id' in response

    def test_update_speaker(self, transcription_id):
        """Test updating speaker information"""
        if not self.token or not transcription_id:
            self.log_test("Update Speaker", False, "No auth token or transcription ID")
            return False
            
        speaker_data = {
            "segment_id": 0,
            "speaker": "Test Speaker"
        }
        
        success, response = self.run_test(
            "Update Speaker",
            "PUT",
            f"transcriptions/{transcription_id}/speaker",
            200,
            data=speaker_data
        )
        
        return success

    def test_create_note(self, transcription_id):
        """Test creating a note"""
        if not self.token or not transcription_id:
            self.log_test("Create Note", False, "No auth token or transcription ID")
            return False, None
            
        note_data = {
            "transcription_id": transcription_id,
            "content": "This is a test note",
            "timestamp": 5.0
        }
        
        success, response = self.run_test(
            "Create Note",
            "POST",
            "notes",
            200,
            data=note_data
        )
        
        if success and 'id' in response:
            return True, response['id']
        return False, None

    def test_get_notes(self, transcription_id):
        """Test getting notes for a transcription"""
        if not self.token or not transcription_id:
            self.log_test("Get Notes", False, "No auth token or transcription ID")
            return False
            
        success, response = self.run_test(
            "Get Notes",
            "GET",
            f"notes/{transcription_id}",
            200
        )
        
        return success and isinstance(response, list)

    def test_create_annotation(self, transcription_id):
        """Test creating an annotation"""
        if not self.token or not transcription_id:
            self.log_test("Create Annotation", False, "No auth token or transcription ID")
            return False, None
            
        annotation_data = {
            "transcription_id": transcription_id,
            "segment_id": 0,
            "text": "highlighted text",
            "start_offset": 0,
            "end_offset": 16,
            "color": "#fbbf24"
        }
        
        success, response = self.run_test(
            "Create Annotation",
            "POST",
            "annotations",
            200,
            data=annotation_data
        )
        
        if success and 'id' in response:
            return True, response['id']
        return False, None

    def test_get_annotations(self, transcription_id):
        """Test getting annotations for a transcription"""
        if not self.token or not transcription_id:
            self.log_test("Get Annotations", False, "No auth token or transcription ID")
            return False
            
        success, response = self.run_test(
            "Get Annotations",
            "GET",
            f"annotations/{transcription_id}",
            200
        )
        
        return success and isinstance(response, list)

    def test_delete_transcription(self, transcription_id):
        """Test deleting a transcription"""
        if not self.token or not transcription_id:
            self.log_test("Delete Transcription", False, "No auth token or transcription ID")
            return False
            
        success, response = self.run_test(
            "Delete Transcription",
            "DELETE",
            f"transcriptions/{transcription_id}",
            200
        )
        
        return success

    def run_all_tests(self):
        """Run all API tests"""
        print("🚀 Starting TranscribeHub API Tests")
        print("=" * 50)
        
        # Authentication tests
        if not self.test_user_registration():
            print("❌ Registration failed, stopping tests")
            return False
            
        self.test_user_login()
        self.test_get_current_user()
        
        # Transcription tests
        upload_success, transcription_id = self.test_file_upload_transcription()
        if not upload_success:
            print("❌ File upload failed, skipping dependent tests")
        else:
            self.test_get_transcriptions()
            self.test_get_single_transcription(transcription_id)
            self.test_update_speaker(transcription_id)
            
            # Notes tests
            note_success, note_id = self.test_create_note(transcription_id)
            self.test_get_notes(transcription_id)
            
            # Annotation tests
            annotation_success, annotation_id = self.test_create_annotation(transcription_id)
            self.test_get_annotations(transcription_id)
            
            # Cleanup - delete transcription
            self.test_delete_transcription(transcription_id)
        
        # Print summary
        print("\n" + "=" * 50)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        
        success_rate = (self.tests_passed / self.tests_run * 100) if self.tests_run > 0 else 0
        print(f"📈 Success Rate: {success_rate:.1f}%")
        
        return self.tests_passed == self.tests_run

def main():
    tester = TranscriptionAPITester()
    success = tester.run_all_tests()
    
    # Save detailed results
    results_file = "/app/backend_test_results.json"
    with open(results_file, 'w') as f:
        json.dump({
            "summary": {
                "total_tests": tester.tests_run,
                "passed_tests": tester.tests_passed,
                "success_rate": (tester.tests_passed / tester.tests_run * 100) if tester.tests_run > 0 else 0,
                "timestamp": datetime.now().isoformat()
            },
            "detailed_results": tester.test_results
        }, f, indent=2)
    
    print(f"\n📄 Detailed results saved to: {results_file}")
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())