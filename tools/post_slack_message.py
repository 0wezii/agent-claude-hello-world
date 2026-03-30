# tools/post_slack_message.py
import json
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

# Tool schema — passed to Claude
POST_SLACK_MESSAGE_TOOL = {
    "name": "post_slack_message",
    "description": "Posts a message to a Slack channel or thread",
    "input_schema": {
        "type": "object",
        "properties": {
            "workspace": {
                "type": "string",
                "description": "Workspace name as stored in tokens file (e.g. 'Mamo')"
            },
            "channel": {
                "type": "string",
                "description": "Channel ID (C01234ABCDE) or name (#general)"
            },
            "message": {
                "type": "string",
                "description": "Message text — supports Slack mrkdwn formatting"
            },
            "thread_ts": {
                "type": "string",
                "description": "Optional. Reply in-thread using parent message timestamp"
            }
        },
        "required": ["workspace", "channel", "message"]
    }
}

# Tool implementation — runs when Claude calls the tool
def post_slack_message(input: dict, tokens: dict) -> str:
    workspace = input["workspace"]
    
    if workspace not in tokens:
        return f"Error: no token found for workspace '{workspace}'. Run OAuth setup first."

    token = tokens[workspace]["bot"] if isinstance(tokens[workspace], dict) else tokens[workspace]
    client = WebClient(token=token)
    
    try:
        result = client.chat_postMessage(
            channel=input["channel"],
            text=input["message"],
            **({"thread_ts": input["thread_ts"]} if input.get("thread_ts") else {})
        )
        return json.dumps({
            "status": "ok",
            "workspace": workspace,
            "channel": result["channel"],
            "ts": result["ts"]
        })
    except SlackApiError as e:
        return f"Slack error: {e.response['error']}"