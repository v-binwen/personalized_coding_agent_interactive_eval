# Entitlements PR — Copy-Paste Content

## Branch & Push

```bash
cd /home/xiaominli/code/entitlements
git push -u origin xiaominli/request
```

---

## PR Title

```
add xiaominli1998 to access github restricted telemetry
```

---

## PR Description (Request Details — REQUIRED section)

> Note: When you open the PR, the repo template usually auto-populates the `Request Details` / `Attention Managers` / `Help` sections. You only need to fill in the REQUIRED part below.

```
This pull request adds xiaomin (handler: xiaominli1998), scientist from DevDiv Code and AI, to the entitlement(s) pizza_teams/copilot-telemetry-access-code-snippets. I'm working on GitHub Copilot CLI vs Claude Code side-by-side comparison and Next-Edit-Suggestion model.
```

OPTIONAL:

```
/cc [related issues]
```

---

## Change Summary (for reviewers)

- **File**: `ldap/pizza_teams/copilot-telemetry-access-code-snippets.txt`
- **Change**: Added a single line `username = xiaominli1998` in alphabetical order

```diff
 username = victorp13
 username = wavingtowaves
 username = willsmythe
+username = xiaominli1998
 username = xinyanmsft
 username = zack-burch
```

---

## Next Steps

1. Push the branch and open the PR (title/description above).
2. Get manager approval (if the Approve button doesn't work, ask the manager to comment `approved`).
3. All required parties will be automatically invited to review; after all approvals, merge and deployment are triggered automatically.
4. After deployment, wait a few hours (sometimes just a few minutes) for the permission to take effect.
5. Status chatop: `.entitlements status <PR_URL>`.
