# Questions API on AWS (FastAPI, Lambda, DynamoDB, SAM)

A small serverless HTTP API that stores and searches quiz questions and answers. FastAPI runs inside one AWS Lambda function behind API Gateway, data lives in a DynamoDB table, and the whole stack is defined with AWS SAM and deployed from GitHub Actions.

> **Status: practice project (2022 to 2024).** It was deployed to `us-east-1`, but the API Gateway URLs it produced no longer resolve, so there is no live demo. Nothing here is a production service. Formerly named `aws-sam-exam-api`.

## Architecture

```mermaid
flowchart TD
    C["HTTP client"] --> G["API Gateway<br/>stage Prod, any method on /{proxy+}"]
    G --> L["Lambda, Python 3.10<br/>FastAPI through Mangum"]
    L --> D[("DynamoDB<br/>table Questions<br/>key: id + answer_text")]
```

Every request goes to the same Lambda function. FastAPI does the routing and validates the body with Pydantic; the function reads and writes the table with `boto3`. The function's IAM policy is SAM's `DynamoDBCrudPolicy`, limited to that one table.

## Deployment pipeline

```mermaid
flowchart TD
    P["push or pull request"] --> S["SonarCloud scan<br/>and quality gate"]
    S -->|"branch is main"| B["sam build<br/>--use-container"]
    B --> K["sam package<br/>to the artifacts bucket"]
    K --> Y["sam deploy<br/>CloudFormation stack"]
    S -->|"other branches"| X["stop: scan only"]
```

Two workflows in `.github/workflows/`: `pipeline.yaml` runs on `main` and does all four steps; `pipeline-dev.yaml` runs on every other branch and only does the SonarCloud scan. AWS access uses repository secrets plus an assumed IAM role (`configure-aws-credentials`), not keys in the code.

## What the API offers

Defined in `app/main.py` and `app/api/api_v1/endpoints/questions.py`. A question item has `id`, `exam_number`, `question_type` (`CHECK`, `RADIO` or `RADIO_BOOL`), `answer_text`, `is_correct` and `last_modified`; the table key is `id` plus `answer_text`, so each answer is its own item.

| Route | What it does |
| --- | --- |
| `GET /ok`, `GET /test` | Returns `"ok"` |
| `GET /api/v1/questions/` | Scans the whole table |
| `GET /api/v1/questions/{id}/{answer_text}` | Reads one item by its full key |
| `PUT /api/v1/questions/` | Writes one item |
| `PUT /api/v1/questions/batch` | Writes a list of items |
| `DELETE /api/v1/questions/{id}/{answer_text}` | Deletes one item |
| `POST /api/v1/questions/search/begins_with` | Search by prefix |
| `POST /api/v1/questions/search/contains` | Search by substring |
| `POST /api/v1/questions/search/query_eq` | Search by exact key plus filters |

FastAPI also serves its interactive documentation under `/docs`.

## The case

**Problem.** A scraper collected quiz questions and answers, and that data needed a place to live and a way to be read and searched over HTTP, without running a server all day. (The scraping side is in other repositories.)

**Decisions.**
- **One Lambda with FastAPI, not one function per route.** SAM maps `/{proxy+}` to a single function and Mangum adapts API Gateway events to FastAPI.
- **DynamoDB with a composite key (`id` + `answer_text`).** Each answer is one item, and reading one answer by its full key is a direct lookup; searches by other fields are scans.
- **Infrastructure as code with SAM, and a pipeline that deploys it.** The stack, table, role and API come from `template.yaml`; a push to `main` builds, packages and deploys it, and a quality gate runs first.

**Result.** The stack deployed to `us-east-1` through this pipeline, as a learning exercise. I never measured latency, throughput or cost, so there are no numbers to quote.

## Cost and teardown

I have no invoice figures for this project. What the template creates, and how each part is billed:

- **Lambda and API Gateway:** billed per request. With no traffic, nothing accrues.
- **DynamoDB:** the table uses provisioned capacity (10 read and 5 write units). Provisioned capacity is billed by the hour whether or not it is used, unless the account's free tier covers it. See the [DynamoDB pricing page](https://aws.amazon.com/dynamodb/pricing/) for the current rates and free tier.
- **S3:** SAM stores the packaged code in a bucket; small, but it stays until you delete it.

To remove the application:

```bash
aws cloudformation delete-stack --stack-name quiz01-scraper-stk2 --region us-east-1
```

That deletes the table with its data, the Lambda function, the API and the role. Buckets that SAM created for packaged code (`resolve_s3`) and the pipeline's own roles and artifacts bucket (their names suggest they were created by `sam pipeline bootstrap`) are not part of that stack; empty and delete them from the S3 and CloudFormation consoles if you no longer need them.

## Run it yourself

You need the [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html), Docker and an AWS account with credentials configured.

```bash
sam build --use-container
sam deploy --guided
```

`samconfig.toml` holds the settings of the original stack (name `quiz01-scraper-stk2`, region `us-east-1`); `--guided` lets you choose your own. The table name `Questions` is fixed in `template.yaml`, so two copies of the stack cannot share a region and account. To reuse the GitHub Actions pipeline, replace the role, bucket and stack values at the top of both workflow files with your own and add your repository secrets.

## Known limits

- **No authentication.** The `Auth` blocks in `template.yaml` are commented out and CORS allows every origin, so anyone with the URL can read and write.
- **The tests are leftovers from the SAM "hello world" template.** `tests/unit` calls `app.lambda_handler` and `tests/integration` looks for a `HelloWorldApi` output; neither exists in this application, so they do not test the Questions API.
- **`begins_with` and `contains` searches scan the table**, so they read everything and get slower and costlier as it grows; `query_eq` uses a key query.
- **Old dependency pins:** FastAPI 0.68 and Pydantic 1.
