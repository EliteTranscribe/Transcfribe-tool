# Auth-Gated App Testing Playbook

## Step 1: Create Test User & Session
```bash
mongosh --eval "
use('transcribe_hub');
var userId = 'test-user-' + Date.now();
var sessionToken = 'test_session_' + Date.now();
db.users.insertOne({
  id: userId,
  email: 'test.user.' + Date.now() + '@example.com',
  name: 'Test User',
  picture: 'https://via.placeholder.com/150',
  created_at: new Date()
});
db.user_sessions.insertOne({
  user_id: userId,
  session_token: sessionToken,
  expires_at: new Date(Date.now() + 7*24*60*60*1000),
  created_at: new Date()
});
print('Session token: ' + sessionToken);
print('User ID: ' + userId);
"
```

## Step 2: Test Backend API
```bash
# Test auth endpoint
curl -X GET "https://transcribe-hub-25.preview.emergentagent.com/api/auth/me" \
  -H "Authorization: Bearer YOUR_SESSION_TOKEN"

# Test protected endpoints
curl -X GET "https://transcribe-hub-25.preview.emergentagent.com/api/transcriptions" \
  -H "Authorization: Bearer YOUR_SESSION_TOKEN"
```

## Step 3: Browser Testing
```javascript
// Set cookie and navigate
await page.context.add_cookies([{
    "name": "session_token",
    "value": "YOUR_SESSION_TOKEN",
    "domain": "transcribe-hub-25.preview.emergentagent.com",
    "path": "/",
    "httpOnly": true,
    "secure": true,
    "sameSite": "None"
}]);
await page.goto("https://transcribe-hub-25.preview.emergentagent.com");
```

## Critical Fix: ID Schema
MongoDB + Pydantic ID Mapping:
- Pydantic uses 'id'
- MongoDB stores as '_id'
- Use Field(alias="_id") for proper mapping

## Checklist
- [ ] User document has id field
- [ ] Session user_id matches user's id exactly
- [ ] Both use string IDs
- [ ] API returns user data (not 401/404)
- [ ] Dashboard loads without redirect
- [ ] Transcriptions visible
- [ ] Can upload new transcription
- [ ] Can annotate, download, delete transcriptions

## Success Indicators
✅ /api/auth/me returns user data
✅ Dashboard loads without redirect
✅ All transcriptions visible to all users
✅ Can create/edit/delete transcriptions

## Failure Indicators
❌ "User not found" errors
❌ 401 Unauthorized responses  
❌ Redirect to login page
❌ Can't see transcriptions
