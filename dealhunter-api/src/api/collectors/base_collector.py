class BaseCollector:
    def collect(self, platform):
        raise NotImplementedError("Implement collect() for the configured voucher provider")
