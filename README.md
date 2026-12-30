# Hands-on | Validating training data with AWS Glue Data Quality, Amazon S3 and AWS Step Functions

[Português (Brasil)](README.pt-BR.md) · **DataGuard** · AIP-C01 · Skill 1.3.1

Support teams often keep resolved tickets to teach an assistant how to answer common questions. Before using those conversations as examples, someone needs to check what actually made it into the export.

Imagine a customer asks where to find an invoice. You can see the question in the CSV, but the answer is blank. The export finished successfully. Should that file reach the training team?

We'll use **AWS Glue Data Quality** to check four files. In **Step Functions**, you’ll follow a file from the first check to its destination in S3 and find the exact rule behind each decision.

## Meet DataGuard

DataGuard is a review step between the support team and the people preparing training data. Here, the team agrees to release a whole batch only when all seven checks pass. One bad record sends the entire file for review. The original stays in `incoming/`.

Start with `valid` as your control. The other files differ from it in **one field in record 42**. This makes it possible to explain each result. The examples are synthetic. The AWS runs and screenshots are real. You won't train a model or send customer data.

| Batch | What changed in record 42? | Expected prefix |
|---|---|---|
| `valid` | Nothing | `trusted/` |
| `null` | Empty answer | `quarantine/` |
| `duplicate` | T042 became T041 | `quarantine/` |
| `invalid` | Category changed to `other` | `quarantine/` |

## Architecture | One evaluation per batch

![The top row prepares the catalog once. The bottom row runs once per file.](architecture/1-en.png)

*The top row prepares the catalog once. The bottom row runs once per file.*

1. **S3** holds four files in separate folders.
2. The **Glue crawler** discovers columns and partitions.
3. The **Data Catalog** describes the table and where to find its data.
4. You start **Step Functions** manually with a batch name.
5. **Lambda** requests an evaluation and returns its ID. The workflow waits 20 seconds between checks.
6. **Glue Data Quality** reads the selected partition. Lambda retrieves the results for the workflow.

<details><summary>Mermaid</summary>

```mermaid
flowchart LR
 subgraph AWS["AWS Cloud • us-east-1"]
  S[(S3 incoming)] --> C[Glue Crawler] --> T[Data Catalog]
  F[Step Functions] --> L[Lambda] --> G[Glue Data Quality]
  T --> G
  G --> L
  L --> Q{Choice}
  Q -->|PASS| A[Lambda • S3 trusted]
  Q -->|FAIL| B[Lambda • S3 quarantine] --> N[SNS]
  Q -->|WAIT| W[20 s] --> L
 end
```

</details>

## Prerequisites

