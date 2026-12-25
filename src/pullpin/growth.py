"""Does a change to the gateway's settings give anyone more access? Meant for code review.

Only wider access is reported. Anything it doesn't recognise is reported as well, because a
check that stays quiet about what it doesn't understand can be walked around.
"""

import unicodedata

SPACE = "\t\n\v\f\r \u00a0\ufeff\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"  # exactly what JavaScript trims
KNOWN = {"standIn", "servers", "rules", "approval", "delay", "group", "prices", "budget"}


def growth(old: dict, new: dict) -> list[str]:
    found = []
    for name, server in new.get("servers", {}).items():
        before = old.get("servers", {}).get(name)
        if before is None:
            continue  # a new server gives nobody anything until an agent may use it
        if server["secret"] != before["secret"]:
            found.append(f"server {name} is now used with another key, {server['secret']}")
        if server["url"] != before["url"]:
            found.append(f"server {name} now points to {server['url']}, and gets the real key")
        if "allow" in server and not (isinstance(server["allow"], list) and all(isinstance(one, str) for one in server["allow"])):
            found.append(f"server {name}: allow is not a list, which could open everything without a list of what is allowed")
            continue
        if before.get("allow") is not None and server.get("allow") is None:
            found.append(f"server {name} is now a tool server, without a list of what is allowed: it gets every message with the real key")
        if extra := set(server.get("allow") or []) - set(before.get("allow") or []):
            found.append(f"server {name} now allows {', '.join(sorted(extra))}")
        found += unknown(f"server {name}", server, before, {"url", "secret", "allow"})
    found += unknown("the gateway", new, old, {"servers", "agents", "approvers", "approvalMinutes"})
    for person, key in new.get("approvers", {}).items():
        if old.get("approvers", {}).get(person) != key:
            found.append(f"{person} can now approve actions")
    if new.get("approvalMinutes", 0) > old.get("approvalMinutes", 0):
        found.append(f"approvals now last longer: approvalMinutes is {new['approvalMinutes']}")
    for name, agent in new.get("agents", {}).items():
        before = old.get("agents", {}).get(name)
        found += [f"new agent {name} may use {', '.join(agent['servers'])}"] if before is None else wider(name, before, agent)
    return found


def wider(name: str, old: dict, new: dict) -> list[str]:
    found = [f"{name} now has another key: whoever holds it gets all of this"] if new["standIn"] != old["standIn"] else []
    found += twisted(name, new)
    found += [f"{name} may now use server {server}" for server in new["servers"] if server not in old["servers"]]
    for rule in old.get("rules", []):
        if not any(at_least_as_strict(other, rule) for other in new.get("rules", [])):
            now = next((describe(other) for other in new.get("rules", []) if same_tool(other, rule)), "no longer restricted")
            found.append(f"{name}: {rule['tool']} was {describe(rule)}, and is now {now}")
    for one in old.get("approval", []):
        if not any(same_tool(other, one) and other.get("recheck") == one.get("recheck") for other in new.get("approval", [])):
            found.append(f"{name}: {one['tool']} no longer needs approval in the same way" if any(same_tool(o, one) for o in new.get("approval", []))
                         else f"{name}: {one['tool']} no longer needs approval")
    for one in old.get("delay", []):
        if not any(same_tool(other, one) and other["seconds"] >= one["seconds"] for other in new.get("delay", [])):
            found.append(f"{name}: {one['tool']} no longer waits {one['seconds']} seconds")
    if new.get("budget", 0) > old.get("budget", 0):
        found.append(f"{name}: the budget grew from {old.get('budget', 0)} to {new['budget']}")
    if new.get("group") != old.get("group"):
        found.append(f"{name}: moved to another group, with a budget of its own")
    for tool, price in old.get("prices", {}).items():
        if new.get("prices", {}).get(tool, 0) < price:
            found.append(f"{name}: {tool} now costs less than {price}")
    return found + unknown(name, new, old, KNOWN)


def twisted(name: str, agent: dict) -> list[str]:
    """Settings that say two things at once, or make no sense. The gateway refuses them, and so should a reviewer."""
    found = []
    for kind in ("approval", "delay"):
        tools = [(one["server"], plain(one["tool"])) for one in agent.get(kind, [])]
        found += [f"{name}: two entries in {kind} for {tool}" for _, tool in sorted({one for one in tools if tools.count(one) > 1})]
    prices = [plain(tool) for tool in agent.get("prices", {})]
    found += [f"{name}: two prices for {tool}" for tool in sorted({one for one in prices if prices.count(one) > 1})]
    found += [f"{name}: the price for {tool} is negative, which refills the budget" for tool, price in agent.get("prices", {}).items() if price < 0]
    return found + [f"{name}: a rule for {rule['tool']} has both most and only" for rule in agent.get("rules", []) if "most" in rule and "only" in rule]


def plain(name: str) -> str:
    """The gateway treats other spellings of a tool's name as the same tool."""
    return unicodedata.normalize("NFKC", name).strip(SPACE).lower()


def unknown(where: str, new: dict, old: dict, known: set[str]) -> list[str]:
    return [f"{where}: unknown setting, {key}" for key in sorted(set(new) - known) if new[key] != old.get(key)]


def same_tool(one: dict, other: dict) -> bool:
    return (one["server"], plain(one["tool"])) == (other["server"], plain(other["tool"]))


def at_least_as_strict(new: dict, old: dict) -> bool:
    if not same_tool(new, old):
        return False
    if new["how"] == "refused" or new == old:
        return True
    if old["how"] == "refused" or new.get("input") != old.get("input"):
        return False
    if "most" in new and "most" in old:
        return new["most"] <= old["most"] and new.get("least", 0) >= old.get("least", 0)
    return "only" in new and "only" in old and all(value in old["only"] for value in new["only"])


def describe(rule: dict) -> str:
    if rule["how"] == "refused":
        return "refused"
    limit = (f"at least {rule['least']} and " if rule.get("least") else "") + f"at most {rule['most']}" if "most" in rule else f"only {', '.join(map(str, rule['only']))}"
    return f"limited ({rule['input']} {limit})"
