import os
import base64
from email.message import EmailMessage
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Full Gmail access scope
SCOPES = ['https://mail.google.com/']

# Resolve paths relative to the project root (one level up from skills/)
_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TOKEN_PATH = os.path.join(_ROOT_DIR, 'token.json')
_CREDENTIALS_PATH = os.path.join(_ROOT_DIR, 'credentials.json')


def get_gmail_service():
    """Authenticate with Gmail API and return a service object."""
    creds = None

    # Load existing token if available
    if os.path.exists(_TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(_TOKEN_PATH, SCOPES)

    # If no valid credentials, run the auth flow
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(_CREDENTIALS_PATH):
                raise FileNotFoundError(
                    f"credentials.json not found at {_CREDENTIALS_PATH}. "
                    "Download it from Google Cloud Console and place it in the project root."
                )
            flow = InstalledAppFlow.from_client_secrets_file(_CREDENTIALS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)

        # Save the token for future runs
        with open(_TOKEN_PATH, 'w') as token_file:
            token_file.write(creds.to_json())

    return build('gmail', 'v1', credentials=creds)


def search_emails(search_query: str = "", max_results: int = 5) -> str:
    """Searches Gmail and returns a formatted summary string."""
    try:
        max_results = int(max_results)
        service = get_gmail_service()

        results = service.users().messages().list(
            userId='me',
            q=search_query,
            maxResults=max_results
        ).execute()

        messages = results.get('messages', [])

        if not messages:
            return f"No emails found matching your search: '{search_query}'"

        email_summaries = []

        for msg_meta in messages:
            msg = service.users().messages().get(
                userId='me',
                id=msg_meta['id'],
                format='metadata',
                metadataHeaders=['From', 'Subject']
            ).execute()

            headers = msg.get('payload', {}).get('headers', [])
            sender = next((h['value'] for h in headers if h['name'] == 'From'), 'Unknown')
            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), '(No Subject)')
            snippet = msg.get('snippet', '')

            email_summaries.append(
                f"From: {sender}\n"
                f"Subject: {subject}\n"
                f"Snippet: {snippet}\n"
                f"---"
            )

        return f"📬 You have {len(messages)} unread email(s):\n\n" + "\n".join(email_summaries)

    except FileNotFoundError as e:
        return f"ERROR: {str(e)}"
    except Exception as e:
        return f"ERROR reading emails: {str(e)}"

def _create_b64_email(to_email: str, subject: str, body: str) -> str:
    """Helper: constructs an EmailMessage and returns base64url-encoded bytes."""
    message = EmailMessage()
    message.set_content(body)
    message['To'] = to_email
    message['Subject'] = subject
    return base64.urlsafe_b64encode(message.as_bytes()).decode()


def send_email(to_email: str, subject: str, body: str) -> str:
    """Sends an email from the user's Gmail account."""
    try:
        service = get_gmail_service()
        encoded_message = _create_b64_email(to_email, subject, body)
        sent = service.users().messages().send(
            userId="me",
            body={'raw': encoded_message}
        ).execute()
        return f"✅ Email sent successfully! Message ID: {sent['id']}"
    except Exception as e:
        return f"ERROR sending email: {str(e)}"


def draft_email(to_email: str, subject: str, body: str) -> str:
    """Creates a draft email in the user's Gmail account."""
    try:
        service = get_gmail_service()
        encoded_message = _create_b64_email(to_email, subject, body)
        draft = service.users().drafts().create(
            userId="me",
            body={'message': {'raw': encoded_message}}
        ).execute()
        return f"📝 Draft saved. Draft ID: {draft['id']}"
    except Exception as e:
        return f"ERROR creating draft: {str(e)}"

