# tools/read_slack_messages.py
import json
import time
import datetime
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

READ_SLACK_MESSAGES_TOOL = {
    "name": "read_slack_messages",
    "description": "Reads messages from a Slack channel posted within the last N hours. Returns messages in chronological order with resolved user names.",
    "input_schema": {
        "type": "object",
        "properties": {
            "workspace": {
                "type": "string",
                "description": "Workspace name as stored in tokens file (e.g. 'Mamo')"
            },
            "channel": {
                "type": "string",
                "description": "Channel ID (C01234ABCDE)"
            },
            "hours": {
                "type": "number",
                "description": "How many hours back to fetch messages (default: 24)"
            }
        },
        "required": ["workspace", "channel"]
    }
}


def read_slack_messages(input: dict, tokens: dict) -> str:
    workspace = input["workspace"]

    if workspace not in tokens:
        return f"Error: no token found for workspace '{workspace}'. Run OAuth setup first."

    client = WebClient(token=tokens[workspace])
    hours = input.get("hours", 24)
    oldest = str(time.time() - hours * 3600)

    user_cache: dict[str, str] = {}

    def get_user_name(user_id: str) -> str:
        if not user_id:
            return "Unknown"
        if user_id in user_cache:
            return user_cache[user_id]
        try:
            result = client.users_info(user=user_id)
            name = result["user"].get("real_name") or result["user"].get("name", user_id)
            user_cache[user_id] = name
            return name
        except SlackApiError:
            user_cache[user_id] = user_id
            return user_id

    try:
        messages = []
        cursor = None

        while True:
            kwargs: dict = {
                "channel": input["channel"],
                "oldest": oldest,
                "limit": 200,
            }
            if cursor:
                kwargs["cursor"] = cursor

            result = client.conversations_history(**kwargs)

            for msg in result.get("messages", []):
                subtype = msg.get("subtype", "")
                if subtype in ("channel_join", "channel_leave"):
                    continue

                user_id = msg.get("user", "")
                if user_id:
                    user_name = get_user_name(user_id)
                elif msg.get("bot_id"):
                    user_name = msg.get("username") or msg.get("bot_id") or "Bot"
                else:
                    user_name = "Unknown"

                ts = msg.get("ts", "")
                dt = datetime.datetime.fromtimestamp(float(ts)) if ts else None
                time_str = dt.strftime("%Y-%m-%d %H:%M") if dt else ""

                text = msg.get("text", "")
                # Truncate very long messages (e.g. pasted logs) to save tokens
                if len(text) > 800:
                    text = text[:800] + "… [truncated]"

                entry: dict = {
                    "user": user_name,
                    "time": time_str,
                    "text": text,
                }
                if msg.get("reply_count"):
                    entry["thread_replies"] = msg["reply_count"]

                messages.append(entry)

            if not result.get("has_more"):
                break
            cursor = result.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break

        messages.reverse()  # chronological order

        return json.dumps({
            "channel": input["channel"],
            "hours": hours,
            "message_count": len(messages),
            "messages": messages,
        })

    except SlackApiError as e:
        return f"Slack error reading channel {input['channel']}: {e.response['error']}"
