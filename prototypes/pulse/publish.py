"""Publish aggregate job and token counts to the profile README through the GitHub CLI."""
import base64
import json
import re
import subprocess
from counter import totals

repo = "hari3642/hari3642"


def updated(text, tokens, jobs):
    result = text
    for name, value in (("pulse-count", tokens), ("pulse-jobs", jobs)):
        pattern = re.compile(rf"<!-- {name} -->([0-9][0-9,]*)<!-- /{name} -->")
        matches = pattern.findall(text)
        if len(matches) != 1 or type(value) is not int or value < 0:
            raise ValueError(f"Missing, duplicated or invalid counter: {name}")
        if value < int(matches[0].replace(",", "")):
            raise ValueError(f"Refusing to decrease {name}. Check the reporting PC.")
        result = pattern.sub(f"<!-- {name} -->{value:,}<!-- /{name} -->", result)
    if result == text:
        raise ValueError("Both public totals are already up to date.")
    return result


def gh(*args, body=None):
    return json.loads(subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", *args],
        input=json.dumps(body).encode() if body else None))

def publish():
    if gh("user")["login"].lower() != repo.split("/")[0]:
        raise ValueError("Sign in with the profile owner account.")
    path = f"repos/{repo}/contents/README.md"
    file = gh(path + "?ref=main")
    counts = totals()
    text = updated(base64.b64decode(file["content"]).decode(), counts.tokens, counts.jobs)
    if input(f"Publish {counts.jobs:,} completed jobs and {counts.tokens:,} estimated cloud tokens saved to github.com/{repo}? Type YES: ") != "YES":
        return
    gh(path, "--method", "PUT", "--input", "-", body=dict(
        branch="main", sha=file["sha"], message="Refresh Pulse job and token totals",
        content=base64.b64encode(text.encode()).decode()))
    print("Profile updated.")

if __name__ == "__main__":
    try:
        publish()
    except FileNotFoundError:
        print("Install GitHub CLI and run gh auth login first.")
    except (ValueError, subprocess.CalledProcessError) as e:
        print(e)

