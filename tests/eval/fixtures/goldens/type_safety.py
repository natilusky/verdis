"""Golden: Missing type hints and type safety issues."""


def process_data(data):
    result = []
    for item in data:
        result.append(item * 2)
    return result


def merge_configs(base, override):
    merged = dict(base)
    for k, v in override.items():
        merged[k] = v
    return merged


class DataProcessor:
    def __init__(self, config):
        self.config = config
        self.results = []

    def run(self, inputs):
        for inp in inputs:
            self.results.append(self._transform(inp))
        return self.results

    def _transform(self, item):
        return item.upper() if isinstance(item, str) else str(item)
