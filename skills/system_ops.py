import datetime
import os

def get_current_time() -> str:
    """Returns the current system date and time as a formatted string."""
    now = datetime.datetime.now()
    return now.strftime("%Y-%m-%d %H:%M:%S")

WORKSPACE_DIR = os.path.abspath(os.getenv('WORKSPACE_DIR', r'Z:\dbotk'))

def read_local_file(filepath: str) -> str:
    """Attempts to read and return the text contents of a file."""
    # If the path is relative, resolve it relative to WORKSPACE_DIR
    if not os.path.isabs(filepath):
        
        requested_path = os.path.abspath(os.path.join(WORKSPACE_DIR, filepath))
    else:
        requested_path = os.path.abspath(filepath)
    
    if not requested_path.startswith(WORKSPACE_DIR):
        return "ERROR: Access Denied. Security protocol strictly blocks access to files outside of Z:\\dbotk. You are not permitted to read this file."
        
    try:
        with open(requested_path, 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return f"ERROR: File not found at {requested_path}"
    except PermissionError:
        return f"ERROR: Permission denied to read file at {requested_path}"
    except Exception as e:
        return f"ERROR: Error reading file {requested_path}: {str(e)}"

def write_local_file(filepath: str, content: str) -> str:
    """Writes content to a file on the local filesystem, restricted to the workspace directory."""
    # If the path is relative, resolve it relative to WORKSPACE_DIR
    if not os.path.isabs(filepath):
        requested_path = os.path.abspath(os.path.join(WORKSPACE_DIR, filepath))
    else:
        requested_path = os.path.abspath(filepath)
    
    if not requested_path.startswith(WORKSPACE_DIR):
        return "ERROR: Access Denied. Security protocol strictly blocks writing files outside of Z:\\dbotk."
    
    try:
        # Create parent directories if they don't exist
        os.makedirs(os.path.dirname(requested_path), exist_ok=True)
        with open(requested_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return f"Successfully wrote {len(content)} characters to {requested_path}"
    except PermissionError:
        return f"ERROR: Permission denied to write file at {requested_path}"
    except Exception as e:
        return f"ERROR: Error writing file {requested_path}: {str(e)}"

# JSON Schema for the Groq/OpenAI tool-calling specifications
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Searches the web using DuckDuckGo and returns titles, URLs, and snippets for the top results. Use this as your PRIMARY tool for answering questions about real-world facts, news, events, products, or anything requiring up-to-date information.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query to look up."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Returns the current system date and time.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_local_file",
            "description": "Attempts to read and return the text contents of a file on the local filesystem.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "The absolute or relative path to the file you want to read."
                    }
                },
                "required": ["filepath"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "schedule_reminder",
            "description": "Schedules a reminder message to be sent to the user after a specified number of seconds.",
            "parameters": {
                "type": "object",
                "properties": {
                    "seconds": {
                        "type": "integer",
                        "description": "The number of seconds from now to send the reminder."
                    },
                    "reminder_text": {
                        "type": "string",
                        "description": "The custom message or text to send exactly when the reminder triggers."
                    }
                },
                "required": ["seconds", "reminder_text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_local_file",
            "description": "Writes text content to a file on the local filesystem. This is a DANGEROUS tool that requires user approval before execution.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "The absolute or relative path to the file you want to write to."
                    },
                    "content": {
                        "type": "string",
                        "description": "The text content to write into the file."
                    }
                },
                "required": ["filepath", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "maps",
            "description": "Navigates to a URL in a persistent headless browser, analyzes the page, and returns a simplified map showing the page text and all interactive elements (links, buttons, inputs) with unique integer IDs. Use this as the first step to interact with any website.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The full URL to navigate to (e.g., https://example.com)."
                    }
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "click_element",
            "description": "Clicks an interactive element on the current page by its integer ID from the DOM mapping. After clicking, the page is re-analyzed and a new map is returned. You MUST call 'maps' first to load a page before using this tool.",
            "parameters": {
                "type": "object",
                "properties": {
                    "element_id": {
                        "type": "integer",
                        "description": "The integer ID of the element to click, as shown in the interactive elements map from 'maps' or a previous 'click_element' call."
                    }
                },
                "required": ["element_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "type_text",
            "description": "Types text into an input or textarea element on the current page by its integer ID from the DOM mapping. You MUST call 'maps' first to load a page before using this tool.",
            "parameters": {
                "type": "object",
                "properties": {
                    "element_id": {
                        "type": "integer",
                        "description": "The integer ID of the input/textarea element to type into, as shown in the interactive elements map."
                    },
                    "text": {
                        "type": "string",
                        "description": "The text to type into the element."
                    }
                },
                "required": ["element_id", "text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_emails",
            "description": "Searches the user's Gmail inbox and returns a summary of matching emails, including the sender, subject, and a short snippet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "search_query": {
                        "type": "string",
                        "description": "Use standard Gmail search. To find a person, just use their name or email (e.g., 'Aryan Bhujbal' or 'from:aryan@gmail.com'). Do NOT use underscores for spaces."
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of emails to return. Default is 5."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "Always call this tool when the user asks to draft, compose, or send an email. Do not just output the text in the chat.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to_email": {
                        "type": "string",
                        "description": "The recipient's email address."
                    },
                    "subject": {
                        "type": "string",
                        "description": "The subject line of the email."
                    },
                    "body": {
                        "type": "string",
                        "description": "The body text of the email."
                    }
                },
                "required": ["to_email", "subject", "body"]
            }
        }
    }
]

