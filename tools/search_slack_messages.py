# tools/search_slack_messages.py
import json
import datetime
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

SEARCH_SLACK_MESSAGES_TOOL = {
    "name": "search_slack_messages",
    "description": (
        "Searches messages across ALL Slack channels in a workspace (no channel membership required). "
        "Returns messages grouped by channel, sorted chronologically. "
        "Use this instead of read_slack_messages to get workspace-wide coverage."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "workspace": {
                "type": "string",
                "description": "Workspace name as stored in tokens file (e.g. 'Mamo')"
            },
            "hours": {
                "type": "number",
                "description": "How many hours back to search (default: 24)"
            },
            "query": {
                "type": "string",
                "description": "Optional extra search terms to narrow results. Leave empty to get all messages."
            }
        },
        "required": ["workspace"]
    }
}


def search_slack_messages(input: dict, tokens: dict) -> str:
    workspace = input["workspace"]

    if workspace not in tokens:
        return f"Error: no token found for workspace '{workspace}'. Run OAuth setup first."

    token = tokens[workspace]["user"] if isinstance(tokens[workspace], dict) else tokens[workspace]
    client = WebClient(token=token)
    hours = input.get("hours", 24)

    # Slack search supports `after:YYYY-MM-DD` date filters
    since = datetime.datetime.now() - datetime.timedelta(hours=hours)
    date_filter = since.strftime("%Y-%m-%d")

    extra = input.get("query", "").strip()
    query = f"after:{date_filter} {extra}".strip()

    try:
        all_messages: list[dict] = []
        page = 1

        while True:
            result = client.search_messages(
                query=query,
                count=100,
                page=page,
                sort="timestamp",
                sort_dir="asc",
            )

            matches = result.get("messages", {}).get("matches", [])
            for msg in matches:
                ts = msg.get("ts", "")
                try:
                    time_str = datetime.datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M")
                except (ValueError, TypeError):
                    time_str = ""

                text = msg.get("text", "")
                if len(text) > 800:
                    text = text[:800] + "… [truncated]"

                all_messages.append({
                    "channel_id": msg.get("channel", {}).get("id", ""),
                    "channel_name": msg.get("channel", {}).get("name", "unknown"),
                    "user": msg.get("username") or msg.get("user", "Unknown"),
                    "time": time_str,
                    "text": text,
                    "permalink": msg.get("permalink", ""),
                })

            paging = result.get("messages", {}).get("paging", {})
            if page >= paging.get("pages", 1):
                break
            page += 1

        # Group by channel for easier reading
        by_channel: dict[str, dict] = {}
        for msg in all_messages:
            ch = msg["channel_name"]
            if ch not in by_channel:
                by_channel[ch] = {"channel_id": msg["channel_id"], "messages": []}
            by_channel[ch]["messages"].append({
                "user": msg["user"],
                "time": msg["time"],
                "text": msg["text"],
            })

        return json.dumps({
            "hours": hours,
            "total_messages": len(all_messages),
            "channels_with_activity": list(by_channel.keys()),
            "by_channel": by_channel,
        })

    except SlackApiError as e:
        error = e.response.get("error", str(e))
        if error == "not_allowed_token_type":
            return (
                "Error: search.messages requires a USER token (xoxp-…), not a bot token. "
                "Re-run the OAuth flow to obtain a user token with the search:read scope."
            )
        return f"Slack search error: {error}"
