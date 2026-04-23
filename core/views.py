import os
os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'
import json
from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login
from django.contrib.auth.models import User
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from .models import GoogleCredentials
from .agent import run_agent

print(os.environ.get("GOOGLE_CLIENT_ID"))

# OAuth2 settings from .env
CLIENT_CONFIG = {
    "web": {
        "client_id": os.environ.get("GOOGLE_CLIENT_ID"),
        "project_id": "google-calendar-agent",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
        "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET"),
        "redirect_uris": [os.environ.get("GOOGLE_REDIRECT_URI")],
    }
}

SCOPES = ["https://www.googleapis.com/auth/calendar"]

def index(request):
    """Render the chat interface."""
    return render(request, "index.html")

def google_login(request):
    """Initiate Google OAuth2 flow."""
    flow = Flow.from_client_config(
        CLIENT_CONFIG,
        scopes=SCOPES,
        redirect_uri=os.environ.get("GOOGLE_REDIRECT_URI")
    )
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent'
    )
    request.session['oauth_state'] = state
    request.session['code_verifier'] = flow.code_verifier
    request.session.save()  # Explicitly save to be safe
    print(f"DEBUG LOGIN: Stored state={state}, verifier={flow.code_verifier}")
    return redirect(authorization_url)

def google_callback(request):
    """Handle the Google OAuth2 callback."""
    state = request.session.get('oauth_state')
    verifier = request.session.get('code_verifier')
    print(f"DEBUG CALLBACK: Got state={state}, verifier={verifier}")
    
    flow = Flow.from_client_config(
        CLIENT_CONFIG,
        scopes=SCOPES,
        state=state,
        redirect_uri=os.environ.get("GOOGLE_REDIRECT_URI")
    )
    flow.code_verifier = verifier
    flow.fetch_token(authorization_response=request.build_absolute_uri())

    credentials = flow.credentials
    
    # Simple logic: If user is not authenticated, create or get a default 'user'
    # In a real app, you'd use django-allauth or link this to the logged-in user.
    if not request.user.is_authenticated:
        user, created = User.objects.get_or_create(username='default_user')
        login(request, user)
    
    # Save/Update credentials
    token_data = {
        'token': credentials.token,
        'refresh_token': credentials.refresh_token,
        'token_uri': credentials.token_uri,
        'client_id': credentials.client_id,
        'client_secret': credentials.client_secret,
        'scopes': credentials.scopes
    }
    
    GoogleCredentials.objects.update_or_create(
        user=request.user,
        defaults={'token': token_data}
    )
    
    return redirect('index')

@login_required
def chat_api(request):
    """API endpoint for chat interaction."""
    if request.method == 'POST':
        data = json.loads(request.body)
        user_message = data.get('message')
        
        # Use session ID or user ID as thread_id for conversation context
        thread_id = str(request.session.session_key or request.user.id)
        
        try:
            agent_response = run_agent(request.user, user_message, thread_id=thread_id)
            return JsonResponse({'status': 'success', 'response': agent_response})
        except Exception as e:
            print(f"Chat API Error: {str(e)}")
            return JsonResponse({'status': 'error', 'message': 'unexpected error occured'}, status=500)
    
    return JsonResponse({'status': 'error', 'message': 'Invalid request method'}, status=400)
