import json
import os
import re
import urllib.request
import boto3
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

RSS_URL = "https://aws.amazon.com/about-aws/whats-new/recent/feed/"
FOCUS_AREAS = os.environ.get(
    "FOCUS_AREAS",
    "AWS Student Builders programs, AI agents, Amazon Bedrock, free tier services, serverless (Lambda/EventBridge)"
)
SENDER = os.environ["SES_SENDER"]
RECIPIENT = os.environ["SES_RECIPIENT"]
MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
LOOKBACK_HOURS = int(os.environ.get("LOOKBACK_HOURS", "24"))

bedrock = boto3.client("bedrock-runtime")
ses = boto3.client("ses")


def fetch_rss(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.read().decode("utf-8")


def _tag(block, tag):
    m = re.search(rf"<{tag}>(?:<!\[CDATA\[(.*?)\]\]>|(.*?))</{tag}>", block, re.S)
    if not m:
        return ""
    return (m.group(1) or m.group(2) or "").strip()


def parse_items(xml_text):
    items = []
    for block in re.findall(r"<item>(.*?)</item>", xml_text, re.S):
        items.append({
            "title": _tag(block, "title"),
            "link": _tag(block, "link"),
            "description": _tag(block, "description"),
            "pubDate": _tag(block, "pubDate"),
        })
    return items


def filter_recent(items, hours):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    recent = []
    for item in items:
        try:
            pub = parsedate_to_datetime(item["pubDate"])
            if pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if pub >= cutoff:
            recent.append(item)
    return recent


def build_prompt(items, focus_areas):
    listing = "\n".join(
        f"- {i['title']}: {i['description'][:300]} ({i['link']})" for i in items
    )
    return f"""You're helping an AWS Student Builders community leader stay on top of AWS "What's New" announcements.

Focus areas: {focus_areas}

Today's raw announcements:
{listing}

Select only announcements genuinely relevant to the focus areas above. If none are relevant, say so plainly in one sentence.
Return at most 3 bullet points. Each bullet: one sentence on what's new, one sentence on why it matters for a student builder community, and the link.
Be concise. No preamble, no closing remarks."""


def call_bedrock(prompt):
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 600,
        "messages": [{"role": "user", "content": prompt}],
    }
    resp = bedrock.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps(body),
        contentType="application/json",
        accept="application/json",
    )
    payload = json.loads(resp["body"].read())
    return payload["content"][0]["text"]


def send_email(subject, body_text):
    ses.send_email(
        Source=SENDER,
        Destination={"ToAddresses": [RECIPIENT]},
        Message={
            "Subject": {"Data": subject},
            "Body": {"Text": {"Data": body_text}},
        },
    )


def lambda_handler(event, context):
    xml_text = fetch_rss(RSS_URL)
    items = parse_items(xml_text)
    recent = filter_recent(items, LOOKBACK_HOURS)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if not recent:
        summary = "No AWS 'What's New' announcements in the lookback window today."
    else:
        prompt = build_prompt(recent, FOCUS_AREAS)
        summary = call_bedrock(prompt)

    send_email(f"AWS News Filter - {today}", summary)

    return {"statusCode": 200, "body": summary}