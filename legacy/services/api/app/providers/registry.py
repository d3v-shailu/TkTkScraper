class ProviderNotConfigured(RuntimeError):
    pass

class NotConfiguredProvider:
    def __init__(self, name: str):
        self.name = name

    def discover(self, **kwargs):
        raise ProviderNotConfigured(f"{self.name} provider is not configured. Add approved provider credentials.")

    def publish(self, **kwargs):
        raise ProviderNotConfigured(f"{self.name} provider is not configured. Complete OAuth and platform review first.")

def get_provider(kind: str):
    # Replace with dependency-injected provider implementations per tenant.
    return NotConfiguredProvider(kind)
