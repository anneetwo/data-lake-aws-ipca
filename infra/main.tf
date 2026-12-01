# Infraestrutura do data lake: dois buckets (raw e curated) e uma Lambda que
# transforma cada arquivo que chega na raw. Roda igual na AWS real e no
# LocalStack (com `tflocal`, que aponta o provider para o emulador).

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }
}

provider "aws" {
  region = var.regiao
}

resource "aws_s3_bucket" "raw" {
  bucket        = var.bucket_raw
  force_destroy = true
}

resource "aws_s3_bucket" "curated" {
  bucket        = var.bucket_curated
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "bloqueio" {
  for_each                = { raw = aws_s3_bucket.raw.id, curated = aws_s3_bucket.curated.id }
  bucket                  = each.value
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# --- Permissões da Lambda: ler a raw, escrever na curated, gravar logs ---

data "aws_iam_policy_document" "assume_lambda" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "lambda" {
  name               = "ipca-transformar-role"
  assume_role_policy = data.aws_iam_policy_document.assume_lambda.json
}

data "aws_iam_policy_document" "lambda" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.raw.arn}/*"]
  }
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.curated.arn}/*"]
  }
  statement {
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "lambda" {
  role   = aws_iam_role.lambda.id
  policy = data.aws_iam_policy_document.lambda.json
}

# --- Lambda ---

data "archive_file" "lambda" {
  type        = "zip"
  source_file = "${path.module}/../lambda_fn/transformar.py"
  output_path = "${path.module}/build/transformar.zip"
}

resource "aws_lambda_function" "transformar" {
  function_name    = "ipca-transformar"
  role             = aws_iam_role.lambda.arn
  handler          = "transformar.handler"
  runtime          = "python3.12"
  timeout          = 60
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256

  environment {
    variables = {
      CURATED_BUCKET = aws_s3_bucket.curated.bucket
    }
  }
}

resource "aws_lambda_permission" "s3" {
  statement_id  = "PermitirS3"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.transformar.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.raw.arn
}

# Cada arquivo .json que chega na raw dispara a Lambda
resource "aws_s3_bucket_notification" "raw" {
  bucket = aws_s3_bucket.raw.id
  lambda_function {
    lambda_function_arn = aws_lambda_function.transformar.arn
    events              = ["s3:ObjectCreated:*"]
    filter_suffix       = ".json"
  }
  depends_on = [aws_lambda_permission.s3]
}
