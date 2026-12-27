"""Shared fixtures: the Questions API running against an in-memory DynamoDB.

Nothing here needs an AWS account, credentials or network access: moto
intercepts every boto3 call, and the credentials below are dummy values.
"""
import importlib
import os
import sys

import boto3
import pytest
from moto import mock_aws

TABLE_NAME = "Questions"

# Names of the modules that create a boto3 resource at import time. They are
# re-imported inside each test's mock so the resource is bound to the fake.
_APP_MODULES = (
    "main",
    "api.api_v1.api",
    "api.api_v1.endpoints.questions",
)


@pytest.fixture
def aws_env(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("APP_NAME", "quiz01-scraper-test")
    monkeypatch.setenv("API_TABLE_PYSICAL_ID", TABLE_NAME)


@pytest.fixture
def table(aws_env):
    """An empty DynamoDB table with the same key schema as template.yaml."""
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name="us-east-1")
        yield resource.create_table(
            TableName=TABLE_NAME,
            KeySchema=[
                {"AttributeName": "id", "KeyType": "HASH"},
                {"AttributeName": "answer_text", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "id", "AttributeType": "S"},
                {"AttributeName": "answer_text", "AttributeType": "S"},
            ],
            ProvisionedThroughput={
                "ReadCapacityUnits": 10,
                "WriteCapacityUnits": 5,
            },
        )


@pytest.fixture
def client(table):
    """A FastAPI TestClient whose boto3 resource points at the fake table."""
    for name in _APP_MODULES:
        sys.modules.pop(name, None)
    main = importlib.import_module("main")
    from fastapi.testclient import TestClient

    yield TestClient(main.app)
    for name in _APP_MODULES:
        sys.modules.pop(name, None)


def make_item(**overrides):
    item = {
        "id": "q1",
        "exam_number": 1,
        "question_type": "RADIO",
        "answer_text": "Paris",
        "is_correct": True,
        "last_modified": "2024-01-01T00:00:00",
    }
    item.update(overrides)
    return item


@pytest.fixture
def seeded(table):
    """Five items spread over two questions, written straight to the table."""
    items = [
        make_item(id="q1", answer_text="Paris", is_correct=True),
        make_item(id="q1", answer_text="Parma", is_correct=False),
        make_item(id="q1", answer_text="Lyon", is_correct=False),
        make_item(id="q2", exam_number=2, question_type="CHECK",
                  answer_text="Paris is in France", is_correct=True),
        make_item(id="q2", exam_number=2, question_type="CHECK",
                  answer_text="Rome", is_correct=False),
    ]
    with table.batch_writer() as writer:
        for item in items:
            writer.put_item(Item=item)
    return items
