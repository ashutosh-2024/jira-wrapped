# Jira Wrapped

Your year in Jira, Spotify Wrapped style. One command, one HTML file, no server.
Your data goes from Jira to a file on your laptop and nowhere else.

## Run it

Needs Python 3.8+. No packages to install.

1. Create a Jira API token:
   - Go to https://id.atlassian.com/manage-profile/security/api-tokens and sign in with your work Atlassian account.
   - Click **Create API token**, name it (e.g. `jira-wrapped`), pick an expiry, and click **Create**.
   - Copy the token now. Atlassian shows it only once.
   - If token creation is disabled, your Jira admin has turned it off; ask them.
   - The token can do anything your account can. Don't commit it or paste it anywhere public, and revoke it on the same page when you're done.
2. Run:

```bash
git clone https://github.com/ashutosh-2024/jira-wrapped.git && cd jira-wrapped
export JIRA_API_TOKEN=...        # keeps the token out of your shell history and ps
python3 jira_wrapped.py --site yourco.atlassian.net --email you@yourco.com --year 2026
```

3. Open `wrapped.html`. Screenshot it, share it, or keep it to yourself.

Prefer a real command? `pipx install .` and then `jira-wrapped --site ...`.

**Jira Data Center / Server:** leave out `--email` and put a personal access token in `JIRA_API_TOKEN`:
`python3 jira_wrapped.py --site https://jira.yourco.com`

## What it counts

It fetches every ticket assigned to you or raised by you that was created or resolved in the year
(`POST /rest/api/3/search/jql`, paging with `nextPageToken`; it stops if Jira repeats a page), then works out:

- tickets you closed, tickets that landed on you, how many you raised yourself, what's still open
- busiest month and weekday
- median time to close, same-day closes, within-a-minute closes, weekend and late-night closes
- who raised tickets for you and who you raised tickets for
- the words that show up most in your ticket titles
- issue types, priorities, and moments: first ticket, biggest day, oldest ticket closed, fastest close

"Closed" means a ticket assigned to you, in a Done-category status, resolved during the year.
Times are in the timezone set on your Jira profile.

## Tests

```bash
python3 -m unittest
```

## Disclaimer

Jira Wrapped is an unofficial project made for fun.

- **Not affiliated with Atlassian.** Jira and Atlassian are trademarks of Atlassian. This project is not endorsed by or associated with them.
- **Your data stays with you.** The script runs on your machine and talks only to your own Jira site. Nothing is sent to the creator or anyone else. Your API token has your full account permissions: keep it private and revoke it when you're done.
- **Check before you share.** The generated page includes ticket keys, ticket titles and colleagues' names. Make sure none of it is confidential before you post a screenshot.
- **The numbers may be off.** It counts only tickets assigned to you or raised by you, and relies on your Jira statuses and profile timezone. Don't use it for performance reviews or anything official.
- **No warranty.** Provided as is under the MIT License. The creator isn't liable for anything arising from its use.

Have fun with your year, but don't treat your Wrapped as a source of truth.

## License

MIT
