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

    def create_test_user_and_session(self):
        """Create test user and session directly in MongoDB using mongosh"""
        try:
            timestamp = int(datetime.now().timestamp() * 1000)  # milliseconds
            
            mongosh_command = f"""
            use('transcribe_hub');
            var userId = 'test-user-{timestamp}';
            var sessionToken = 'test_session_{timestamp}';
            var email = 'test.user.{timestamp}@example.com';
            
            db.users.insertOne({{
              id: userId,
              email: email,
              name: 'Test User OAuth',
              picture: 'https://via.placeholder.com/150',
              created_at: new Date().toISOString()
            }});
            
            db.user_sessions.insertOne({{
              user_id: userId,
              session_token: sessionToken,
              expires_at: new Date(Date.now() + 7*24*60*60*1000).toISOString(),
              created_at: new Date().toISOString()
            }});
            
            print('SESSION_TOKEN:' + sessionToken);
            print('USER_ID:' + userId);
            print('EMAIL:' + email);
            """
            
            result = subprocess.run(
                ['mongosh', '--eval', mongosh_command],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode != 0:
                self.log_test("Create Test User & Session", False, f"mongosh failed: {result.stderr}")
                return False
            
            # Parse output to extract session token and user ID
            output_lines = result.stdout.split('\n')
            for line in output_lines:
                if line.startswith('SESSION_TOKEN:'):
                    self.session_token = line.replace('SESSION_TOKEN:', '')
                elif line.startswith('USER_ID:'):
                    self.user_id = line.replace('USER_ID:', '')
            
            if self.session_token and self.user_id:
                self.log_test("Create Test User & Session", True, f"User ID: {self.user_id}, Session Token: {self.session_token[:20]}...")
                return True
            else:
                self.log_test("Create Test User & Session", False, "Failed to extract session token or user ID")
                return False
                
        except subprocess.TimeoutExpired:
            self.log_test("Create Test User & Session", False, "mongosh command timed out")
            return False
        except Exception as e:
            self.log_test("Create Test User & Session", False, f"Exception: {str(e)}")
            return False

    def test_get_current_user(self):
        """Test getting current user info via OAuth"""
        if not self.session_token:
            self.log_test("Get Current User (OAuth)", False, "No session token available")
            return False
            
        success, response = self.run_test(
            "Get Current User (OAuth)",
            "GET",
            "auth/me",
            200
        )
        
        if success and 'id' in response:
            # Verify the returned user ID matches our test user
            if response['id'] == self.user_id:
                self.log_test("User ID Verification", True, f"Returned user ID matches: {self.user_id}")
            else:
                self.log_test("User ID Verification", False, f"Expected {self.user_id}, got {response['id']}")
            return True
        return False

    def test_file_upload_transcription(self):
        """Test file upload and transcription"""
        if not self.session_token:
            self.log_test("File Upload", False, "No session token available")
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
        if not self.session_token:
            self.log_test("Get Transcriptions", False, "No session token available")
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
        if not self.session_token or not transcription_id:
            self.log_test("Get Single Transcription", False, "No session token or transcription ID")
            return False
            
        success, response = self.run_test(
            "Get Single Transcription",
            "GET",
            f"transcriptions/{transcription_id}",
            200
        )
        
        return success and 'id' in response

    def test_logout(self):
        """Test OAuth logout functionality"""
        if not self.session_token:
            self.log_test("OAuth Logout", False, "No session token available")
            return False
            
        success, response = self.run_test(
            "OAuth Logout",
            "POST",
            "auth/logout",
            200
        )
        
        if success:
            # Test that the session is now invalid
            invalid_success, invalid_response = self.run_test(
                "Verify Session Invalidated",
                "GET",
                "auth/me",
                401  # Should return 401 after logout
            )
            return invalid_success  # Success means we got 401 as expected
        return False

    def test_verify_database_state(self):
        """Verify database collections have correct schema"""
        try:
            # Check users collection for OAuth schema (name field exists, no username/password)
            users_command = """
            use('transcribe_hub');
            var user = db.users.findOne({name: {$exists: true}}, {_id: 0});
            if (user && user.id && user.email && user.name && !user.username && !user.hashed_password) {
                print('USERS_SCHEMA:OK');
            } else {
                print('USERS_SCHEMA:INVALID');
            }
            """
            
            result = subprocess.run(
                ['mongosh', '--eval', users_command],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            users_ok = 'USERS_SCHEMA:OK' in result.stdout
            
            # Check user_sessions collection
            sessions_command = """
            use('transcribe_hub');
            var session = db.user_sessions.findOne({}, {_id: 0});
            if (session && session.user_id && session.session_token && session.expires_at) {
                print('SESSIONS_SCHEMA:OK');
            } else {
                print('SESSIONS_SCHEMA:INVALID');
            }
            """
            
            result = subprocess.run(
                ['mongosh', '--eval', sessions_command],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            sessions_ok = 'SESSIONS_SCHEMA:OK' in result.stdout
            
            if users_ok and sessions_ok:
                self.log_test("Database Schema Verification", True, "Users and sessions collections have correct schema")
                return True
            else:
                details = f"Users schema: {'OK' if users_ok else 'INVALID'}, Sessions schema: {'OK' if sessions_ok else 'INVALID'}"
                self.log_test("Database Schema Verification", False, details)
                return False
                
        except Exception as e:
            self.log_test("Database Schema Verification", False, f"Exception: {str(e)}")
            return False

    def test_update_speaker(self, transcription_id):
        """Test updating speaker information"""
        if not self.session_token or not transcription_id:
            self.log_test("Update Speaker", False, "No session token or transcription ID")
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
        if not self.session_token or not transcription_id:
            self.log_test("Create Note", False, "No session token or transcription ID")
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
        if not self.session_token or not transcription_id:
            self.log_test("Get Notes", False, "No session token or transcription ID")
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
        if not self.session_token or not transcription_id:
            self.log_test("Create Annotation", False, "No session token or transcription ID")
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
        if not self.session_token or not transcription_id:
            self.log_test("Get Annotations", False, "No session token or transcription ID")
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
        if not self.session_token or not transcription_id:
            self.log_test("Delete Transcription", False, "No session token or transcription ID")
            return False
            
        success, response = self.run_test(
            "Delete Transcription",
            "DELETE",
            f"transcriptions/{transcription_id}",
            200
        )
        
        return success

    def run_all_tests(self):
        """Run all OAuth API tests"""
        print("🚀 Starting TranscribeHub OAuth API Tests")
        print("=" * 50)
        
        # Step 1: Create test user and session in MongoDB
        if not self.create_test_user_and_session():
            print("❌ Failed to create test user and session, stopping tests")
            return False
        
        # Step 2: Test OAuth authentication endpoints
        if not self.test_get_current_user():
            print("❌ OAuth authentication failed, stopping tests")
            return False
        
        # Step 3: Test database schema
        self.test_verify_database_state()
        
        # Step 4: Test protected endpoints
        self.test_get_transcriptions()  # Should return empty array for new user
        
        # Step 5: Test transcription functionality (if AssemblyAI is available)
        upload_success, transcription_id = self.test_file_upload_transcription()
        if upload_success and transcription_id:
            self.test_get_transcriptions()  # Should now have one transcription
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
        else:
            print("⚠️  File upload failed (likely AssemblyAI API issue), but continuing with other tests")
        
        # Step 6: Test logout functionality
        self.test_logout()
        
        # Print summary
        print("\n" + "=" * 50)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        
        success_rate = (self.tests_passed / self.tests_run * 100) if self.tests_run > 0 else 0
        print(f"📈 Success Rate: {success_rate:.1f}%")
        
        return self.tests_passed == self.tests_run

def main():
    tester = OAuthTranscriptionAPITester()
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