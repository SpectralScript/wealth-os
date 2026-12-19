.PHONY: dev-config dev-build dev-up dev-down dev-logs test verify staging-deploy production-deploy

.PHONY: strategy-check strategy-catalog strategy-verify
STRATEGY_PYTHON ?= infra/quant-development/.venv/bin/python

strategy-verify:
	env -u PYTHONPATH $(STRATEGY_PYTHON) -B scripts/verify_wealth_quant_development.py --python "$(STRATEGY_PYTHON)"
	$(MAKE) strategy-check
	$(MAKE) dividend-audit

strategy-check:
	PYTHONPATH=apps/api $(STRATEGY_PYTHON) -B scripts/strategy_catalog.py --check-names
	cd ../wealth-quant && PYTHONPATH=src .venv/bin/python -B -m pytest -p no:cacheprovider -q tests/unit/test_strategy_series.py tests/unit/test_series_boundary.py tests/unit/test_series_weekly.py tests/unit/test_dividend_history.py tests/unit/test_series_ddr_models.py tests/unit/test_series_snapshots.py tests/unit/test_strategy_assembly.py tests/unit/test_strategy_components.py
	PYTHONPATH=apps/api $(STRATEGY_PYTHON) -B -m pytest -q apps/api/tests/test_python_package_architecture.py apps/api/tests/test_strategy_series_catalog.py apps/api/tests/test_strategy_series_boundaries.py apps/api/tests/test_strategy_runtime.py apps/api/tests/test_strategy_visibility.py

strategy-catalog:
	PYTHONPATH=apps/api $(STRATEGY_PYTHON) -B scripts/strategy_catalog.py

dev-config:
	./scripts/wealth-os development config

dev-build:
	./scripts/wealth-os development build

dev-up:
	./scripts/wealth-os development up

dev-down:
	./scripts/wealth-os development down

dev-logs:
	./scripts/wealth-os development logs

test:
	./scripts/wealth-os test run all

verify:
	./scripts/wealth-os test verify

staging-deploy:
	./scripts/wealth-os staging deploy

production-deploy:
	./scripts/wealth-os production deploy

.PHONY: dividend-audit
dividend-audit:
	PYTHONPATH=apps/api:scripts $(STRATEGY_PYTHON) -B scripts/strategy_fee_parity.py
	cmp strategies/dividend/baseline.csv output/strategy-fee-parity/核验汇总.csv
