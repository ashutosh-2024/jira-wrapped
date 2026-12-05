# Jira Wrapped

Your year in Jira, Spotify Wrapped style. One command, one HTML file, no server.
Your data goes from Jira to a file on your laptop and nowhere else.

**See it first:** open [`demo.html`](demo.html) (made-up data).

## Run it

Needs Python 3.8+. No packages to install.

1. Create an API token: https://id.atlassian.com/manage-profile/security/api-tokens
2. Run:

```bash
git clone <this repo> && cd jira-wrapped
export JIRA_API_TOKEN=...        # keeps the token out of your shell history and ps
python3 jira_wrapped.py --site yourco.atlassian.net --email you@yourco.com --year 2026
```

3. Open `wrapped.html`. Screenshot it, share it, or keep it to yourself.

Prefer a real command? `pipx install .` and then `jira-wrapped --site ...`.

**Jira Data Center / Server:** leave out `--email` and put a personal access token in `JIRA_API_TOKEN`:
`python3 jira_wrapped.py --site https://jira.yourco.com`

**No Jira handy?** `python3 jira_wrapped.py --demo`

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

## License

MIT
