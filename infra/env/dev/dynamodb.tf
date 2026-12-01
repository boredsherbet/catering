resource "aws_dynamodb_table" "tenants" {

  # WARN: One item per restaurant. PK tenantId (ULID), no SK.
  # Attributes: slug, name, timezone (IANA), stripeAccountId (private),
  #   leadTimeHours, cancellationCutoffHours. No orderCounter (orders use the ULID).
  # No tenant-role access: not covered by the tenant-scoped role.
  # Used by:
  # - public-tenant Lambda: Query bySlug, resolves slug -> tenantId + public config
  # - signup/onboarding Lambda: PutItem (writes stripeAccountId)
  # - cart Lambda: GetItem for timezone when computing remindDate
  # - expiry sweep Lambda: Scan (table is small) to list tenants
  # - stripe webhook: GetItem to compare event account to stripeAccountId


  name                        = "${var.project}-${var.env}-tenants"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "tenantId"
  deletion_protection_enabled = var.deletion_protection

  point_in_time_recovery {
    enabled = true
  }

  attribute {
    name = "tenantId"
    type = "S"
  }
  attribute {
    name = "slug"
    type = "S"
  }
}

resource "aws_dynamodb_global_secondary_index" "bySlug" {

  # WARN: bySlug (GSI on tenants)
  # PK slug. INCLUDE projection keeps stripeAccountId out of the public path.
  # Used by: public-tenant Lambda only (role limited to this index ARN).


  table_name = aws_dynamodb_table.tenants.name
  index_name = "bySlug"

  projection {
    projection_type    = "INCLUDE"
    non_key_attributes = ["name", "timezone", "leadTimeHours", "cancellationCutoffHours"]
  }

  key_schema {
    attribute_name = "slug"
    attribute_type = "S"
    key_type       = "HASH"
  }
}


resource "aws_dynamodb_table" "menu" {

  # WARN: PK tenantId, SK typeAndKey: CAT#<id> | ITEM#<id> | MOD#<id>.
  # CAT:  name, sortOrder
  # ITEM: categoryId, name, description, priceCents, imageKey, available,
  #       archived, diet (SS), allergens (SS), modSetIds (L)
  # MOD:  name, minSelect, maxSelect, options [{id, name, priceCents}]
  # Omit empty sets (DDB rejects empty SS). Soft-delete via archived.
  # Used by:
  # - public-menu Lambda: Query by tenantId, read-only; filters archived
  # - menu-admin Lambda (Cognito-verified tenant role): Put/Update/Delete
  # - submit Lambda: reads items/mods to re-price the cart server-side


  name                        = "${var.project}-${var.env}-menu"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "tenantId"
  range_key                   = "typeAndKey"
  deletion_protection_enabled = var.deletion_protection

  point_in_time_recovery {
    enabled = true
  }

  attribute {
    name = "tenantId"
    type = "S"
  }
  attribute {
    name = "typeAndKey"
    type = "S"
  }
}

resource "aws_dynamodb_table" "carts" {

  # WARN: PK tenantId, SK cartId (128-bit random; unguessable, acts as the capability).
  # Attributes: email (optional), lines [{itemId, qty, modIds, note}],
  #   fulfillmentTime, remindDate (tenant TZ, only set once email exists),
  #   reminderStage, lastRemindedAt, version, updatedAt, expiresAt (epoch s,
  #   updatedAt + 14d, TTL).
  # Writes are conditional on version (first write wins, loser retries).
  # Clone-on-open: copy with new cartId, email blank.
  # Used by:
  # - cart Lambda (customer role: cart table only): Get/Put
  # - submit Lambda: TransactWriteItems (put order, delete cart)
  # - reminder sweep Lambda: reads carts due for reminders
  # - "edit" email link Lambda: clones a refused order's lines into a new cart


  name                        = "${var.project}-${var.env}-carts"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "tenantId"
  range_key                   = "cartId"
  deletion_protection_enabled = var.deletion_protection

  point_in_time_recovery {
    enabled = true
  }

  attribute {
    name = "tenantId"
    type = "S"
  }
  attribute {
    name = "cartId"
    type = "S"
  }
  attribute {
    name = "email"
    type = "S"
  }
  ttl {
    attribute_name = "expiresAt"
    enabled        = true
  }

}

