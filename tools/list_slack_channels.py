# tools/list_slack_channels.py
import json
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

LIST_SLACK_CHANNELS_TOOL = {
    "name": "list_slack_channels",
    "description": "Lists all Slack channels available in a workspace, including their names, IDs, topics, and whether the bot is a member.",
    "input_schema": {
        "type": "object",
        "properties": {
            "workspace": {
                "type": "string",
                "description": "Workspace name as stored in tokens file (e.g. 'Mamo')"
            }
        },
        "required": ["workspace"]
    }
}


def list_slack_channels(input: dict, tokens: dict) -> str:
    workspace = input["workspace"]

    if workspace not in tokens:
        return f"Error: no token found for workspace '{workspace}'. Run OAuth setup first."

    client = WebClient(token=tokens[workspace])

    try:
        channels = []
        cursor = None

        while True:
            kwargs: dict = {
                "exclude_archived": True,
                "types": "public_channel,private_channel",
                "limit": 200,
            }
            if cursor:
                kwargs["cursor"] = cursor

            result = client.conversations_list(**kwargs)

            for ch in result.get("channels", []):
                channels.append({
                    "id": ch["id"],
                    "name": ch["name"],
                    "is_member": ch.get("is_member", False),
                    "topic": ch.get("topic", {}).get("value", ""),
                    "purpose": ch.get("purpose", {}).get("value", ""),
                    "num_members": ch.get("num_members", 0),
                })

            if not result.get("has_more"):
                break
            cursor = result.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break

        # Sort by member count so the most active channels come first
        channels.sort(key=lambda c: c["num_members"], reverse=True)

        return json.dumps({
            "workspace": workspace,
            "channel_count": len(channels),
            "channels": channels,
        })

    except SlackApiError as e:
        return f"Slack error listing channels: {e.response['error']}"
