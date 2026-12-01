# Serverless Image-Processing Pipeline on AWS Lambda

Three containerised Lambda microservices (**resize**, **grayscale**, **object detection** with MobileNet-SSD), deployed with **AWS SAM**, load-tested with **Artillery on AWS Fargate** and monitored with **CloudWatch**.

`upload → S3 input bucket → Lambda (Docker image on ECR) → S3 output bucket`. Failed invocations go to an SQS queue, and an error-router Lambda writes a JSON error report to the matching output bucket.

Group project (team of 2) for the Cloud Computing course at Sapienza University of Rome. [Slides](docs/presentation.pdf)

## Main results

Each load profile (average, step, burst) was run 5 times. The analysis is in [`analysis/cloudwatch_analysis.ipynb`](analysis/cloudwatch_analysis.ipynb), and the full charts are in the [slides](docs/presentation.pdf).

- **No throttling** in any service.
- **Goodput stayed at 100%.** The only failures were a few out-of-memory errors in resize (< 1% of invocations), and Lambda's automatic retry processed those images successfully.

## Repository structure

```
.
├── template.yaml                 # SAM template: 3 Lambdas, 6 S3 buckets, log groups
├── cloud-image-pipeline/
│   ├── resize/ greyscale/ detect/   # one service each: code, Dockerfile, requirements
│   ├── monolitic/                # alternative: all three operations in one function
│   ├── error_lambda/             # SQS on-failure error router
│   ├── test_events/              # local test events + Lambda memory benchmark
│   ├── downloaderV2.py           # COCO test images, labelled by detection difficulty
│   └── image_generatorV2.py      # synthetic large images (7–20 MB)
├── load-testing/
│   ├── artillery.yaml            # traffic profiles: average, step, burst
│   ├── s3_upload_processor.js    # traffic mix across services and image sizes
│   ├── dati_resampled.csv        # test-image catalogue
│   └── sample_report.json        # example Artillery report
├── analysis/
│   ├── cloudwatch_analysis.ipynb
│   └── results/                  # aggregated CloudWatch metrics per service
└── docs/
    ├── presentation.pdf
    └── ec2_deployment.md         # alternative: the same services as EC2 workers
```

## How to run

Requirements: AWS CLI, AWS SAM CLI, Docker, Node.js and [uv](https://docs.astral.sh/uv/). The template uses the AWS Academy `LabRole`. Replace `<ACCOUNT_ID>` in the code with your AWS account ID.

**1. Build and push each image** (shown for resize; repeat for grayscale and detect):
```bash
cd cloud-image-pipeline/resize
docker build --platform linux/amd64 --provenance=false -t resize_only .
aws ecr create-repository --repository-name resize_only
aws ecr get-login-password | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com
docker tag resize_only:latest <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/resize_only:latest
docker push <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/resize_only:latest
```

**2. Deploy:**
```bash
sam deploy --guided --stack-name image-microservices
```

**3. Test locally** (from the repository root, no AWS needed):
```bash
docker run -p 9000:8080 -e LOCAL_TEST=true -e LOCAL_OUTPUT_DIR=/output \
  -v /path/to/test_images:/images:ro -v "$(pwd)/local_output":/output resize_only:latest
curl -X POST "http://localhost:9000/2015-03-31/functions/function/invocations" \
  -d @cloud-image-pipeline/test_events/event.json
```

**4. Load test:**
```bash
cd load-testing && npm install
npx artillery run-fargate --region us-east-1 --task-role-name LabRole -e burst --output report.json artillery.yaml
```

The test images and the raw CloudWatch exports are not included in the repository.
