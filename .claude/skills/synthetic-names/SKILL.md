---
name: synthetic-names
description: Use whenever you write a person's name anywhere in this repo (code, comments, docstrings, tests, fixtures, docs) or in commit or PR text. That includes names from bug reports, tickets, screenshots, or examples the developer gives in chat. Every name must be one you make up.
---

# Made-up names only

BOA's repo is public, and the people in its tickets and screenshots are real students, advisors and staff. A real name in a code comment or test is published to the world, so every name you write must be one you invented yourself.

## Rules

- **Never use a real person's name.** That covers students, advisors, staff and everyone else, whether the name comes from a ticket, a screenshot, the data loch, CalNet, logs, or a name the developer types in chat. Treat a name the developer gives as an example as real, too: they may be quoting someone without realizing it.
- **Change the whole name.** Don't keep the real first name and swap the last name, or reuse a real name with one letter changed. Invent both parts.
- **Make names sound ordinary.** Prefer names like "Rose Tanaka" or "Pat Rivera" over nonsense like "Quokka Zed", so examples read naturally. Different first and last names across examples help readers tell them apart.
- **Recreate the property, not the person.** If the bug depends on something about a name (a middle initial, a hyphenated last name, a credential after a comma, an apostrophe, one name being a prefix of another), invent names that have that property. For example, to show that "rose" should rank "Rose Tanaka" before "Amy Rosen", use those names rather than the ones in the ticket.
- **The same goes for other identifiers.** Never copy real UIDs, SIDs, emails or phone numbers either. Reuse the synthetic fixture users (see `tests/CLAUDE.md`) or make up values like the existing fixtures do.

## Before you use a name

Search the fixtures so that a made-up name doesn't collide with fixture data and change what a test matches:

```bash
grep -ril "<name>" fixtures
```

## Before you finish

Check the diff for every name that appeared in the ticket, screenshots or chat, and replace any that slipped in:

```bash
git diff | grep -i -e "<first name>" -e "<last name>"
```

If you notice a name already in the repo that looks real and isn't from the synthetic fixtures, tell the developer rather than leaving it.
