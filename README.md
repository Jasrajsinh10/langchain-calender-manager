# AI Calendar Agent 📅🤖

A powerful, AI-driven assistant that manages your Google Calendar through natural language. Built with Django, LangGraph, and Gemini.

## Features
- **Natural Language Control**: Simply type "Schedule a meeting with Elias tomorrow at 2 PM" and the AI handles the rest.
- **Multi-Model Support**: Defaults to **Gemini 2.0 Flash**, with an automatic manual fallback to **Groq (Llama 3.3)** for extreme reliability.
- **Secure OAuth2**: Integrated with Google OAuth2 for secure, user-specific calendar access.
- **Glassmorphic UI**: A premium, responsive dark-mode chat interface.

## Tech Stack
- **Backend**: Django (Python)
- **AI Orchestration**: LangGraph, LangChain
- **LLMs**: Google Gemini, Groq (Llama 3)
- **Calendar API**: Google Calendar API v3

## Setup Instructions

### 1. Prerequisite: Google Cloud Console
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project.
3. Enable **Google Calendar API**.
4. Configure the **OAuth Consent Screen** (Internal or External).
5. Create **OAuth 2.0 Client IDs** (Web Application).
    - Authorized Redirect URI: `http://127.0.0.1:8000/auth/callback/`
6. Get your `Client ID` and `Client Secret`.

### 2. Prerequisite: API Keys
1. **Gemini**: Get a key from [Google AI Studio](https://aistudio.google.com/).
2. **Groq**: Get a key from [Groq Console](https://console.groq.com/).

### 3. Local Installation
```bash
# Clone the repository
git clone <your-repo-url>
cd langgraph-simple-agent

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run migrations
python3 manage.py migrate
```

### 4. Configuration
Create a `.env` file in the root directory:
```env
# Django
DEBUG=True
SECRET_KEY=your_django_secret_key

# Google OAuth
GOOGLE_CLIENT_ID=your_client_id
GOOGLE_CLIENT_SECRET=your_client_secret
GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/auth/callback/

# AI Models
GOOGLE_API_KEY=your_gemini_key
GROQ_API_KEY=your_groq_key
```

### 5. Run the App
```bash
python3 manage.py runserver
```
Visit `http://127.0.0.1:8000` to start chatting!

## Important Notes
- **HTTPS/OAuth**: For local development, `OAUTHLIB_INSECURE_TRANSPORT` is enabled in `views.py` to allow HTTP.
- **Tokens**: If your credentials expire, click the "Connect Google Calendar" button again to refresh the permanent token.
