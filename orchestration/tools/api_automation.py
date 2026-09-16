"""API Automation tool - exercises the application's HTTP API."""
# Import json to render request and response bodies
import json
# Import typing helpers for readable signatures
from typing import Any, Dict, Optional
# Import urllib parsing to enforce the configured base URL
from urllib.parse import urljoin, urlparse
# Import the tool primitives
from orchestration.tools.base import Tool, ToolError, tool_registry
# Import the pipeline configuration
from orchestration.config import pipeline_config
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# Methods the tool will issue
ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def _resolve_url(path_or_url: str) -> str:
    """
    Resolve a path against the configured base URL and refuse anything outside it.

    Keeping calls inside one configured host is what stops a confused - or
    prompt-injected - agent from using this tool to reach arbitrary services.

    Args:
        path_or_url: A path such as "/api/patients" or a full URL

    Returns:
        The absolute URL to call

    Raises:
        ToolError: When no base URL is configured or the target is outside it
    """
    # The tool is inert until the project says which API it may call
    base = pipeline_config.api_base_url
    if not base:
        raise ToolError(
            "No api_base_url configured. Set it in config/pipeline.json before "
            "using the API automation tool."
        )

    # A bare path is joined onto the base URL
    if path_or_url.startswith("/"):
        return urljoin(base, path_or_url)

    # A full URL must point at the same host as the base URL
    target = urlparse(path_or_url)
    if not target.scheme:
        return urljoin(base, "/" + path_or_url)

    if (target.scheme, target.netloc) != urlparse(base)[:2]:
        raise ToolError(
            f"Refusing to call {target.scheme}://{target.netloc} - the API automation "
            f"tool is limited to {base}"
        )
    return path_or_url


def call_api(
    method: str,  # HTTP method
    path: str,  # Path or absolute URL within the configured base
    body: Optional[Dict[str, Any]] = None,  # JSON request body
    headers: Optional[Dict[str, str]] = None,  # Extra request headers
    params: Optional[Dict[str, Any]] = None,  # Query string parameters
    timeout: int = 30  # Seconds to wait for a response
) -> Dict[str, Any]:
    """
    Call an endpoint on the application under test.

    Args:
        method: HTTP method
        path: Path (or absolute URL inside the configured base URL)
        body: JSON request body
        headers: Extra request headers
        params: Query string parameters
        timeout: Seconds to wait for a response

    Returns:
        Dictionary with the status code, headers and parsed body
    """
    # requests is an existing project dependency but import it lazily so the tool
    # module stays importable in environments that have not installed it yet
    try:
        import requests
    except ImportError as e:
        raise ToolError("The 'requests' package is required for the API tool") from e

    # Validate the method before building a request
    verb = (method or "GET").upper()
    if verb not in ALLOWED_METHODS:
        raise ToolError(f"Unsupported HTTP method '{method}'")

    # Resolve and bound the target URL
    url = _resolve_url(path)
    logger.info(f"API call: {verb} {url}")

    try:
        # Issue the request
        response = requests.request(
            verb,
            url,
            json=body,
            headers=headers,
            params=params,
            timeout=timeout,
        )
    except requests.RequestException as e:
        # A transport failure is a result the agent should see, not a crash
        return {"error": str(e), "url": url, "method": verb}

    # Parse JSON when the response claims to be JSON, otherwise keep the text
    content_type = response.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            payload = response.json()
        except ValueError:
            payload = response.text
    else:
        payload = response.text

    # Trim very large bodies so one call cannot fill the model's context
    rendered = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    truncated = len(rendered) > 8000

    return {
        "method": verb,
        "url": url,
        "status_code": response.status_code,
        "ok": response.ok,
        "elapsed_ms": int(response.elapsed.total_seconds() * 1000),
        "content_type": content_type,
        "body": rendered[:8000] + ("…(truncated)" if truncated else ""),
    }


# Register the API automation tool
tool_registry.register_all([
    Tool(
        name="call_api",
        description=(
            "Call an endpoint on the application under test and return the status code "
            "and body. Use this to verify API behaviour directly instead of guessing "
            "from documentation. Calls are restricted to the configured api_base_url."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "method": {
                    "type": "string",
                    "enum": sorted(ALLOWED_METHODS),
                    "description": "HTTP method",
                },
                "path": {"type": "string", "description": "Path such as /api/patients"},
                "body": {"type": "object", "description": "JSON request body"},
                "headers": {"type": "object", "description": "Extra request headers"},
                "params": {"type": "object", "description": "Query string parameters"},
            },
            "required": ["method", "path"],
        },
        handler=call_api,
        layer="API Automation",
    ),
])
