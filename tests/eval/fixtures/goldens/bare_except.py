"""Golden: Bare excepts and poor error handling."""


def parse_config(path: str) -> dict:
    try:
        with open(path) as f:
            import json

            return json.load(f)
    except:  # noqa: E722 — bare except swallows everything
        return {}


def divide(a: float, b: float) -> float:
    try:
        return a / b
    except:  # noqa: E722
        return 0.0


def fetch_data(url: str) -> str:
    try:
        import urllib.request

        return urllib.request.urlopen(url).read().decode()
    except:  # noqa: E722
        pass
    return ""


def write_log(message: str) -> None:
    try:
        with open("/var/log/app.log", "a") as f:
            f.write(message + "\n")
    except Exception:
        # Silently swallowing write failure
        pass
