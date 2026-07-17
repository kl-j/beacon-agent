# Beacon — AWS News Filter Agent

A personal, unattended agent for AWS Student Builders group leaders. Beacon wakes up on its own every day, reads the AWS "What's New" feed, filters it down to only what's relevant to a student builder community, and emails a short digest — no dashboards, no manual triggering.

Built for the [AWS Weekend Agent Challenge](https://aws.amazon.com/).

## Architecture

```
EventBridge Scheduler (daily cron)
        │
        ▼
   AWS Lambda (Python)
        │
        ├─▶ Fetch AWS "What's New" RSS feed
        ├─▶ Amazon Bedrock (Claude Haiku 4.5) — filter & summarize
        └─▶ Amazon SES — send the digest email
```

No step in this chain requires a human to click anything. EventBridge Scheduler fires Lambda on a cron schedule; Lambda does the fetching, thinking, and sending; SES delivers the result.

## AWS Services Used

- **AWS Lambda** — runs the agent logic
- **Amazon EventBridge Scheduler** — triggers Lambda daily, unattended
- **Amazon Bedrock** — Claude Haiku 4.5 filters and summarizes the feed
- **Amazon SES** — sends the digest email
- **IAM** — scoped permissions for Lambda to call Bedrock and SES
- **CloudWatch Logs** — execution records, used as evidence the agent runs on schedule

## Repo Contents

```
.
├── lambda_function.py       # the Lambda handler — all agent logic lives here
├── iam-policy.json          # inline IAM policy to attach to the Lambda execution role
├── README.md                # this file
└── screenshots/             # evidence of unattended execution (add your own)
    ├── scheduler.png         # EventBridge Scheduler config + next invocation time
    ├── cloudwatch-log.png    # a log entry from a scheduled (not manual) run
    └── email-digest.png      # the resulting email in the inbox
```

## Deploy It Yourself (AWS Console)

### 1. Verify SES email addresses

- **SES console → Verified identities → Create identity**
- Verify an email address to send from, and one to receive at (can be the same address — this is fine while in SES sandbox mode, since it's a personal agent)

### 2. Enable Bedrock model access

- **Bedrock console → Model access**
- Enable **Claude Haiku 4.5**. Cross-Region inference profiles route across multiple regions (e.g. `us-east-1`, `us-east-2`, `us-west-2`), so make sure the model is enabled in each region the profile might use, or you may hit a permissions error even after enabling it in your primary region.

### 3. Create the IAM role

- **IAM console → Roles → Create role → AWS service → Lambda**
- Attach the managed policy `AWSLambdaBasicExecutionRole`
- Add the contents of [`iam-policy.json`](./iam-policy.json) as an inline policy

### 4. Create the Lambda function

- **Lambda console → Create function → Author from scratch**
- Runtime: **Python 3.12** (or later)
- Execution role: the one created in step 3
- Paste in [`lambda_function.py`](./lambda_function.py), click **Deploy**
- **Configuration → General configuration**: set **Handler** to `lambda_function.lambda_handler`, timeout to **30 seconds**
- **Configuration → Environment variables**, add:

  | Key                | Value                                                                                      |
  | ------------------ | ------------------------------------------------------------------------------------------ |
  | `SES_SENDER`       | your verified sender email                                                                 |
  | `SES_RECIPIENT`    | your verified recipient email                                                              |
  | `FOCUS_AREAS`      | `AWS Student Builders programs, AI agents, Amazon Bedrock, free tier services, serverless` |
  | `BEDROCK_MODEL_ID` | `us.anthropic.claude-haiku-4-5-20251001-v1:0`                                              |
  | `LOOKBACK_HOURS`   | `24`                                                                                       |

### 5. Test manually before scheduling

Run a test event (`{}` is fine) from the Lambda console and confirm the email arrives before wiring up the schedule.

### 6. Create the EventBridge schedule

- **EventBridge console → Scheduler → Create schedule**
- Recurring, cron-based: `0 13 * * ? *` (≈ 7am local time, adjust as needed)
- Target: **AWS Lambda → Invoke**, select this function
- Execution role: let EventBridge **create a new role** — it will auto-scope `lambda:InvokeFunction` to just this function

### 7. Confirm unattended execution

Check **CloudWatch → Log groups → /aws/lambda/aws-news-filter** for an invocation at the scheduled time with no corresponding manual "Test" click, and confirm the email arrived at the same timestamp.

## Known Issues & Fixes (encountered while building this)

- **`Runtime.HandlerNotFound: Handler 'lambda_handler' missing on module 'lambda_function'`** — the function name in the code must match the Handler setting in Lambda's configuration exactly (`lambda_function.<function_name>`). Fixed by naming the function `lambda_handler` in code to match the console default.
- **`ResourceNotFoundException: This model version has reached the end of its life`** — the original model ID used during early development was deprecated. Fixed by switching to the current `us.anthropic.claude-haiku-4-5-20251001-v1:0` cross-Region inference profile, which also requires updating the IAM policy resource ARNs to include both the inference profile and the underlying foundation model.

## License

MIT
