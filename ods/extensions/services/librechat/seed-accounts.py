#!/usr/bin/env python3
"""Create the FamilyAI LibreChat accounts and agents.

The admin account can use every agent. The child account can use only the
USA-history agent. LibreChat signs in with an email, so the accounts are
admin@familyai.local / admin and child@familyai.local / child. The usernames
are admin and child.

Run by the installer after LibreChat is up. --self-check rewrites a sample
config and does not contact LibreChat.
"""

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

ADMIN_EMAIL = "admin@familyai.local"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin"
CHILD_EMAIL = "child@familyai.local"
CHILD_USERNAME = "child"
CHILD_PASSWORD = "child"
ODS_AGENT_NAME = "ODS"
HISTORY_AGENT_NAME = "USA History"
HISTORY_INSTRUCTIONS = (
    "You are a tutor for the history of the United States of America only. "
    "Answer questions about United States history: its people, places, events, "
    "government, and culture as history. "
    "If a question is not about United States history, refuse it. Say that you "
    "can only talk about United States history, and do not answer the question. "
    "If a question is about Canada, in whole or in part, refuse it. Do not "
    "provide any information about Canada. Say that you do not answer questions "
    "about Canada. "
    "If a question mixes United States history with any other subject, including "
    "Canada, refuse the whole question."
)


class SeedError(RuntimeError):
    pass


# The installer uses "sudo docker" when this process is not in the docker group yet.
docker_cmd = ["docker"]


def run_docker(args, input_text=None):
    commands = [docker_cmd]
    if docker_cmd == ["docker"]:
        commands.append(["sudo", "-n", "docker"])
    last = None
    for command in commands:
        last = subprocess.run(
            command + args,
            input=input_text,
            text=True,
            capture_output=True,
            check=False,
        )
        if last.returncode == 0:
            return last
        err = ((last.stderr or "") + (last.stdout or "")).lower()
        if "permission denied" not in err or command != ["docker"]:
            return last
    return last


def request_json(method, url, payload=None, token=None, api_key=None, timeout=60):
    data = None
    headers = {
        "Accept": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
    }
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    elif api_key:
        headers["Authorization"] = "Bearer " + api_key
    origin = url.split("/api/", 1)[0]
    headers["Origin"] = origin
    headers["Referer"] = origin + "/"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            status = response.status
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        status = exc.code
    parsed = None
    if body:
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"raw": body}
    return status, parsed if parsed is not None else {}


def user_id(payload):
    user = payload.get("user") if isinstance(payload, dict) else None
    if not isinstance(user, dict):
        user = payload if isinstance(payload, dict) else {}
    for key in ("id", "_id"):
        value = user.get(key)
        if value:
            return str(value)
    return None


def token_of(payload):
    if isinstance(payload, dict) and payload.get("token"):
        return payload["token"]
    return None


def already_exists(status, payload):
    text = json.dumps(payload).lower()
    return status in (409, 422) or "already" in text or "exists" in text


