# agent.py
import json
import anthropic
from dotenv import load_dotenv
from pathlib import Path
from tools.post_slack_message import POST_SLACK_MESSAGE_TOOL, post_slack_message
from tools.search_slack_messages import SEARCH_SLACK_MESSAGES_TOOL, search_slack_messages

# Always resolves relative to this file's location
load_dotenv(dotenv_path=Path(__file__).parent / ".env")

TOKENS_FILE = "workspace_tokens.json"
WORKSPACE_NAME = "Mamo"
REPORT_CHANNEL_ID = "C08PY21TGKF"  # #wes-automations

TOOLS = [SEARCH_SLACK_MESSAGES_TOOL, POST_SLACK_MESSAGE_TOOL]

SYSTEM_PROMPT = """You are a daily briefing agent for the Mamo team. Your job is to read Slack channels, synthesise what happened in the last 24 hours, and post a structured report.

Report structure (use Slack mrkdwn formatting):

*📋 EXECUTIVE SUMMARY*
2-4 sentences covering the most important events. Connect today's events to previous patterns, ongoing initiatives, or recurring themes where possible.

*⚡ IMPLICATIONS*
What do today's events mean for the team? Call out risks, blockers, opportunities, or decisions that need to be made.

*📂 UPDATES BY CHAPTER*
Group updates by team or chapter (e.g. Product, Engineering, Design, Data, Operations, Leadership). For each chapter present: what happened, key decisions, and open items. Skip chapters with no activity.

*🛠️ PRODUCT ENGINEERING — IN DEPTH*
Detailed engineering update covering:
• Alerts, incidents, on-call events
• Bugs reported or resolved
• Errors and anomalies observed
• Deployments and releases shipped
• Performance or reliability issues
• Technical decisions made

*✅ SUGGESTED ACTIONS*
A prioritised, numbered list of concrete actions the team should take. Be specific about who should do what and why.

Posting strategy:
1. Post the *Executive Summary* as the main channel message, capture its timestamp (ts).
2. Post *Implications*, *Updates by Chapter*, *Engineering Deep Dive*, and *Suggested Actions* as separate thread replies to that first message using the thread_ts field — this keeps the channel clean.
"""


def load_tokens() -> dict:
    import os
    bot = os.getenv("SLACK_TOKEN_BOT")
    user = os.getenv("SLACK_TOKEN_USER")
    if not bot or not user:
        raise RuntimeError("SLACK_TOKEN_BOT and SLACK_TOKEN_USER must be set in .env")
    return {WORKSPACE_NAME: {"bot": bot, "user": user}}


def run_agent():
    tokens = load_tokens()
    client = anthropic.Anthropic()

    prompt = f"""Generate today's daily Slack briefing report for the Mamo workspace.

Follow these steps in order:
1. Call search_slack_messages (workspace="{WORKSPACE_NAME}", hours=24) to fetch all messages across the entire workspace from the last 24 hours.
2. Carefully read and analyse all messages, grouped by channel.
3. Generate the full structured report as described in your instructions.
4. Post the Executive Summary as the main message to channel {REPORT_CHANNEL_ID} in workspace "{WORKSPACE_NAME}". Save the returned ts value.
5. Post each remaining section (Implications, Chapter Updates, Engineering Deep Dive, Suggested Actions) as individual thread replies to that message using thread_ts."""

    messages = [{"role": "user", "content": prompt}]

    while True:
        print("⟳ Calling Claude…", flush=True)

        response = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=8192,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            for block in response.content:
                if block.type == "text":
                    print(f"\nAgent: {block.text}")
                elif block.type == "thinking":
                    print(f"\n[Thinking]: {block.thinking[:300]}…")
            break

        if response.stop_reason == "tool_use":
            # Preserve full content (including thinking blocks) for the next turn
            messages.append({"role": "assistant", "content": response.content})

            tool_results = []

            for block in response.content:
                if block.type == "thinking":
                    snippet = block.thinking[:200].replace("\n", " ")
                    print(f"  💭 {snippet}…", flush=True)
                    continue

                if block.type != "tool_use":
                    continue

                input_preview = json.dumps(block.input)
                if len(input_preview) > 120:
                    input_preview = input_preview[:120] + "…"
                print(f"→ Tool: {block.name}({input_preview})", flush=True)

                if block.name == "post_slack_message":
                    result = post_slack_message(block.input, tokens)
                elif block.name == "search_slack_messages":
                    result = search_slack_messages(block.input, tokens)
                else:
                    result = f"Unknown tool: {block.name}"

                preview = result[:120] + "…" if len(result) > 120 else result
                print(f"   ↳ {preview}", flush=True)

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

            messages.append({"role": "user", "content": tool_results})


if __name__ == "__main__":
    run_agent()
