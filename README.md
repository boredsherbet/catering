# Multi-Tenant Catering Platform

A serverless platform that gives each restaurant its own ordering page on a subdomain, backed by a shared multi-tenant API.

## Status

| Area | State | Notes |
| --- | --- | --- |
| Dev infrastructure | Implemented | API Gateway, Cognito, DynamoDB, Lambda, CloudFront/S3 via Terraform |
| Owner signup and auth | Implemented | Cognito post-confirmation creates the tenant; JWT authorizer gates owner routes |
| Owner API | Implemented | Settings and menu management |
| Slug claims | Implemented | Transactional slug uniqueness and reassignment |
| Customer storefront | Implemented | Anonymous slug resolution and public menu |
| Orders and payments | Not started | Order routes return `501`; the orders table is a draft |
| Frontend sites | Placeholder | `frontend/*/index.html` files are placeholders |
| Unit tests | In progress | Shared helpers, owner settings read, slug resolution; more coverage to add |
| Integration tests | Not started | |
| CI | Implemented | Unit tests, Ruff, TFLint, dev Terraform plan |
| Dev deployment | Partial | Manual GitHub Actions workflow; untested |
| Prod environment | Not started | `infra/env/prod` is empty |
| API reference | Planned | Auto-generated backend docs placeholder below |

## Contents

