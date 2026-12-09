#!/usr/bin/env bash
set -euo pipefail

# ---------- Run identity ----------
RUN_ID=$(date +%s)
EMAIL="smoke+${RUN_ID}@example.com"
SLUG="smoke${RUN_ID}"
PASSWORD='Smoke-Test-1!' # must meet the user pool password policy

# ---------- Config ----------
AWS_REGION="us-east-2"
export AWS_REGION

cd ~/Projects/catering/infra/env/dev/

echo "$(terraform output -raw domain_name)"
DOMAIN="$(terraform output -raw domain_name)"
MARKETING_URL="https://www.${DOMAIN}"  # primary marketing url
OWNER_URL="https://app.${DOMAIN}"      # primary dashboard url
TENANT_URL="https://${SLUG}.${DOMAIN}" # tenant url for current test instance.

API_URL="$(terraform output -raw api_endpoint)"
POOL_ID="$(terraform output -raw user_pool_id)"
CLIENT_ID="$(terraform output -raw client_id)"

TENANTS_TABLE="$(terraform output -raw tenants_table_name)"
MENU_TABLE="$(terraform output -raw menu_table_name)"
ORERS_TABLE="$(terraform output -raw orders_table_name)"
CARTS_TABLE="$(terraform output -raw carts_table_name)"

echo "RUN_ID=$RUN_ID  EMAIL=$EMAIL  SLUG=$SLUG"

echo "creating new user"
aws cognito-idp sign-up \
  --client-id "$CLIENT_ID" \
  --username "$EMAIL" \
  --password "$PASSWORD" \
  --user-attributes \
  Name=email,Value="$EMAIL"

echo "signed up user $EMAIL"

# ---------- 2. Confirm (fires the post-confirmation Lambda) ----------
aws cognito-idp admin-confirm-sign-up \
  --user-pool-id "$POOL_ID" \
  --username "$EMAIL"

echo "signed up user $EMAIL"
