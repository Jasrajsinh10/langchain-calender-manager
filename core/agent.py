import os
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_google_community import CalendarToolkit
from googleapiclient.discovery import build
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.memory import MemorySaver
from .models import GoogleCredentials
from google.oauth2.credentials import Credentials
from google.api_core.exceptions import ResourceExhausted
from datetime import datetime, timedelta
import pytz
from langchain.tools import tool

# Global memory instance to persist conversation state across requests
memory = MemorySaver()

def get_agent_executor(user, use_groq=False):
    """Initialize and return the agent executor for a specific user."""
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
        
        if not credentials.refresh_token:
             print("WARNING: No refresh token found. User will need to reconnect soon.")
             
        # Initialize Google Calendar Service
        try:
            service = build('calendar', 'v3', credentials=credentials)
            # Define custom tools inside get_agent_executor to capture the 'service' object
            
            #CREATE EVENT TOOL
            @tool
            def create_event(summary: str, start_time: str, end_time: str) -> str:
                """Create a Google Calendar event."""
                event = {
                    "summary": summary,
                    "start": {"dateTime": start_time, "timeZone": "Asia/Kolkata"},
                    "end": {"dateTime": end_time, "timeZone": "Asia/Kolkata"},
                }
                created_event = service.events().insert(calendarId="primary", body=event).execute()
                return f"Event created: {created_event.get('htmlLink')}"

            #GET EVENTS TOOL
            @tool
            def get_events(date: str = None, include_past: bool = False) -> str:
                """
                Fetch Google Calendar events.
            
                Args:
                    date: Specific date in YYYY-MM-DD format (optional)
                    include_past: Whether to include past events
                """
            
                tz = pytz.timezone("Asia/Kolkata")
            
                # Case 1: Specific date
                if date:
                    try:
                        start_of_day = tz.localize(datetime.strptime(date, "%Y-%m-%d"))
                        end_of_day = start_of_day + timedelta(days=1)
                    except Exception:
                        return "Invalid date format. Use YYYY-MM-DD."
            
                # Case 2: Past events
                elif include_past:
                    end_of_day = datetime.now(tz)
                    start_of_day = end_of_day - timedelta(days=7)  # last 7 days (customizable)
            
                # Case 3: Upcoming events (default)
                else:
                    start_of_day = datetime.now(tz)
                    end_of_day = start_of_day + timedelta(days=7)
            
                events_result = service.events().list(
                    calendarId="primary",
                    timeMin=start_of_day.isoformat(),
                    timeMax=end_of_day.isoformat(),
                    singleEvents=True,
                    orderBy="startTime"
                ).execute()
            
                events = events_result.get("items", [])
            
                if not events:
                    return "No events found."
            
                output = []
                for event in events:
                    start = event["start"].get("dateTime", event["start"].get("date"))
                    summary = event.get("summary", "No Title")
                    event_id = event.get("id")
            
                    output.append(f"{summary} at {start} (ID: {event_id})")
            
                return "\n".join(output)


            #UPDATE EVENT TOOL
            @tool
            def update_event(event_id: str, new_summary: str) -> str:
                """Update an existing event."""
                event = service.events().get(calendarId="primary", eventId=event_id).execute()
                event["summary"] = new_summary
                updated_event = service.events().update(calendarId="primary", eventId=event_id, body=event).execute()
                return f"Event updated: {updated_event.get('htmlLink')}"

            #DELETE EVENT TOOLS
            @tool
            def delete_event(event_id: str) -> str:
                """Delete an event from Google Calendar."""
                service.events().delete(calendarId="primary", eventId=event_id).execute()
                return "Event deleted successfully."
            
            tools = [create_event, get_events, update_event, delete_event]
            
            # Wrap tools to ensure they always return a non-empty string (required for Groq/Llama)
            def wrap_tool_output(tool):
                original_run = tool._run
                def wrapped_run(*args, **kwargs):
                    try:
                        res = original_run(*args, **kwargs)
                        if res is None or res == "" or res == [] or res == {}:
                            return "No results found or operation completed successfully."
                        return str(res)
                    except Exception as e:
                        return f"Error executing tool: {str(e)}"
                tool._run = wrapped_run
                return tool
            
            tools = [wrap_tool_output(t) for t in tools]
        except Exception as e:
            print(f"Error initializing Calendar Tools: {str(e)}")
            return None
        
        if use_groq:
            # use Groq as primary if fallback requested
            llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                # max_tokens=512
            )
        else:
            # Initialize Primary LLM (Gemini)
            primary_llm = ChatGoogleGenerativeAI(
                model="gemini-2.0-flash",
                # max_output_tokens=512
            )
            
            # Initialize Fallback LLM (Groq - Llama 3)
            fallback_llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                # max_tokens=512
            )
            
            # Combine with fallback logic
            llm = primary_llm.with_fallbacks(
                [fallback_llm],
                exceptions_to_handle=(ResourceExhausted, Exception)
            )
        
        # Get current time for context
        current_time = datetime.now().strftime("%A, %B %d, %Y, %I:%M %p")
        
        # System instruction for conciseness and clarification
        system_message = (
            f"You are a helpful calendar assistant. The current time is {current_time}. "
            "You can schedule new events and check for existing ones. "
            "IMPORTANT: If a user asks to schedule something but does not provide a specific date and time, "
            "you MUST ask them for those missing details before calling any tools. "
            "If a user asks about pending tasks, upcoming events, or their schedule, use the available tools to list their calendar events. "
            "STRICT TYPE REQUIREMENT: When calling tools, ensure 'max_results' is an integer (e.g., 10, not '10') and 'single_events' is a boolean (True/False, not 'true'/'false'). "
            "Keep your responses extremely short and concise (e.g., 'What date and time?', 'Event created', 'You have 2 meetings today')."
        )
        
        
        # Create the agent
        agent_executor = create_react_agent(
            llm, 
            tools,
            checkpointer=memory,
            prompt=system_message
        )
        
        return agent_executor
    except GoogleCredentials.DoesNotExist:
        return None
    

def run_agent(user, message, thread_id="1"):
    """Run the agent for a given message and user."""
    agent_executor = get_agent_executor(user)
    if not agent_executor:
        return "I don't have access to your Google Calendar yet. Please connect it first."
    
    config = {"configurable": {"thread_id": thread_id}}
    inputs = {"messages": [("user", message)]}
    
    try:
        # Try with primary LLM (which has its own with_fallbacks as well)
        result = agent_executor.invoke(inputs, config=config)
    except Exception as e:
        # If primary failed (and with_fallbacks didn't catch it), try again with MANUAl Groq fallback
        print(f"Primary Agent Failed: {str(e)}. Switching to manual Groq fallback.")
        agent_executor = get_agent_executor(user, use_groq=True)
        if not agent_executor:
            return "unexpected error occured"
        try:
            result = agent_executor.invoke(inputs, config=config)
        except Exception as groq_error:
            print(f"Fallback Agent Failed: {str(groq_error)}")
            return "unexpected error occured"
    
    # Get the last message which should be the agent's response
    response_content = result["messages"][-1].content
    
    # Handle cases where content might be a list of blocks (common in some LLM responses)
    if isinstance(response_content, list):
        text_parts = [part.get('text', '') if isinstance(part, dict) else str(part) for part in response_content]
        return " ".join(text_parts)
    
    return str(response_content)
