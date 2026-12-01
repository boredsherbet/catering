# Usage:
#   make help
#   make tfinit                  # init dev, prod, and bootstrap
#   make tfplan dev
#   make tfapply bootstrap
#   make tfplan prod PROJECTDIR=/path/to/project

PROJECTDIR ?= $(CURDIR)
VALID_ENVS := dev bootstrap prod

# Environment is the positional goal after tfplan/tfapply, e.g. `make tfplan dev`
ENV := $(firstword $(filter $(VALID_ENVS),$(MAKECMDGOALS)))
ENV_COUNT := $(words $(filter $(VALID_ENVS),$(MAKECMDGOALS)))

ifeq ($(ENV),bootstrap)
ENV_DIR := $(PROJECTDIR)/infra/bootstrap
VAR_ARG :=
else
ENV_DIR := $(PROJECTDIR)/infra/env/$(ENV)
VAR_ARG := -var-file=$(ENV).tfvars
endif

PLAN_FILE := planout

.DEFAULT_GOAL := help
.PHONY: help tfinit tfplan tfapply check-env $(VALID_ENVS)

# Swallow the env name so make doesn't treat it as a missing target
$(VALID_ENVS):
	@:

help:
	@echo "Usage:"
	@echo "  make tfinit               Init dev, prod, and bootstrap"
	@echo "  make tfplan <env>         Plan for dev, prod, or bootstrap"
	@echo "  make tfapply <env>        Apply for dev, prod, or bootstrap"
	@echo "  make help                 Show this message"
	@echo ""
	@echo "Options:"
	@echo "  PROJECTDIR=/path          Project root (default: current directory)"

check-env:
	@test "$(ENV_COUNT)" = "1" || { echo "Error: specify exactly one env: dev, bootstrap, or prod" >&2; exit 1; }
	@test -d "$(ENV_DIR)" || { echo "Error: directory not found: $(ENV_DIR)" >&2; exit 1; }
	@test -z "$(VAR_ARG)" || test -f "$(ENV_DIR)/$(ENV).tfvars" || { echo "Error: var file not found: $(ENV_DIR)/$(ENV).tfvars" >&2; exit 1; }

tfinit:
	@for dir in "$(PROJECTDIR)/infra/env/dev" "$(PROJECTDIR)/infra/env/prod" "$(PROJECTDIR)/infra/bootstrap"; do \
		echo "==> terraform init in $$dir"; \
		(cd "$$dir" && terraform init) || exit 1; \
	done
	@for dir in $(wildcard $(PROJECTDIR)/infra/modules/*/); do \
		echo "==> terraform init -backend=false in $$dir"; \
		(cd "$$dir" && terraform init -backend=false) || exit 1; \
	done

tfplan: check-env
	cd "$(ENV_DIR)" && terraform plan $(VAR_ARG) -out="$(PLAN_FILE)"

tfapply: check-env
	cd "$(ENV_DIR)" && terraform apply $(VAR_ARG)
