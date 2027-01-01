"""Publish one integer to the profile README through the GitHub CLI."""
import base64
import json
import re
import subprocess
from counter import total

repo = "hari3642/hari3642"
marker = re.compile(r"<!-- pulse-count -->[0-9,]+<!-- /pulse-count -->")

def updated(text, number):
    matches = marker.findall(text)
    if len(matches) != 1 or type(number) is not int or number < 0:
        raise ValueError("Expected one counter and a nonnegative integer.")
    old = int(matches[0].split(">")[1].split("<")[0].replace(",", ""))
    if number <= old:
        raise ValueError("No higher local total to publish. Profile unchanged.")
    return marker.sub(f"<!-- pulse-count -->{number:,}<!-- /pulse-count -->", text)

def gh(*args, body=None):
    return json.loads(subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", *args],
        input=json.dumps(body).encode() if body else None))

def publish():
    if gh("user")["login"].lower() != repo.split("/")[0]:
        raise ValueError("Sign in with the profile owner account.")
    path = f"repos/{repo}/contents/README.md"
    file = gh(path + "?ref=main")
    number = total()
    text = updated(base64.b64decode(file["content"]).decode(), number)
    if input(f"Publish {number:,} estimated tokens saved to github.com/{repo}? Type YES: ") != "YES":
        return
    gh(path, "--method", "PUT", "--input", "-", body=dict(
        branch="main", sha=file["sha"], message="Refresh Pulse token estimate",
        content=base64.b64encode(text.encode()).decode()))
    print("Profile updated.")

if __name__ == "__main__":
    try:
        publish()
    except FileNotFoundError:
        print("Install GitHub CLI and run gh auth login first.")
    except (ValueError, subprocess.CalledProcessError) as e:
        print(e)

