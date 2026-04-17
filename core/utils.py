from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from .models import GoogleCredentials

def get_google_calendar_service(user):
    """Get the Google Calendar service for a user."""
    try:
        google_creds = GoogleCredentials.objects.get(user=user)
        creds_data = google_creds.token
        
        credentials = Credentials(
            token=creds_data['token'],
            refresh_token=creds_data.get('refresh_token'),
            token_uri=creds_data['token_uri'],
            client_id=creds_data['client_id'],
            client_secret=creds_data['client_secret'],
            scopes=creds_data['scopes']
        )
        
        service = build('calendar', 'v3', credentials=credentials)
        return service
    except GoogleCredentials.DoesNotExist:
        return None
