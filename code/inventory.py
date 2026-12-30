"""Read-only inventory of the seven named lab resources."""
import os
import boto3

bucket = os.environ["B"]


def count(service, operation, key, field, expected="DataGuard"):
    client = boto3.client(service, region_name="us-east-1")
    if client.can_paginate(operation):
        pages = client.get_paginator(operation).paginate()
    else:
        pages = [getattr(client, operation)()]
    values = (item[field] if field else item for page in pages for item in page[key])
    print(key, sum(value.split(":")[-1] == expected for value in values))


count("s3", "list_buckets", "Buckets", "Name", bucket)
count("glue", "list_crawlers", "CrawlerNames", None)
count("glue", "get_databases", "DatabaseList", "Name", "dataguard")
count("glue", "list_data_quality_rulesets", "Rulesets", "Name")
count("lambda", "list_functions", "Functions", "FunctionName")
count("sns", "list_topics", "Topics", "TopicArn")
count("stepfunctions", "list_state_machines", "stateMachines", "name")