- [Architecture](#architecture)
- [API Reference](#api-reference)
- [Multi-tenancy and Security](#multi-tenancy-and-security)
- [Repository Layout](#repository-layout)
- [Local Setup](#local-setup)
- [Testing and CI](#testing-and-ci)
- [Deployment](#deployment)
- [Further Reading](#further-reading)
- [License](#license)

## Architecture

The platform consists of three static sites behind CloudFront and a shared serverless API.

- **Marketing site:** `www.<domain>` and the apex domain.
- **Tenant ordering pages:** `*.<domain>`, one subdomain per restaurant.
- **Owner portal:** `app.<domain>`, `portal.<domain>`, and `live.<domain>`.
- **Cognito hosted UI:** `auth.<domain>`.

Each site is an S3 bucket behind its own CloudFront distribution. Requests under `/api/*` on those distributions are routed to an API Gateway HTTP API. A CloudFront viewer-request function copies the first hostname label into an `x-tenant-slug` header for tenant resolution.

API Gateway uses payload format 2.0 and dispatches to Python 3.12 Lambdas:

- `GET /api/health` — health Lambda.
- `ANY /api/owner/{proxy+}` — owner Lambda, protected by a native HTTP API JWT authorizer.
- `ANY /api/customer/{proxy+}` — customer Lambda, anonymous storefront access.

Data is stored in DynamoDB:

- **`tenants`** — one item per restaurant, including owner-editable settings. A `bySlug` GSI resolves storefront slugs using only public attributes.
- **`menu`** — categories, items, and modifier groups per tenant.
- **`orders`** — draft per-tenant order table for the upcoming ordering flow.
- **Slug claims** — slug ownership records used to make slug changes atomic.

Cognito holds owner accounts. Its post-confirmation Lambda creates the tenant record and sets the owner's `custom:tenant_id` attribute.

### Stack

- **Sites:** S3 + CloudFront, with a CloudFront viewer-request function.
- **API:** API Gateway HTTP API (payload 2.0).
- **Compute:** Python 3.12 Lambdas.
- **Data:** DynamoDB.
- **Auth:** Cognito owner user pool, hosted UI, and API Gateway JWT authorizer.
- **Infrastructure:** Terraform, AWS provider v6.
- **CI/CD:** GitHub Actions, using OIDC to assume an AWS role.

> **TODO — diagram (end-to-end request path):** Show the three site hostnames moving through Route53/DNS and CloudFront to S3, and `/api/*` requests moving through API Gateway to the health, owner, and customer Lambdas, then to DynamoDB and Cognito. Include the viewer-request function that adds `x-tenant-slug`, the Cognito JWT boundary on the owner route, and the STS assume-role boundary used by the owner Lambda. Focus on the request path and trust boundaries, not every Terraform resource.

## API Reference

> **TODO — auto-generated docs:** Generate and publish the backend API reference here (for example, under `docs/api/`).

## Multi-tenancy and Security

### Tenant resolution

Storefront requests are anonymous. CloudFront derives `x-tenant-slug` from the hostname, and the customer Lambda resolves that slug to a tenant through the `bySlug` GSI. That index projects only public storefront settings, so private fields such as `stripeAccountId` are not exposed on the public path. The `bySlug` lookup is intentionally cross-tenant; tenant isolation applies to owner reads and writes.

Slug changes go through a dedicated `slug_claim` table whose items map each claimed slug to a `tenantId`. The owner Lambda performs the change in one DynamoDB `TransactWriteItems` call: it deletes the tenant's old claim only if that claim belongs to the tenant, puts the new claim only if `attribute_not_exists(slug)`, and updates the tenant row's `slug` only if the tenant still exists. This prevents two tenants from claiming the same slug during concurrent updates.

The owner Lambda assumes a separate tenant-scoped `slug_claim` IAM role through STS, passing the tenant ID as a session tag (`tenant_id`). That role can put and delete slug claims, and update the tenant row's `slug`, only inside a `TransactWriteItems` transaction; the tenant-row update is also restricted to the caller's `dynamodb:LeadingKeys` partition.

Reserved platform subdomains (`www`, `app`, `portal`, `live`, `auth`, `dev`) cannot be claimed as tenant slugs. Slugs are normalized to lowercase and validated against a restricted DNS-label format.

### Owner authentication

Owner routes are protected by API Gateway's native JWT authorizer, configured with the Cognito issuer and web client audience. Callers send a Cognito ID token as `Authorization: Bearer <token>`.

The owner handler reads the tenant identity from the verified authorizer context at `requestContext.authorizer.jwt.claims["custom:tenant_id"]`. It never reads the tenant identity from the request body, query string, or a client-controlled header.

### Tenant-scoped data access

The owner Lambda assumes tenant-scoped IAM roles through STS (the owner role for tenant data and the `slug_claim` role for slug changes), passing the tenant ID as a session tag (`tenant_id`). IAM policies use `dynamodb:LeadingKeys` with `aws:PrincipalTag/tenant_id`, so the role can only reach the caller's tenant partition. Tenant settings updates are additionally restricted to the allowlisted settings attributes.

Customer-facing reads use the unscoped customer Lambda role and do not require authentication. Owner writes never rely on a client-supplied tenant ID, and cross-tenant queries are not part of the owner path.

> **TODO — diagram (tenant resolution):** Show hostname to CloudFront `x-tenant-slug` to customer Lambda to slug lookup to public tenant settings and menu.

> **TODO — diagram (owner authentication and tenant isolation):** Show the Cognito token, API Gateway JWT authorizer, `custom:tenant_id` claim, STS session tag, and DynamoDB `LeadingKeys` policy boundary.

> **TODO — diagram (slug change transaction):** Show the owner Lambda assuming the `slug_claim` role and the single DynamoDB transaction that deletes the old slug claim, conditionally writes the new one, and updates the tenant row's slug.

See [docs/security.md](docs/security.md) for the detailed security model.

## Repository Layout

```text
backend/
  api_handler/      health check Lambda
  owner/            owner route handler: menu, settings, slug claims, order placeholders
  customer/         customer route handler: storefront, order placeholders
  signup/           Cognito post-confirmation trigger
  shared/           errors, responses, menu conversion, slug resolution, STS role helper
frontend/
  marketing/        placeholder marketing site
  tenant/           placeholder tenant ordering site
  portal/           placeholder owner portal
infra/
  bootstrap/        Terraform state bucket and GitHub Actions OIDC role
  modules/
    lambda/         Lambda packaging, IAM, and invocation permissions
    static_site/    S3, CloudFront, and the viewer-request slug header function
  env/
    dev/            dev environment: API Gateway, Cognito, DynamoDB, DNS, sites
    prod/           empty placeholder
tests/
  unit/             hermetic unit tests
docs/               detailed documentation
.github/workflows/  CI and manual dev deployment workflows
Makefile            Terraform helper targets
pyproject.toml      Ruff and pytest configuration
AGENTS.md           engineering guidelines
```

## Local Setup

### Prerequisites

- Python 3.12
- Terraform 1.15 or newer
- AWS CLI with credentials configured for the target AWS account (`aws configure`, SSO, or a named profile)
- `make`

### Infrastructure

1. Configure AWS CLI credentials.
2. If you do not already have a Terraform state bucket, apply the bootstrap stack with `make tfapply bootstrap`. The bootstrap bucket is named `catering-tfstate-<account-id>`.
3. Edit `infra/env/dev/main.tf` and set the S3 backend `bucket` to your state bucket. This value must be static: Terraform backend blocks cannot reference Terraform variables.
4. Adjust `infra/env/dev/dev.tfvars` as needed.
5. Initialize and apply the dev environment:

   ```bash
   make tfinit
   make tfplan dev
   make tfapply dev
   ```

### Backend

```bash
python -m venv backend/venv
source backend/venv/bin/activate
pip install -r backend/requirements.txt -r tests/requirements-dev.txt

python -m compileall -q backend
python -m pytest tests/unit
ruff check backend tests
```

## Testing and CI

| Check | State |
| --- | --- |
| Shared helpers: responses, errors, menu conversion | Covered |
| Tenant-scoped STS role helper | Covered |
| Slug resolution and cache behavior | Covered |
| Owner settings read | Covered |
| Owner settings update and slug validation | Not covered |
| Owner menu handlers | Not covered |
| Customer storefront and handler routing | Not covered |
| Signup trigger and slug-claims transaction | Not covered |
| Integration tests | Not started |

CI (`.github/workflows/ci.yml`) runs backend compilation, unit tests, Ruff, TFLint, and a Terraform validate/plan for dev. The manual `.github/workflows/deploy-dev.yml` workflow applies dev and syncs the three frontend buckets; it is not yet tested.

See [docs/testing.md](docs/testing.md) for details.

## Deployment

> **Important:** the domain registrar's NS records must match the NS records of the Route53 hosted zone for the environment. DNS delegation is what makes ACM validation, CloudFront aliases, the Cognito auth domain, and API routing work end to end.

- **Bootstrap:** run manually from `infra/bootstrap`; creates the Terraform state bucket and the GitHub Actions OIDC role.
- **Dev:** Terraform in `infra/env/dev`, with the manual `deploy-dev.yml` workflow for apply and frontend sync.
- **Prod:** not configured yet (`infra/env/prod` is empty).

See [docs/deployment.md](docs/deployment.md) for the full deployment notes.

## Further Reading

- [AGENTS.md](AGENTS.md) — engineering and testing guidelines.
- [opencode.json](opencode.json) — local tooling configuration.
- [docs/security.md](docs/security.md) — tenancy and auth details.
- [docs/deployment.md](docs/deployment.md) — infrastructure and deployment notes.
- [docs/testing.md](docs/testing.md) — test coverage and CI notes.

## License

See [LICENSE](LICENSE).
