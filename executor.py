from skills.system_ops import get_current_time, read_local_file, write_local_file
from skills.browser_ops import maps, click_element, type_text, web_search
from skills.mail_ops import search_emails, send_email, draft_email

# Tools that require explicit user approval before execution
DANGEROUS_TOOLS = ['write_local_file', 'send_email']

async def execute_tool(tool_name: str, arguments: dict) -> str:
    """Routes the tool name to the appropriate function and executes it."""
    
    if tool_name == "web_search":
        query = arguments.get("query")
        if not query:
            return "ERROR: 'query' argument is required for web_search."
        return await web_search(query)

    elif tool_name == "get_current_time":
        try:
            return get_current_time()
        except Exception as e:
            return f"Error executing get_current_time: {str(e)}"
            
    elif tool_name == "read_local_file":
        filepath = arguments.get("filepath")
        if not filepath:
            return "ERROR: 'filepath' argument is required for read_local_file."
        return str(read_local_file(filepath))

    elif tool_name == "write_local_file":
        filepath = arguments.get("filepath")
        content = arguments.get("content")
        if not filepath:
            return "ERROR: 'filepath' argument is required for write_local_file."
        if content is None:
            return "ERROR: 'content' argument is required for write_local_file."
        return str(write_local_file(filepath, content))

    elif tool_name == "maps":
        url = arguments.get("url")
        if not url:
            return "ERROR: 'url' argument is required for maps."
        return await maps(url)

    elif tool_name == "click_element":
        element_id = arguments.get("element_id")
        if element_id is None:
            return "ERROR: 'element_id' argument is required for click_element."
        return await click_element(int(element_id))

    elif tool_name == "type_text":
        element_id = arguments.get("element_id")
        text = arguments.get("text")
        if element_id is None:
            return "ERROR: 'element_id' argument is required for type_text."
        if text is None:
            return "ERROR: 'text' argument is required for type_text."
        return await type_text(int(element_id), text)

    elif tool_name == "search_emails":
        search_query = arguments.get("search_query", "")
        max_results = arguments.get("max_results", 5)
        try:
            return search_emails(search_query, int(max_results))
        except Exception as e:
            return f"Error searching emails: {str(e)}"

    elif tool_name == "send_email":
        to_email = arguments.get("to_email")
        subject = arguments.get("subject")
        body = arguments.get("body")
        if not to_email:
            return "ERROR: 'to_email' argument is required for send_email."
        if not subject:
            return "ERROR: 'subject' argument is required for send_email."
        if not body:
            return "ERROR: 'body' argument is required for send_email."
        try:
            return send_email(to_email, subject, body)
        except Exception as e:
            return f"Error sending email: {str(e)}"
            
    else:
        return f"Error: The tool '{tool_name}' was not found or is not supported."
