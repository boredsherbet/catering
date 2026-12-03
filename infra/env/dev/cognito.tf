resource "aws_cognito_user_pool" "main" {
  name                     = "${var.project}-${var.env}-owners"
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]
  deletion_protection      = "INACTIVE"
  user_pool_tier           = "ESSENTIALS"

  username_configuration {
    case_sensitive = false
  }

  password_policy {
    minimum_length                   = 8
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = false
    temporary_password_validity_days = 7
  }

  mfa_configuration = "OPTIONAL"
  software_token_mfa_configuration {
    enabled = true
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }
  email_configuration {
    # TODO: This needs to be changed to a specified email,
    # or we need auth to send from a tenant specified email.
    email_sending_account = "COGNITO_DEFAULT"
  }

  schema {
    name                = "tenant_id"
    attribute_data_type = "String"
    mutable             = true # must be true so the Lambda can set it
    string_attribute_constraints {
      min_length = 1
      max_length = 64
    }
  }

  lambda_config {
    # WARN: not an actual signup lambda.
    post_confirmation = module.health_check.arn
  }
}

resource "aws_lambda_permission" "cognito_post_confirm" {
  statement_id  = "AllowCognitoInvoke"
  action        = "lambda:InvokeFunction"
  function_name = module.health_check.function_name
  principal     = "cognito-idp.amazonaws.com"
  source_arn    = aws_cognito_user_pool.main.arn
}


resource "aws_cognito_user_pool_client" "web" {
  name            = "web"
  user_pool_id    = aws_cognito_user_pool.main.id
  generate_secret = false # public authentication.

  # Hosted login settings
  supported_identity_providers         = ["COGNITO"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  callback_urls                        = ["https://${var.domain_name}/auth/callback"]
  logout_urls                          = ["https://${var.domain_name}/"]

  # Only needed for token refresh now; the hosted UI handles the login itself
  explicit_auth_flows = ["ALLOW_REFRESH_TOKEN_AUTH"]

  read_attributes  = ["email", "custom:tenant_id"]
  write_attributes = ["email"]

  prevent_user_existence_errors = "ENABLED"
}

resource "aws_cognito_user_pool_domain" "main" {
  domain          = "auth.${var.domain_name}"
  certificate_arn = aws_acm_certificate.cert.arn
  user_pool_id    = aws_cognito_user_pool.main.id

  managed_login_version = 2 # 1 = classic hosted UI, 2 = managed login
}

resource "aws_cognito_managed_login_branding" "main" {
  user_pool_id                = aws_cognito_user_pool.main.id
  client_id                   = aws_cognito_user_pool_client.web.id
  use_cognito_provided_values = true
}
output "login_page" {
  value = "https://auth.dev.momandpopcater.com/login?client_id=${aws_cognito_user_pool_client.web.id}&response_type=code&scope=openid+email+profile&redirect_uri=https://dev.momandpopcater.com/auth/callback"

}
