# Google OAuth Setup Guide for Elite TranscribeHub

## 📋 Instructions for Google Workspace Administrator

We need Google OAuth credentials to enable "Sign in with Google" for our Elite TranscribeHub application.

### Setup Steps:

#### 1. Access Google Cloud Console
- Go to: https://console.cloud.google.com/
- Sign in with Google Workspace admin account

#### 2. Create New Project (or use existing)
- Click project dropdown at top
- Click "NEW PROJECT"
- Project name: `Elite TranscribeHub` (or preferred name)
- Click "CREATE"
- Select the project once created

#### 3. Enable Google+ API
- Left sidebar: **APIs & Services** → **Library**
- Search: "Google+ API" or "Google Identity"
- Click and press **ENABLE**

#### 4. Configure OAuth Consent Screen
- Go to: **APIs & Services** → **OAuth consent screen**
- Select: **"Internal"** (for company users only) ✅ RECOMMENDED
- Click **CREATE**
- Fill required fields:
  - **App name**: Elite TranscribeHub
  - **User support email**: (admin email)
  - **Developer contact email**: (admin email)
- Click **SAVE AND CONTINUE**
- Skip "Scopes" → **SAVE AND CONTINUE**
- Skip "Test users" → **SAVE AND CONTINUE**

#### 5. Create OAuth Client ID
- Go to: **APIs & Services** → **Credentials**
- Click **+ CREATE CREDENTIALS** → **OAuth client ID**
- Application type: **Web application**
- Name: `TranscribeHub Web Client`
- **Authorized redirect URIs** - Add:
  ```
  https://auth.emergentagent.com/callback
  ```
- Click **CREATE**

#### 6. Copy Credentials
You'll see a popup with:
- **Client ID**: (ends with `.apps.googleusercontent.com`)
- **Client Secret**: (random string)

**Please provide both credentials to the development team.**

---

## 🔐 What These Credentials Enable

- Secure "Sign in with Google" authentication
- Only users in your Google Workspace can access
- No passwords to manage
- Centralized access control
- Shared transcription library for all team members

---

## ✅ Benefits of "Internal" Configuration

- ✅ Only company users can sign in
- ✅ No Google verification process needed
- ✅ No "unverified app" warnings
- ✅ Instant access for employees
- ✅ Better security and compliance

---

## 📞 Questions?

If you have any questions about this setup, please reach out to the development team.