- [ ] Sign in to the [AWS console](https://console.aws.amazon.com/) with a sandbox identity and select **US East (N. Virginia)** throughout. Use an account where the names below are free.
- [ ] Check access to CloudShell, S3, Glue, Lambda, SNS, Step Functions and CloudWatch Logs. Your administrator can prepare the three roles in step 2. Check `iam:PassRole` and any Lake Formation restrictions. See [Glue permissions](https://docs.aws.amazon.com/glue/latest/dg/data-quality-authorization.html).
- [ ] Allow **45–75 minutes**. Use the browser terminal for the supplied scripts and the visual console for the bucket, crawler, first execution and result inspection. CloudShell includes the AWS CLI and persistent home storage. No local installation, access keys or CloudFormation.

**Cost.** Budget about US$0.20–1 for this small run in us-east-1 (December 30, 2026). The crawler and four two-worker evaluations account for most of the estimate. The runs took 138, 138, 92 and 153 seconds. Each new run adds cost. S3 and logs can accrue storage charges until removed. Check [Glue pricing](https://aws.amazon.com/glue/pricing/).

## Explore the project

📂 `hands-on-glue-data-quality/`
- 📁 `data/incoming/tickets/` — four samples, one per partition.
- 📄 [rules.dqdl](code/rules.dqdl) and [schema.py](code/schema.py) — the checks and the CSV column mapping.
- 📄 [workflow.json](code/workflow.json) and [lambda_function.py](code/lambda_function.py) — the decision flow and its AWS calls.
- 📄 [deploy.sh](code/deploy.sh) — creates one component at a time. [inspect_batches.py](code/inspect_batches.py) reads the results.

☁️ Start with a private bucket. The clone only downloads files. Starting the crawler and the workflow is what triggers paid processing.

## Resources and responsibilities

| Service | Name | Purpose |
|---|---|---|
| Amazon S3 | `dataguard-…` | Originals and routed copies. |
| IAM | `DataGuardGlue` | The crawler and evaluator can read the input. |
| IAM | `DataGuardLambda` | Allows evaluation, copying and publishing. |
| IAM | `DataGuardFlow` | Lets Step Functions invoke the function. |
| Glue Data Catalog | `dataguard.tickets` | Database and table with four partitions. |
| Glue crawler / Data Quality | `DataGuard` | A crawler discovers the schema. A separate ruleset checks the rows. |
| AWS Lambda | `DataGuard` | A single Python function performs different tasks based on the action. |
| Step Functions | `DataGuard` | Standard state machine that waits and chooses the branch. |
| Amazon SNS | `DataGuard` | Standard topic for rejected batches. |
| CloudWatch Logs | `/aws/lambda/DataGuard`, `/aws-glue/…` | Execution diagnostics. Glue groups can be shared. |

## Walkthrough

### 1. Prepare a private bucket

Open **S3 → Buckets → Create bucket**. Choose **General purpose** and **Global namespace**. Pick a unique lowercase name beginning with `dataguard-`. Use your own suffix everywhere.

![Start in N. Virginia with a general purpose bucket.](images/infra-console-01.png)

*Start in N. Virginia with a general purpose bucket.*

Leave ACLs disabled. Keep **Block all public access** checked. Leave versioning off for this disposable bucket so cleanup does not leave older versions behind.

![The files only need authenticated access.](images/infra-console-02.png)

*The files only need authenticated access.*

Keep **SSE-S3** and select **Create bucket**. In **Properties → Default encryption**, verify S3 managed keys. In our run the wizard lacked permission to reapply encryption. We confirmed SSE-S3 before uploading.

### 2. Open CloudShell and check the project

Select the terminal icon in the console. Wait for the prompt. Replace the bucket name and run these commands in the same tab.

```bash
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
export B=dataguard-your-unique-suffix
aws --version
python3 -c 'import boto3; print(boto3.__version__)'
git clone --depth 1 https://github.com/higorbarbosa/hands-on-glue-data-quality.git
cd hands-on-glue-data-quality
ls code
find data -name '*.csv'
```

![Confirm the four CSV paths before touching the catalog.](images/infra-console-03.png)

*Confirm the four CSV paths before touching the catalog.*

Run the offline check. You should see `[]`, `[4]`, `[5]` and `[6]`. These are expected failures, not Glue results yet.

```bash
python3 code/check.py
```

**IAM setup.** If the roles already exist, have their owner verify the trust policies and the bucket ARN. Otherwise an authorized administrator should review [roles.py](code/roles.py) and run the next command once in their own CloudShell with this same project, Region and `B`. The script creates three roles and one inline policy on each. It stops on name collisions.

```bash
python3 code/roles.py
```

### 3. Give each batch its own folder

Return to the lab identity. Check `echo "$B"`. Upload only the inputs and create the database that will hold the table definition.

```bash
aws s3 cp data/incoming/ "s3://$B/incoming/" --recursive
aws s3 ls "s3://$B/" --recursive
aws glue create-database --database-input '{"Name":"dataguard"}'
```

![Open the bucket’s Objects tab to find incoming/.](images/infra-console-04.png)

*Open the bucket’s Objects tab to find incoming/.*

Open **incoming/ → tickets/**. The text before the equals sign becomes the partition key. The part after it identifies the batch.

![Four folders share the same schema.](images/infra-console-05.png)

*Four folders share the same schema.*

Open **batch=valid/**. Keep exactly one CSV in each partition. The function evaluates the partition and copies the file with the expected name.

![A single source file makes the decision unambiguous.](images/infra-console-06.png)

*A single source file makes the decision unambiguous.*


### 4. Discover the table in the Glue console

Open **AWS Glue → Data Catalog → Crawlers/Classifiers → Create crawler**. Enter `DataGuard` and choose **Next**.

![Name the crawler so you can find its run later.](images/infra-create-07.png)

*Name the crawler so you can find its run later.*

For existing tables, leave **Not yet** selected. We have a database and files, but the table still needs to be discovered. Choose **Add a data source**.

![The source is a folder in S3.](images/infra-create-08.png)

*The source is a folder in S3.*

Choose **S3 → In this account**. Enter `s3://YOUR-BUCKET/incoming/tickets/` with your bucket name. Keep **Crawl all sub-folders**. Our console showed a connection-list warning. Direct S3 access in this lab needs no custom connection. Check the path and role if S3 itself is inaccessible.

![Keep the path above the four batch folders.](images/infra-create-09.png)

*Keep the path above the four batch folders.*

Select **Add an S3 data source**. If you chose the bucket root, edit it now. Otherwise a later crawl could include rejected files.

![Confirm that the source ends in incoming/tickets/.](images/infra-create-10.png)

*Confirm that the source ends in incoming/tickets/.*

Choose **Next → Use another role → DataGuardGlue**. Keep Lake Formation credentials unchecked for this IAM-based sandbox. If your catalog is governed by Lake Formation, ask its administrator for the appropriate grants.

![Reuse the Glue role prepared in step 2.](images/infra-create-11.png)

*Reuse the Glue role prepared in step 2.*

Choose **Next**. Under **Target database** select `dataguard`. Leave the table prefix blank so the folder gives the table its name. Choose **On demand**.

![On demand prevents scheduled runs.](images/infra-create-12.png)

*On demand prevents scheduled runs.*

Select **Next** and compare the source, role and database with your choices.

![Review before creating the crawler.](images/infra-create-13.png)

*Review before creating the crawler.*

Select **Create crawler**. Once the details page opens, select **Run crawler** once. Processing is billed from this point.

![Creating the crawler and running it are separate actions.](images/infra-create-14.png)

*Creating the crawler and running it are separate actions.*

Refresh **Crawler runs** until **Completed**. Select the link under **Table changes**. If you see multiple tables, check the path and whether the CSV headers match before continuing.

![The run discovered tickets and four partitions in 37 seconds.](images/infra-create-15.png)

*The run discovered tickets and four partitions in 37 seconds.*

### 5. Check what Glue actually read

Back in CloudShell, compare the first two CSV lines with the column names. If you opened another terminal, return to `~/hands-on-glue-data-quality` and export `B` and the Region again.

```bash
head -2 data/incoming/tickets/batch=valid/dataset-valid.csv
aws glue get-table --database-name dataguard --name tickets \
  --query 'Table.[StorageDescriptor.Columns[].Name,PartitionKeys[].Name]'
```

![Our crawler inferred col0 through col3 and correctly recognized batch.](images/infra-create-16.png)

*Our crawler inferred col0 through col3 and correctly recognized batch.*

A rule on `answer` needs a column with that name. Run [schema.py](code/schema.py). It checks the location, partition key and expected column order, sets four string columns and tells the reader to skip one header line. It doesn't rewrite any CSV. Run the previous query again.

```bash
python3 code/schema.py
```

![Confirm ticket_id, category, question, answer and the batch partition key.](images/infra-verify-24.png)

*Confirm ticket_id, category, question, answer and the batch partition key.*

Read [rules.dqdl](code/rules.dqdl) before creating the ruleset. Why check both completeness and length? A blank CSV string can pass [IsComplete](https://docs.aws.amazon.com/glue/latest/dg/dqdl-rule-types-IsComplete.html). Requiring a positive length also catches an empty string. Whitespace-only answers would need another check.

```bash
cat code/rules.dqdl
bash code/deploy.sh rules
aws glue get-data-quality-ruleset --name DataGuard --query Ruleset --output text
```

![The seven checks cover questions, answers, IDs, categories and batch size.](images/infra-verify-25.png)

*The seven checks cover questions, answers, IDs, categories and batch size.*

### 6. Connect the evaluator to the workflow

The next commands use AWS CLI inside the console. Read [deploy.sh](code/deploy.sh) first. Run one line at a time and stop if any fails. First create the notification destination.

```bash
bash code/deploy.sh topic
```

Open **Amazon SNS → Topics → DataGuard → Subscriptions**. Leave the list empty. You can verify that SNS accepted a publication using the returned message ID. With no subscriptions, nobody receives an email.

![The lab checks publication without collecting an email address.](images/infra-console-36.png)

*The lab checks publication without collecting an email address.*

Now create the function and state machine. The script packages the Python file into `handler.zip` and substitutes your account ID in a local copy of the workflow. Keep `local.json` private.

```bash
bash code/deploy.sh function
bash code/deploy.sh flow
```

![The function starts in Pending. The script waits until it becomes active.](images/infra-create-17.png)

*The function starts in Pending. The script waits until it becomes active.*

Open **Lambda → Functions → DataGuard → Configuration → Environment variables**. Check `BUCKET` against your own bucket. In **Code**, look for `pushDownPredicate`. For `valid` it selects `batch='valid'`, keeping the other 300 records out of this evaluation.

![BUCKET holds the name without the s3:// prefix.](images/infra-verify-18.png)

*BUCKET holds the name without the s3:// prefix.*

In **Step Functions → State machines**, open `DataGuard`. This is a **Standard** workflow. While Glue works, the wait state avoids keeping Lambda running.

![Check that the state machine is Active.](images/infra-verify-19.png)

*Check that the state machine is Active.*

![The decision applies to the entire file. A technical error stops the execution.](architecture/2-en.png)

*The decision applies to the entire file. A technical error stops the execution.*

1. **Glue** checks the partition against all seven rules.
2. **Lambda** distinguishes a pending job from finished checks.
3. **Choice** reads `$.report.status`. A `WAIT` loops back to the timer.
4. All checks pass. Lambda copies the CSV into `trusted/`.
5. A failed check sends a copy to `quarantine/`.
6. Only this second route publishes to **SNS**. A failed Glue job or incomplete evaluation raises an error before copying.

### 7. Start with the control file

Choose **Start execution**. Enter `valid` in **Name** and replace the sample input with the following JSON. The name helps you find the execution. The input selects the data.

```json
{"batch":"valid"}
```

![Confirm both fields before starting the paid evaluation.](images/infra-verify-21.png)

*Confirm both fields before starting the paid evaluation.*

Click **Start execution** once. In **Graph view**, follow **Evaluate → Wait for Glue → Read results**. Seeing the same states several times is normal. The workflow reuses the same run ID.

![The timer prevents a tight polling loop.](images/infra-verify-20.png)

*The timer prevents a tight polling loop.*

Select **Execution input and output**. Look for `status: trusted`, an empty `failed` list and the key `trusted/dataset-valid.csv`. Our first execution finished in 2 minutes and 23 seconds.

![The control batch reached the trusted branch.](images/infra-verify-22.png)

*The control batch reached the trusted branch.*

For a closer look, select **Evaluate** in the execution graph and copy `run` from the step output. Replace the sample value below. The query reads an existing result.

```bash
RUN=dqrun-REPLACE_ME
RESULT=$(aws glue get-data-quality-ruleset-evaluation-run --run-id "$RUN" --query 'ResultIds[0]' --output text)
aws glue get-data-quality-result --result-id "$RESULT" \
  --query 'RuleResults[].[Name,Result,EvaluatedRule]' --output table
```

![Every rule returned PASS on the control partition.](images/infra-verify-26.png)

*Every rule returned PASS on the control partition.*


### 8. Introduce one defect at a time

Return to **State machines → DataGuard → Start execution**. Repeat the previous step once per row. Use the exact lowercase names so that the inspection script can find the executions. Keep the quotes around `"null"`. This is a folder name.

| Name | Input | Question |
|---|---|---|
| `null` | `{"batch":"null"}` | Which check catches the empty answer? |
| `duplicate` | `{"batch":"duplicate"}` | How many IDs remain unique? |
| `invalid` | `{"batch":"invalid"}` | What happens to an unknown category? |

We used [run.sh](code/run.sh) from CloudShell to start those three executions close together. If you used the buttons above, **skip this block**. Run sequentially if your account limits concurrent evaluations.

```bash
for batch in null duplicate invalid; do bash code/run.sh "$batch"; done
```

![The control had finished while the other batches were still running.](images/infra-verify-23.png)

*The control had finished while the other batches were still running.*

Refresh **Executions**. Four green results can look surprising. **Succeeded** means Step Functions completed the assigned work. Moving a bad batch to quarantine is a successful outcome.

![All four workflows completed, but only one file qualified.](images/infra-verify-28.png)

*All four workflows completed, but only one file qualified.*

Open **null → Execution input and output**. The CSV reader returned an empty string. `IsComplete` passed and `ColumnLength "answer" > 0` failed.

![Rule_4 found an answer with zero characters.](images/infra-verify-29.png)

*Rule_4 found an answer with zero characters.*

Scroll to **Events**. Follow the last Choice transition to **Quarantine and notify**. If the workflow itself fails, inspect the first failed task before trusting any output.

![Use the execution history to retrace the branch.](images/infra-verify-30.png)

*Use the execution history to retrace the branch.*

Open **duplicate**. Record 42 now uses T041. Both records 41 and 42 have a repeated ID. That leaves **98 unique rows out of 100**, even though we edited only one value.

![Rule_5 rejected the batch with the repeated ticket ID.](images/infra-verify-31.png)

*Rule_5 rejected the batch with the repeated ticket ID.*

Open **invalid**. The category `other` is absent from the accepted list. The business rule here requires every row to match, so 99% compliance still sends the batch to quarantine.

![Rule_6 caught the category outside the allowed set.](images/infra-verify-32.png)

*Rule_6 caught the category outside the allowed set.*

### 9. Check the evidence in S3 and Glue

Run the read-only report from the project folder. It follows each execution to its Glue evaluation. Look for **100 rows per run**. A count of 400 would mean the evaluation included other batches.

```bash
python3 code/inspect_batches.py
```

![One file passed all seven rules. Each other file failed a different rule and received an SNS message ID.](images/infra-verify-27.png)

*One file passed all seven rules. Each other file failed a different rule and received an SNS message ID.*

| Batch | Checks passed | Observed metric | Glue time |
|---|---|---|---|
| valid | 7/7 | RowCount = 100 | 138 s |
| null | 6/7 | MinimumLength = 0 | 138 s |
| duplicate | 6/7 | Uniqueness = 0.98 | 92 s |
| invalid | 6/7 | Compliance = 0.99 | 153 s |

Open the bucket in S3. A prefix appears when the first object is written there. You didn't need to create destination folders manually.

![The original input and the two destinations coexist.](images/infra-verify-33.png)

*The original input and the two destinations coexist.*

Open **trusted/**. This is the only prefix a downstream training process should read in this example.

![Only dataset-valid.csv passed.](images/infra-verify-34.png)

*Only dataset-valid.csv passed.*

Open **quarantine/**. You can now tell the support team which field to fix in each file. For a new review, retain the original and use a new version. This lab accepts only the four supplied batch names.

![The three rejected files remain separate from the approved data.](images/infra-verify-35.png)

*The three rejected files remain separate from the approved data.*

## How would this reach a training pipeline?

![Optional production design. These additional services were not deployed.](architecture/3-en.png)

*Optional production design. These additional services were not deployed.*

1. Write an immutable batch to S3 with a unique key and record its version.
2. Use EventBridge to watch only finished inputs. Ignore outputs to avoid triggering the same flow again.
3. Extend DataGuard to register new partitions, deduplicate events and check that the source version has not changed before copying.
4. Limit training access to approved S3 objects. Add privacy, label distribution and semantic checks before release.
5. Use SageMaker Pipelines for evaluation and training.
6. Review the resulting model in Model Registry. Data quality and model approval answer different questions.

## 10. Clean up the sandbox

Confirm all four executions have finished and no crawler is running. Check the names below. If any resource belongs to another project, stop. Deleting a database can remove its other tables.

```bash
echo "$B"
aws s3 ls "s3://$B/" --recursive
aws glue get-tables --database-name dataguard --query 'TableList[].Name'
```

![Expect four inputs, four copies and only the tickets table.](images/infra-cleanup-37.png)

*Expect four inputs, four copies and only the tickets table.*

Review [cleanup.sh](code/cleanup.sh). Replace the example with the same bucket name. It requests deletion of the state machine, removes Lambda and its logs, SNS, the ruleset, crawler, table and database, then clears the sample keys and removes the empty bucket.

```bash
bash code/cleanup.sh dataguard-your-unique-suffix
```

![The bucket can be removed once the lab objects are gone.](images/infra-cleanup-38.png)

*The bucket can be removed once the lab objects are gone.*

If cleanup stops at `DeleteDatabase`, check the Glue permissions on the catalog, database, tables and `userDefinedFunction/dataguard/*`. We had to correct that permission and finish the remaining commands separately. Check the current inventory before resuming.

Refresh the consoles and run [inventory.py](code/inventory.py). Step Functions deletion can take a few minutes. Historical events and metrics can outlive the resources.

```bash
python3 code/inventory.py
```

![Our final inventory returned zero for all seven resource types.](images/infra-cleanup-39.png)

*Our final inventory returned zero for all seven resource types.*

In **CloudWatch → Log groups**, check `/aws-glue/crawlers` and `/aws-glue/data-quality/`. Remove only streams from your own crawler and run IDs. Delete a group only if you created it for this lab and verified no other workloads use it.

**Reusable IAM roles.** Keep the roles if they are shared or reserved for future labs. Review the bucket ARN before reuse. For a disposable setup only, open **IAM → Roles**, select each dedicated role from the resource table and confirm **Delete**. Remove the local project copy from CloudShell once you have saved any personal work.

## Troubleshooting

- **AccessDenied.** Look at the principal and action in the error. The console user, Glue, Lambda and Step Functions each use different permissions. After an IAM update, allow time for propagation.
- **ExecutionAlreadyExists.** Standard execution names cannot be immediately reused. Inspect the existing execution. A new name requires adjusting the report and incurs another evaluation.
- **Unexpected results.** Check the four partition values, header setting and the exact file paths before rerunning. For `FAILED` jobs, inspect Glue logs. A technical failure should never release a file.

## Exam tips · AIP-C01

- A crawler discovers structure. DQDL defines which data meets your requirements. A Choice state applies the decision.
- Quarantine holds data for investigation. A dead-letter queue holds messages that a consumer could not process.

## Summary and conclusion

The export looked healthy. Each file contained 100 records. Yet one answer was empty, one ID appeared twice and one category fell outside the contract. Checking row counts alone would have released all four files.

DataGuard gave the team a specific correction for each rejected batch. The remaining question is whether the approved answers are actually useful, accurate and representative. Seven structural checks cannot answer that. A human review and a representative evaluation set are the next steps.

