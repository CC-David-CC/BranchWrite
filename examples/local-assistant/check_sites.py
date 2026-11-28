"""Record HTTP observations for sites explicitly listed in a local config."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

def inspect(sites):
    records = {}
    for name, url in sites.items():
        observation = {'requested_url': url, 'observed_at': datetime.now(timezone.utc).isoformat()}
        try:
            with urlopen(url, timeout=8) as response:
                observation.update(status=response.status, final_url=response.url)
        except HTTPError as error:
            with error:
                observation.update(status=error.code, final_url=error.url)
        except (URLError, TimeoutError) as error:
            observation.update(status=None, error=str(error))
        records[name] = observation
    return records

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(json.loads(args.config.read_text())), indent=2))