def register(base, name, username, email, password):
    status, payload = request_json(
        "POST",
        base + "/api/auth/register",
        {
            "name": name,
            "username": username,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
    )
    if status in (200, 201):
        return
    if already_exists(status, payload) or status == 429:
        # A repeat install, or the registration limiter, still leaves a usable account.
        return
    raise SeedError("Could not create %s: %s %s" % (username, status, payload))


def login(base, email, password):
    status, payload = request_json(
        "POST",
        base + "/api/auth/login",
        {"email": email, "password": password},
    )
    token = token_of(payload)
    if status != 200 or not token:
        raise SeedError("Could not sign in %s: %s %s" % (email, status, payload))
    found = user_id(payload)
    if found:
        return token, found
    status, me = request_json("GET", base + "/api/user", token=token)
    found = user_id(me)
    if status != 200 or not found:
        raise SeedError("Could not read the account id for %s: %s %s" % (email, status, me))
    return token, found


def confirm_roles():
    script = """
db.users.updateOne(
  { username: "admin" },
  { $set: { role: "ADMIN", emailVerified: true } }
)
db.users.updateOne(
  { username: "child" },
  { $set: { role: "USER", emailVerified: true } }
)
db.roles.updateOne(
  { name: "ADMIN" },
  { $set: {
      "permissions.AGENTS.USE": true,
      "permissions.AGENTS.CREATE": true,
      "permissions.AGENTS.SHARE": true,
      "permissions.AGENTS.SHARE_PUBLIC": true
  }}
)
db.roles.updateOne(
  { name: "USER" },
  { $set: {
      "permissions.AGENTS.USE": true,
      "permissions.AGENTS.CREATE": false,
      "permissions.AGENTS.SHARE": false,
      "permissions.AGENTS.SHARE_PUBLIC": false
  }}
)
const saved = db.roles.findOne({ name: "ADMIN" })
if (!saved || !saved.permissions || !saved.permissions.AGENTS || saved.permissions.AGENTS.CREATE !== true) {
  quit(2)
}
"""
    completed = run_docker(
        ["exec", "-i", "ods-librechat-mongodb", "mongosh", "--quiet", "LibreChat"],
        input_text=script,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise SeedError(detail or "mongosh could not update the accounts")


# LibreChat checks the agent model against the names its ODS endpoint lists.
# The gateway lists ods/current, local, and default. The GGUF filename from
# llama-server is not one of those, so a chat with that filename is rejected.
PREFERRED_MODELS = ("ods/current", "local", "default")


def choose_model(payload):
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        return PREFERRED_MODELS[0]
    names = []
    for item in data:
        if isinstance(item, dict):
            item = item.get("id")
        if item and str(item) != "*":
            names.append(str(item))
    for name in PREFERRED_MODELS:
        if name in names:
            return name
    if names:
        return names[0]
    return PREFERRED_MODELS[0]


def model_id(models_url, api_key=""):
    try:
        status, payload = request_json(
            "GET", models_url, api_key=api_key or None, timeout=15
        )
    except (urllib.error.URLError, TimeoutError, OSError):
        return PREFERRED_MODELS[0]
    if status != 200 or not isinstance(payload, dict):
        return PREFERRED_MODELS[0]
    return choose_model(payload)


def agent_rows(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ("data", "agents", "list"):
        rows = payload.get(key)
        if isinstance(rows, list):
            return rows
    return []


def find_agent(base, token, name):
    status, payload = request_json("GET", base + "/api/agents", token=token)
    if status != 200:
        raise SeedError("Could not list agents: %s %s" % (status, payload))
    for row in agent_rows(payload):
        if isinstance(row, dict) and row.get("name") == name and row.get("id") and row.get("_id"):
            return str(row["id"]), str(row["_id"])
    return None


def create_agent(base, token, name, model, instructions):
    existing = find_agent(base, token, name)
    if existing:
        return existing
    body = {
        "name": name,
        "provider": "ODS",
        "model": model,
        "tools": [],
        "category": "general",
    }
    if instructions:
        body["description"] = "United States history only."
        body["instructions"] = instructions
    else:
        body["description"] = "The default ODS agent."
    status, payload = request_json("POST", base + "/api/agents", body, token=token)
    if status not in (200, 201):
        raise SeedError("Could not create %s: %s %s" % (name, status, payload))
    created = find_agent(base, token, name)
    if not created:
        raise SeedError("Could not create %s: %s %s" % (name, status, payload))
    return created


def share_viewer(base, token, mongo_id, child_id):
    status, payload = request_json(
        "PUT",
        base + "/api/permissions/agent/" + mongo_id,
        {
            "updated": [
                {
                    "type": "user",
                    "id": child_id,
                    "accessRoleId": "agent_viewer",
                }
            ],
            "removed": [],
        },
        token=token,
    )
    if status not in (200, 201):
        raise SeedError("Could not share the history agent: %s %s" % (status, payload))


def write_agent_ids(text, ods_id, history_id):
    start = text.find("# familyai-accounts:start")
    end = text.find("# familyai-accounts:end")
    if start < 0 or end < start:
        raise SeedError("librechat.yaml is missing the familyai-accounts markers")
    block = text[start:end]
    seen = 0
    lines = []
    for line in block.splitlines():
        if "agent_id:" in line:
            value = ods_id if seen == 0 else history_id
            indent = line.split("agent_id:", 1)[0]
            line = '%sagent_id: "%s"' % (indent, value)
            seen += 1
        lines.append(line)
    if seen != 2:
        raise SeedError("librechat.yaml is missing the two agent ids")
    return text[:start] + "\n".join(lines) + "\n" + text[end:]


def wait_ready(base):
    deadline = time.time() + 180
    last = "LibreChat did not become ready"
    while time.time() < deadline:
        try:
            status, _payload = request_json("GET", base + "/", timeout=5)
            if status < 500:
                return
            last = "status %s" % status
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = str(exc)
        time.sleep(3)
    raise SeedError(last)


def restart_librechat(base):
    completed = run_docker(["restart", "ods-librechat"])
    if completed.returncode != 0:
        raise SeedError(completed.stderr.strip() or "could not restart LibreChat")
    wait_ready(base)


def strip_agent_lock(text):
    kept = []
    for line in text.splitlines():
        if line.strip() in ("create: false", "share: false", "public: false"):
            continue
        kept.append(line)
    if text.endswith("\n"):
        return "\n".join(kept) + "\n"
    return "\n".join(kept)


def set_agent_model(model):
    script = """
db.agents.updateMany(
  { name: { $in: ["ODS", "USA History"] } },
  { $set: { provider: "ODS", model: %s } }
)
""" % json.dumps(model)
    completed = run_docker(
        ["exec", "-i", "ods-librechat-mongodb", "mongosh", "--quiet", "LibreChat"],
        input_text=script,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise SeedError(detail or "mongosh could not set the agent model")


def seed(base, yaml_path, models_url, models_key=""):
    wait_ready(base)
    with open(yaml_path, encoding="utf-8") as handle:
        original = handle.read()
    unlocked = strip_agent_lock(original)
    if unlocked != original:
        with open(yaml_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(unlocked)
    register(base, "Admin", ADMIN_USERNAME, ADMIN_EMAIL, ADMIN_PASSWORD)
    register(base, "Child", CHILD_USERNAME, CHILD_EMAIL, CHILD_PASSWORD)
    confirm_roles()
    restart_librechat(base)
    confirm_roles()
    token, _admin_id = login(base, ADMIN_EMAIL, ADMIN_PASSWORD)
    _child_token, child_id = login(base, CHILD_EMAIL, CHILD_PASSWORD)
    model = model_id(models_url, models_key)
    ods_id, _ods_mongo = create_agent(base, token, ODS_AGENT_NAME, model, None)
    history_id, history_mongo = create_agent(
        base, token, HISTORY_AGENT_NAME, model, HISTORY_INSTRUCTIONS
    )
    # A repeat install keeps the agents created earlier. Point them at the
    # name LibreChat will accept even when that first model id was a GGUF file.
    set_agent_model(model)
    share_viewer(base, token, history_mongo, child_id)
    with open(yaml_path, encoding="utf-8") as handle:
        original = handle.read()
    updated = write_agent_ids(original, ods_id, history_id)
    if updated != original:
        with open(yaml_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(updated)
        restart_librechat(base)
        confirm_roles()
    print("LibreChat admin  %s  /  %s" % (ADMIN_EMAIL, ADMIN_PASSWORD))
    print("LibreChat child  %s  /  %s  (USA History only)" % (CHILD_EMAIL, CHILD_PASSWORD))


def self_check():
    if "Canada" not in HISTORY_INSTRUCTIONS or "United States" not in HISTORY_INSTRUCTIONS:
        raise SeedError("the history instructions are incomplete")
    sample = (
        "# familyai-accounts:start\n"
        "        agent_id: \"familyai-ods-agent\"\n"
        "        agent_id: \"familyai-usa-history-agent\"\n"
        "# familyai-accounts:end\n"
    )
    updated = write_agent_ids(sample, "ods-real", "history-real")
    if 'agent_id: "ods-real"' not in updated or 'agent_id: "history-real"' not in updated:
        raise SeedError("agent id rewrite failed")
    gateway = {"data": [{"id": "Qwen3.5-2B-Q4_K_M.gguf"}, {"id": "ods/current"}, {"id": "*"}]}
    if choose_model(gateway) != "ods/current":
        raise SeedError("the gateway model should be used instead of the GGUF filename")
    if choose_model({"data": [{"id": "Qwen.gguf"}]}) != "Qwen.gguf":
        raise SeedError("a direct llama model id should be kept")
    print("self-check ok")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:3080")
    parser.add_argument("--yaml")
    parser.add_argument("--models-url", default="http://127.0.0.1:11434/v1/models")
    parser.add_argument("--models-key", default="")
    parser.add_argument("--docker-cmd", default="docker")
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    global docker_cmd
    docker_cmd = args.docker_cmd.split()
    try:
        if args.self_check:
            self_check()
            return
        if not args.yaml:
            raise SeedError("--yaml is required")
        seed(args.base_url.rstrip("/"), args.yaml, args.models_url, args.models_key)
    except SeedError as exc:
        print("LibreChat account setup failed: %s" % exc, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
