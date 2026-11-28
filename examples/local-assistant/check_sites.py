"""Record HTTP observations for sites explicitly listed in a local config."""
import argparse
from datetime import datetime, timezone
from http.client import HTTPException
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


def valid_url(url):
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        return False
    return (parsed.scheme in ('http', 'https') and bool(parsed.hostname)
            and parsed.username is None and parsed.password is None and port != 0)


class WebsiteRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not valid_url(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def inspect(sites):
    records = {}
    opener = build_opener(WebsiteRedirects())
    for name, entry in sites.items():
        expected = None
        url = entry
        if isinstance(entry, dict) and set(entry) == {'url', 'expected_status'}:
            url, expected = entry['url'], entry['expected_status']
            if type(expected) is not int or not 100 <= expected <= 599:
                raise ValueError(f'{name}: expected_status must be an HTTP status code')
        if not valid_url(url):
            raise ValueError(f'{name}: URL must use HTTP or HTTPS without embedded credentials')
        observation = {'requested_url': url, 'expected_status': expected,
                       'observed_at': datetime.now(timezone.utc).isoformat()}
        try:
            with opener.open(url, timeout=8) as response:
                observation.update(status=response.status, final_url=response.url)
        except HTTPError as error:
            with error:
                observation.update(status=error.code, final_url=error.url)
        except (OSError, HTTPException) as error:
            observation.update(status=None, error=str(error))
        status = observation['status']
        if status is None:
            result = 'unreachable'
        elif (status == expected if expected is not None else 200 <= status < 300):
            result = 'expected_response'
        else:
            result = 'unexpected_response'
        observation['result'] = result
        records[name] = observation
    return records


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(json.loads(args.config.read_text())), indent=2))
