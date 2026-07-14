.PHONY: dev-config dev-build dev-up dev-down dev-logs test verify staging-deploy production-deploy

dev-config:
	./scripts/wealth-quant development config

dev-build:
	./scripts/wealth-quant development build

dev-up:
	./scripts/wealth-quant development up

dev-down:
	./scripts/wealth-quant development down

dev-logs:
	./scripts/wealth-quant development logs

test:
	./scripts/wealth-quant test run all

verify:
	./scripts/wealth-quant test verify

staging-deploy:
	./scripts/wealth-quant staging deploy

production-deploy:
	./scripts/wealth-quant production deploy
