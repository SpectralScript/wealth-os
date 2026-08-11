.PHONY: dev-config dev-build dev-up dev-down dev-logs test verify staging-deploy production-deploy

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