resource "aws_dynamodb_global_secondary_index" "myCartsTenant" {

  # WARN: myCartsTenant (GSI on carts)
  # PK email, SK tenantId. Sparse: only carts with an email appear.
  # Projects cartId, reminderStage.
  # Used by: "my carts" lookup / reminder dedupe by email (decide which).


  table_name = aws_dynamodb_table.carts.name
  index_name = "myCartsTenant"

  projection {
    projection_type    = "INCLUDE"
    non_key_attributes = ["cartId", "reminderStage"]
  }

  key_schema {
    attribute_name = "email"
    attribute_type = "S"
    key_type       = "HASH"
  }

  key_schema {
    attribute_name = "tenantId"
    attribute_type = "S"
    key_type       = "RANGE"
  }
}
resource "aws_dynamodb_global_secondary_index" "byReminderStage" {
  # WARN:  byReminderStage (GSI on carts)
  # PK reminderStage (N): 1 = day-after reminder pending, 2 = week-after pending.
  # SK updatedAt (UTC ISO). Used to find carts whose last edit is old enough.
  # Sparse: an item appears only while it has reminderStage. Remove the attribute
  #   when there's no email, when stage 2 has been sent, or when the cart is
  #   deleted on submit.
  # Stage 0 is not stored, so new carts are not in this index until they have
  #   an email and reminderStage is set (see the write path below).
  # Sweep queries:
  #   stage 0 -> 1: reminderStage = 0 AND updatedAt <= now - 1 day
  #   stage 1 -> 2: reminderStage = 1 AND updatedAt <= now - 7 days
  # Stage 0 items must be indexed too, so reminderStage = 0 is stored while a
  #   cart has an email and no reminder has been sent. Clear it only at stage 2
  #   or when the email is removed.
  # Sweep writes: update reminderStage and lastRemindedAt, not updatedAt,
  #   conditional on version.
  # Projects email and lastRemindedAt. Lines are not projected, so the email
  #   either includes cart contents from a GetItem or omits them.
  # Used by: reminder sweep Lambda only.


  table_name = aws_dynamodb_table.carts.name
  index_name = "byReminderStage"
  key_schema {
    attribute_name = "reminderStage"
    attribute_type = "S"
    key_type       = "RANGE"
  }
  key_schema {
    attribute_name = "updatedAt"
    attribute_type = "S"
    key_type       = "RANGE"
  }
  projection {
    projection_type    = "INCLUDE"
    non_key_attributes = ["email", "lastRemindedAt"]
  }
}

resource "aws_dynamodb_table" "orders" {

  # WARN: PK tenantId, SK orderId (ORDER#<ulid>).
  # Attributes: status, fulfillmentTime, customer {name,email,phone},
  #   lines [{name, unitPriceCents, qty, mods, note}], subtotalCents,
  #   feesCents, totalCents, invoice (Stripe JSON string, shape TBD),
  #   history [{status, at, by}], refusalReason, version, createdAt, updatedAt.
  # Status: PENDING -> PENDING_PAYMENT -> CONFIRMED -> READY -> FULFILLED;
  #   PENDING -> REFUSED; PENDING_PAYMENT -> REJECTED; CANCELLED (pre-cutoff).
  # Stream NEW_AND_OLD_IMAGES so the stream Lambda can detect status changes.
  # Used by:
  # - submit Lambda: TransactWriteItems (attribute_not_exists on the order)
  # - dashboard Lambda (Cognito tenant role): list/accept/refuse/ready/fulfill,
  #   conditional on status + version
  # - email-link Lambda: GetItem after HMAC check (cancel, edit)
  # - stripe webhook: conditional UpdateItem to CONFIRMED
  # - expiry sweep: queries byFulfillment, moves stale PENDING_PAYMENT -> REJECTED
  # - orders stream Lambda: status-change filter -> SQS


  name                        = "${var.project}-${var.env}-orders"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "tenantId"
  range_key                   = "orderId"
  deletion_protection_enabled = var.deletion_protection

  point_in_time_recovery {
    enabled = true
  }

  attribute {
    name = "tenantId"
    type = "S"
  }
  attribute {
    name = "orderId"
    type = "S"
  }
  attribute {
    name = "fulfillmentTime"
    type = "S"
  }
  attribute {
    name = "statusFulfillment"
    type = "S"
  }
  attribute {
    name = "statusFulfillment"
    type = "S"
  }
  attribute {
    name = "statusFulfillment"
    type = "S"
  }
  local_secondary_index {
    # byFulfillment (LSI on orders)
    # PK tenantId (shared with table), SK fulfillmentTime, ALL projection.
    # Used by: dashboard (upcoming orders by date range), expiry sweep.
    # An LSI can only query within one tenant. That's fine here, since both
    #   callers are per-tenant.
    name            = "byFulfillment"
    range_key       = "fulfillmentTime"
    projection_type = "ALL"
  }
  local_secondary_index {
    # byStatusFulfillment (LSI on orders)
    # SK statusFulfillment = "<STATUS>#<fulfillmentTime>",
    #   e.g. "PENDING_PAYMENT#2026-12-20T18:00:00Z".
    # Your write path must update it on every status change.
    # Used by: dashboard pending list, expiry sweep.
    name            = "byStatusFulfillment"
    range_key       = "statusFulfillment"
    projection_type = "ALL"
  }
  stream_enabled   = true
  stream_view_type = "NEW_AND_OLD_IMAGES"
}

