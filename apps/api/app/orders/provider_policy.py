SUPPORTED_LIVE_BROKER_TYPES = frozenset({"qmt", "ptrade"})


def is_supported_live_broker(*, broker_type: str, environment: str) -> bool:
    return environment != "production" or broker_type in SUPPORTED_LIVE_BROKER_TYPES
