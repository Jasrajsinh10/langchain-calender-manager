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
            # Initialize Google Calendar Toolkit
            toolkit = CalendarToolkit(api_resource=service)
            tools = toolkit.get_tools()
        except Exception as e:
            print(f"Error initializing Calendar Tools: {str(e)}")
            return None
        
        if use_groq:
            # use Groq as primary if fallback requested
            llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                max_tokens=512
            )
        else:
            # Initialize Primary LLM (Gemini)
            primary_llm = ChatGoogleGenerativeAI(
                model="gemini-2.0-flash",
                max_output_tokens=512
            )
            
            # Initialize Fallback LLM (Groq - Llama 3)
            fallback_llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                max_tokens=512
            )
            
            # Combine with fallback logic
            llm = primary_llm.with_fallbacks(
                [fallback_llm],
                exceptions_to_handle=(ResourceExhausted, Exception)
            )
        
        # System instruction for conciseness and clarification
        system_message = (
            "You are a helpful calendar assistant. "
            "IMPORTANT: If a user asks to schedule something but does not provide a specific date and time, "
            "you MUST ask them for those missing details before calling any tools. "
            "Keep your responses extremely short and concise (e.g., 'What date and time?', 'Event created', 'Done')."
        )
        
        # Memory to persist conversation state (optional for now, but good practice)
        memory = MemorySaver()
        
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
            return "Error: Could not switch to fallback model."
        try:
            result = agent_executor.invoke(inputs, config=config)
        except Exception as groq_error:
            return f"Error: All models failed. Gemini: {str(e)} | Groq: {str(groq_error)}"
    
    # Get the last message which should be the agent's response
    response_content = result["messages"][-1].content
    
    # Handle cases where content might be a list of blocks (common in some LLM responses)
    if isinstance(response_content, list):
        text_parts = [part.get('text', '') if isinstance(part, dict) else str(part) for part in response_content]
        return " ".join(text_parts)
    
    return str(response_content)
