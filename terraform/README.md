# Terraform Infrastructure for Sentellent Agent

This directory contains Infrastructure as Code (IaC) for deploying the Sentellent Agent to AWS.

## Resources Provisioned

- **VPC** with public and private subnets
- **ECS Cluster** (Fargate) for container orchestration
- **ECR Repositories** for Docker images
- **Application Load Balancer** for routing
- **CloudFront Distribution** for HTTPS and caching
- **CloudWatch Log Groups** for logging
- **IAM Roles** for ECS tasks
- **Security Groups** for network access control

## Prerequisites

1. AWS CLI configured with credentials
2. Terraform >= 1.0.0
3. Docker for building images

## Usage

### 1. Initialize Terraform

```bash
cd terraform
terraform init
```

### 2. Configure Variables

```bash
# Copy example variables file
cp terraform.tfvars.example terraform.tfvars

# Edit with your values
# Or use environment variables:
export TF_VAR_google_client_id="your-client-id"
export TF_VAR_google_client_secret="your-client-secret"
export TF_VAR_openai_api_key="sk-or-..."
export TF_VAR_gemini_api_key="AIza..."
export TF_VAR_nextauth_secret="your-secret"
```

### 3. Plan Infrastructure

```bash
terraform plan
```

### 4. Apply Infrastructure

```bash
terraform apply
```

### 5. Get Outputs

```bash
terraform output
```

## Important Outputs

| Output | Description |
|--------|-------------|
| `application_url` | The CloudFront HTTPS URL |
| `ecr_backend_repository_url` | ECR URL for backend images |
| `ecr_frontend_repository_url` | ECR URL for frontend images |
| `alb_dns_name` | ALB DNS name |

## Destroying Infrastructure

```bash
terraform destroy
```

⚠️ **Warning**: This will delete all resources including the database!

## State Management

For production, configure remote state in S3:

```hcl
terraform {
  backend "s3" {
    bucket         = "sentellent-terraform-state"
    key            = "prod/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "terraform-locks"
  }
}
```

## Architecture

```
Internet
    │
    ▼
CloudFront (HTTPS)
    │
    ▼
Application Load Balancer
    │
    ├── /chat, /api/* → Backend ECS Service (Port 8000)
    │
    └── /* → Frontend ECS Service (Port 3000)
```
