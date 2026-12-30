import json
import urllib.error
import urllib.request
from urllib.parse import urlparse


class GitHubError(Exception):
    def __init__(self, message, status=0):
        super().__init__(message)
        self.status = status


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, url):
        new = super().redirect_request(request, fp, code, message, headers, url)
        if new and urlparse(url).netloc != urlparse(request.full_url).netloc:
            new.remove_header("Authorization")
        return new


class GitHub:
    def __init__(self, token):
        self.token = token
        self.opener = urllib.request.build_opener(Redirect)

    def call(self, method, path, data=None, missing=False, raw=False):
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                   "User-Agent": "shipmyapp"}
        body = json.dumps(data).encode() if data is not None else None
        request = urllib.request.Request("https://api.github.com" + path, body, headers, method=method)
        try:
            with self.opener.open(request, timeout=60) as reply:
                text = reply.read()
        except urllib.error.HTTPError as error:
            if missing and error.code == 404:
                return None
            try:
                message = json.load(error).get("message", "")
            except ValueError:
                message = error.reason
            if error.code == 401:
                message = "your github token is wrong or expired, run: shipmyapp login"
            elif error.code in (403, 404):
                message = f"github said no ({message}). check the token has repo and workflow ticked"
            raise GitHubError(message, error.code) from None
        except urllib.error.URLError as error:
            raise GitHubError(f"can't reach github: {error.reason}") from None
        if raw:
            return text.decode("utf-8", "replace")
        return json.loads(text) if text else {}
