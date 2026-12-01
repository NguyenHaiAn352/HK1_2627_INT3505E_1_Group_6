from api.collectors.base_collector import BaseCollector


class SampleCollector(BaseCollector):
    """Safe empty adapter used until the real AccessTrade API is configured."""

    def collect(self, platform):
        return []
